# Project Row Indicators & Operations Panel — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Invert the project row from three always-visible controls into passive
indicators, and give the per-project controls a collapsible home beside the
sidebar. Every control the row gives up reappears in one place; every mark the
row keeps is true for every row, in both themes, at 3:1.

**Architecture:** A new `ProjectOperationsPanel` renders into a new `overlay`
slot on `AppShell`, positioned `absolute inset-y-0 left-0` **inside the main
area** — so it starts at the sidebar's right edge at any sidebar width, with no
coupling to a pixel constant and no canvas reflow. The panel binds to its own
`opsProjectId`, not to `selectedProjectId`, so a locked or unselected row can
still be operated on. The row keeps only read-only indicators sourced from data
the list endpoint already returns for every project.

**Tech Stack:** React 18 + TypeScript, Tailwind (semantic token classes only),
`lucide-react`, vitest + `@testing-library/react` (happy-dom), **Storybook 7.6**
(`packages/ui/package.json:60-61,79` — `^7.6.10`; earlier drafts of this header
said 8, and that was wrong).

**Branch:** `feat/project-ops-panel` ·
**Worktree:** `.claude/worktrees/project-ops-panel` ·
**Merge-base:** `a92257fd`

**Reviews this implements:** [`D1a_REVIEW_two-left-panels.md`](D1a_REVIEW_two-left-panels.md),
narrowed by the founder on 2026-09-10 to *the project row and the per-project
operations surface*. Origin directive (verbatim, `D1a_ADDENDUM_two-left-panels.md:5-8`):
*"our left panel needs a redesign and we need to have two left panels, one with
all the UI for each project, including active mcp, running pipeline,
close/delete, and now this UI."* Three of those four land in this plan. The
fourth — **active MCP** — does not, and the reason is stated plainly under
*Out of scope, deliberately*.

---

## Decisions locked

Derived from the interface contract, which exists because twelve independent
rewrites of these tasks produced 56 cross-task contradictions. **Where anything
below contradicts a task's own prose, this section wins.** Each entry is a degree
of freedom that is now closed; §-numbers are the contract's and the tasks cite
them by number.

### §1 · The three baselines, and how test counts are stated

| Gate | Command | Baseline on `a92257fd` |
|---|---|---|
| `packages/ui` tests | `cd packages/ui && npx vitest run` | **23 files, 311 tests, 0 failures** |
| `packages/ui` types | `cd packages/ui && npx tsc --noEmit -p tsconfig.json` | **exit 0, clean** |
| dashboard types | `cd src/prep/dashboard && npx tsc --noEmit -p tsconfig.json` | **exactly 6 errors**, all `TS2322` in `src/hooks/useEnrichment.ts` at 110, 111, 285, 286, 657, 658 |

State every test expectation as a **delta** ("+N tests in this file"), never an
absolute suite total — the tasks run in sequence and an absolute goes stale the
moment an earlier task lands a file. Never write "no errors" for the dashboard;
write "still exactly the six `useEnrichment.ts` errors."

### §2 · The exact type surface — nobody may rename these

```ts
// packages/ui/src/types.ts — added to ProjectSummary
auto_rebuild_enabled?: boolean;   // config.auto_rebuild.enabled — PERSISTED INTENT (§6)
status_known?: boolean;           // ps !== null || building — gates the build dot (§5)

// packages/ui/src/components/status/StatusBadge.tsx
export const STATUS_DOT_BASE = 'inline-block w-2 h-2 rounded-full border shrink-0';
export interface StatusBadgeProps { status; className?; showLabel?; labelOverride?; variant?: 'badge' | 'dot' }
// variant 'dot' uses its OWN solid-fill tone map, NOT statusConfig's tinted-pill classes.

// packages/ui/src/components/navigation/ProjectRowIndicators.tsx
export interface ProjectRowIndicatorsProps {
  project: ProjectSummary;
  isPro: boolean;                 // required — drives the locked→inactive normalisation of §7
  deprioritized?: boolean;        // NOT isDeprioritized
  collapsed?: boolean;
  className?: string;
}

// packages/ui/src/components/navigation/ProjectOperationsPanel.tsx
export const PROJECT_OPERATIONS_PANEL_ID = 'project-operations-panel';
export interface ProjectOperationsPanelProps {
  open: boolean; project: ProjectSummary; onClose(): void;
  className?: string; children?: ReactNode;
}
// The shell declares ONLY what it reads. No operation callbacks on the shell.
// No spreading `ops` into it. Callers pass children.

// packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx
export interface ProjectOperationsSectionsProps {
  project: ProjectSummary;
  isPro: boolean;                                  // required
  onSetActive(active: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  onArchive(): void;                               // rendered only when !isPro (§7)
  onUnarchive(): void;                             // required
  onDelete(purge: boolean): void;                  // purge === !isPro (§7)
  onLaunchArcheologyPreflight?(): void;
}
// NO onSetAutoBuild. Auto-build is READ-ONLY here (§6).
```

**`STATUS_DOT_BASE` is the one string in §2 that §5a moves.** Task 3 ships it as
`'inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0'`.
Read it off disk before depending on it; do not re-type it from this page.

### §3 · Single ownership — exactly one task touches each of these

| Thing | Sole owner | Everyone else |
|---|---|---|
| `packages/ui/src/index.ts` — the two `from './components/navigation'` lines (currently `:131-132`) | **Task 4** | Must not re-edit. Task 4 replaces **both lines at once**, adding every new navigation symbol together: `ProjectOperationsPanel`, `PROJECT_OPERATIONS_PANEL_ID`, `ProjectOperationsSections`, `ProjectRowIndicators` and their `*Props`. Task 11's barrel edit is in the **`export type { … } from './types'` block**, ~20 lines higher, and is not this. |
| `src/prep/dashboard/vitest.config.ts` | **Task 2** | `environment: 'happy-dom'`. Task 11 must not create it. |
| `handleSaveConfig` + its `await refreshProjects()` | **Task 2** | Task 8 must not repeat the edit. |
| Every Storybook story file's **content** | **Task 12** | Tasks 3 and 5 add none. *Exception, stated once so nobody has to argue it again:* a call-site repair forced by a prop removal belongs to the removing task, in the same commit — which is why Task 9 edits `FullDashboard.stories.tsx`. |
| The panel's Escape keydown effect | **Task 6** | Tasks 7 and 11 must not rewrite it. Final form in §8. |
| `ProjectList.tsx` locked-row colours | **Task 1** | Task 9 carries Task 1's strings forward **verbatim** (§4). |
| The queued-behind-exclusive glyph | **Task 4**, inside `ProjectRowIndicators` | Task 9 passes `deprioritized={…}`; it renders none of its own. |
| This plan's *Out of scope, deliberately* section | **Task 10** | One sentence, one edit — see that section's note. |

### §4 · Locked-row colours — Task 1's proven strings, verbatim

Dark `--muted` (`tokens/index.css:248`) is byte-identical to `--surface`; light
`--muted` (`:187`) is byte-identical to `--surface-raised`. **`bg-muted`
therefore paints nothing on a row** — it is exactly as invisible as the
`bg-surface-base` it would replace. Final:

```
isLocked && 'bg-background hover:bg-background border-l-border'
```

The lock overlay at `ProjectList.tsx:137` gets **no fill at all** — it is `z-0`
under `z-10` content, so it never dimmed anything; the content's own
`opacity-40` does that. Container ground: `bg-surface`. And
`drop-shadow-[0_0_4px_var(--color-primary)]` (`ProjectList.tsx:159`) is broken —
`--color-primary` does not exist, the token is `--primary` and holds a bare
triplet — so it becomes `drop-shadow-[0_0_4px_hsl(var(--primary))]`.

### §5 · Build status — gate on knowledge, not selection

`toProjectSummary` sets `status_known: ps !== null || building`. The build dot
renders iff `status_known`.

**Corrected rationale** — this supersedes D-1's original claim that the dot is
"selected row only". `projectStatuses` is written only for the selected or
hydrated project (`useProjectManager.ts:182-205` early-returns on
`!selectedProjectId`; the writes at `:265` and `:361` are `selectedProjectId`-keyed;
`:166` and `:882` are keyed on `hydration.hydratedProjectId`). It is also **never
cleared**. So the map holds real status for every project visited *this session*
and nothing for one never visited. `status_known` is therefore exactly right and
strictly better than gating on `selected`: it shows true status for
previously-visited projects, and shows nothing — rather than a false
`'pending'` — for the rest. **Do not claim a non-selected project's build state
is live.**

### §5a · Indicator legibility — the founder's acceptance test, non-negotiable

Light is the app's **default** theme (`App.tsx:133`:
`localStorage.getItem('prep_ui_mode') ?? 'light'`). Every mark must clear
**WCAG 1.4.11 non-text contrast, 3:1**, against *both* grounds: light
`--surface: 0 0% 100%` and dark `--surface: 217 33% 17%`.

- Dot tones are **solid fills**. No `/10` alpha, no `opacity-*` modifier, ever —
  an alpha fill composites toward the ground and destroys the ratio. This is
  precisely why the pill map cannot be reused for the dot.
- Dots are **`w-2.5 h-2.5`** (10px) with `ring-1 ring-surface`, so adjacent marks
  stay separable.
- The queued-behind-exclusive glyph carries **no `opacity-60`**.
- Two marks that differ only by fill-vs-outline in the same hue are not
  distinguishable at this size. Give them different hues or different glyphs.
- **Every tone is verified by computing the ratio, not by eye.** A task that
  ships a tone without a computed ratio in its notes has not completed. Two
  checked-in gates make this re-runnable: `packages/ui/scripts/check-dot-contrast.mjs`
  (Task 3, palette shades) and `packages/ui/scripts/check-indicator-contrast.mjs`
  (Task 4, semantic-token marks).

### §6 · Auto-build is a read-only report

`config.auto_rebuild.enabled` is **persisted intent**. The live watcher starts
from a separate, *global* localStorage flag (`prep_index_auto_rebuild`,
`useTraceSystem.ts:136` → `useProjectManager.ts:381`).

- Indicator `aria-label`: **`Auto-build configured`** — never "on", "armed", or
  "watcher running".
- The panel **reports** it; it does not edit it.
  `ProjectSettingsPanel.tsx:427` is already the editor, and the backend refuses
  the write for `pipeline_mode: 'reverse_engineer'` (`projects/crud.py:376-383`,
  HTTP 400 `AUTO_REBUILD_NOT_ALLOWED`) — a second unguarded editor would produce
  a 400 the panel could not explain. **No `onSetAutoBuild`, no
  `handleSetAutoBuild`.**
- The two-switch divergence is a real product bug → tracker row, not fixed here.

### §7 · Tier semantics — carried over exactly as the row encodes them today

- `onDelete(purge)` where **`purge === !isPro`** (`ProjectList.tsx:116`). Never
  always-purge.
- Active is disabled when **`(!isPro && isActive) || isLocked`** (`:57`).
- **Archive renders only when `!isPro`** (`:96`). On Pro it is a one-way trip.
- **Unarchive** is how a locked project comes back (`:63`) — the panel must offer
  it.
- Pro normalises a stale `'locked'` to `'inactive'` (`:51`). `ProjectRowIndicators`
  applies the **same** normalisation via its required `isPro`; it never recomputes
  from raw data.
- A locked row shows **one** padlock — the strip's glyph. Task 9 drops the
  scrim's inner badge.

### §8 · The panel's interaction model — one decision each

- **The trigger renders on every row** that receives `onToggleOperations`, calmed
  with `opacity-0 group-hover:opacity-100` unless the row is selected, locked, or
  its panel is open. Rationale: locked projects are never selectable
  (`ProjectList.tsx:60-67`), so a selection-gated trigger would strand them with
  no lifecycle controls at all.
- **The panel binds to `opsProjectId`, not `selectedProjectId`.** `App.tsx` holds
  `const [opsProjectId, setOpsProjectId] = useState<string | null>(null)`. A
  row's trigger sets it to that row's id; `×` and Escape set it to `null`.
  Task 11's archeology opener binds to `opsProjectId` too.
- **No `aria-controls`.** The panel does `if (!open) return null`, so the IDREF
  would dangle for the whole closed state and fail axe's `aria-valid-attr-value`.
  `aria-expanded` only. `PROJECT_OPERATIONS_PANEL_ID` is still exported and set as
  the `<aside id>` for tests and deep links.
- **Escape — Task 6's final form, nobody rewrites it:** stable `onCloseRef`, deps
  `[open]`, guard
  `if (document.querySelector('[role="dialog"],[role="alertdialog"]')) return;`,
  then `e.stopImmediatePropagation()` before `onCloseRef.current()`. This is
  D-5 amended: **Escape goes to the topmost surface, and a surface that consumes
  it stops it.** D-5's "no outside-click dismissal" stands unchanged.
- **Delete uses `ConfirmDialog`** (`primitives/ConfirmDialog.tsx`) — `children`
  for the typed input, `confirmDisabled` for the gate. Do not hand-roll; its own
  Escape already calls `stopPropagation()`.
- **Archive is confirmed too** (R6 §2.3 wants archive and delete distinct, but
  neither unconfirmed). `ConfirmDialog` without a typed gate.
- Panel width `w-[22rem]` with `max-w-full`, so a narrow main area clips nothing.
- The `overlay` slot is `absolute inset-y-0 left-0 z-[45]` and must **not** cover
  `AppShell`'s `tabs` slot — it is positioned below the tabs row, not at `top: 0`
  of the main area.

### §9 · Accessibility — fixed answers

- **Never** `aria-label={project.name}` on the row. An aria-label overrides
  descendant content, so every indicator would stop being announced. The row keeps
  the name as **text content**; the collapsed row keeps an abbreviated visible
  label plus `title={project.name}` — identity is never hidden entirely.
- The row stops being a `<div role="button" tabIndex={0} onKeyDown>` that
  contains buttons. Its **name becomes a real `<button>`** for selection and
  `role="button"` comes off the wrapper, so the trigger is a sibling, not a
  nested control.
- Every control description in the panel is associated programmatically
  (`aria-describedby`), not merely adjacent text.
- Panel landmark: ``aria-label={`Operations for ${project.name}`}`` — it names the
  project whose destructive controls it holds.
- Focus moves to the panel heading on open and **returns to the trigger on
  close**.

### §10 · Colour (D-7, corrected)

The shipped dashboard compiles `packages/ui` classes with
`src/prep/dashboard/tailwind.config.js`, which maps **no `destructive`,
`secondary`, `accent` or `input`** — Storybook's config does, which is why a class
can look right in a story and be dead in the product. **Use `error` for every
destructive affordance.**

Safe in both configs: `background`, `foreground`, `surface`, `surface-raised`,
`border`, `border-subtle`, `primary` (+`-hover`, +`-muted`), `text` (+`-muted`,
+`-subtle`), `muted` (+`-foreground`), `success`/`warning`/`error`/`info`
(+`-muted`). Still invalid anywhere, as classes and as tokens:
`surface-elevated`, `surface-muted`, `surface-base`, `surface-sunken`.

`ConfirmDialog`'s own `variant="destructive"` confirm button is unstyled in the
dashboard for the same reason — **tracker row, not fixed here**; it is a shared
primitive with call sites well outside this plan.

`StatusBadge.tsx:20-53` deliberately uses the raw Tailwind palette
(`emerald`/`amber`/`sky`/`red`) rather than semantic tokens, with the reasoning
recorded at `:11-19`. That decision stands for the **pill**. The **dot** gets its
own measured map (§5a) and does not inherit the pill's tints.

### §11 · Z-index (D-4, corrected)

`z-40` outside-click catchers · `z-50` dropdowns/popovers/sticky · `z-[90]`
UpdateBanner · `z-[95]`/`z-[100]` App banners + toasts · `z-[110]`
SettingsOverlay · **`z-[9999]` modals** (`ConfirmDialog.tsx:75`,
`ArcheologyPreflightModal.tsx:112`). `z-[45]` for the panel remains correct:
above every catcher, below everything else. The `--z-base … --z-tooltip` scale in
`tokens/index.css:150-157` is used **zero** times and disagrees with real usage.
Do not adopt it; do not "fix" it here.

### §12 · TDZ — the crash that must not come back

`selectedProject` is declared in `useProjectManager.ts` *after* the handlers, and
a `useCallback` dep array is evaluated eagerly at render. **Hoist the
`selectedProject` memo to sit immediately after `selectedProjectId` before any
handler references it in a dep array.** Same rule in `App.tsx`: no effect and no
state initialiser may reference `selectedProjectId` above its declaration.

> The line numbers that once accompanied this entry are the reason for the rule
> in *How to execute* below. Anchor the hoist on the **declaration text**
> `const [selectedProjectId, setSelectedProjectId]`, never on a number.

### The D-numbers the tasks still cite

D-1 → §5 (corrected) · D-2 stands (zero Python changes; `project_to_dict` already
ships `config`) · D-3 stands (the panel positions itself; no `left: 280px`) ·
D-4 → §11 · D-5 → §8, amended · **D-6 → superseded in part**: the freeze badge
and `ArcheologyWaves` do stay where they are, but "Task 11 adds only the UI
affordance" was written against a stale read — `getArcheologyPreflight`,
`runArcheology` and both routes already exist, so Task 11 wires the pair end to
end · D-7 → §10.

---

## How to execute

1. **Anchors win over line numbers. Always.** Every edit instruction in every task
   is anchored on quoted source text; the line numbers that accompany it are a
   parenthetical hint for locating that text quickly, and nothing more. Line
   numbers drift as earlier tasks land — `ProjectList.tsx` alone goes 238 → 374 →
   238 → 361 lines across Tasks 1, 8, 9 and 10. **If a quoted anchor and a line
   number disagree, the anchor is right and the number is stale.** If an anchor
   cannot be found at all, stop and re-read the file rather than applying by
   number: applying `selectedProject`'s hoist by its merge-base number is exactly
   how the §12 TDZ crash comes back.

2. **Start from a clean worktree at `a92257fd`.** Every task's Step 0 runs
   `git status --porcelain` and expects **no output**. Honour it. As of writing,
   the worktree carries two artifacts from the planning passes — a modified
   `src/prep/dashboard/tailwind.config.js` and an untracked
   `packages/ui/src/components/primitives/__tests__/tailwindConfigParity.test.ts`
   (+1 file, +6 tests) — which is why an unstashed run reports 24/317 instead of
   the §1 baseline of 23/311. Clear them before Task 1, or every delta in the
   plan is off by that file.

3. **Record the three §1 baselines before your first edit**, and state every
   expectation as a delta against *your own* recording. `packages/ui` is green and
   must stay green; the dashboard has exactly six pre-existing `TS2322` errors in
   `useEnrichment.ts` and must still have exactly those six.

4. **`noUnusedLocals` is a hard gate, in both workspaces.**
   `packages/ui/tsconfig.json:15-16` and `src/prep/dashboard/tsconfig.json:15-16`
   both set `noUnusedLocals` and `noUnusedParameters` to `true`. An orphaned
   import, an unused destructured parameter, a prop left behind by a removal, or a
   handler added without the JSX that calls it is a **build failure**, not a
   warning. This is why removals and their call-site repairs ship in the same
   commit, and why an optional callback is destructured only in the task that
   renders its consumer.

5. **Each task ends green.** Test → red → implement → green → typecheck both
   workspaces → commit. No task may leave the tree failing "for the next task to
   fix". A task that cannot end green is a task that needs re-scoping, not a task
   that needs a promise.

6. **Tests live in `__tests__/` siblings and import their globals.**
   `packages/ui/vitest.config.ts` sets `globals: false`, so every file imports
   `describe`/`it`/`expect` from `vitest` explicitly. Pattern to copy:
   `packages/ui/src/components/archeology/__tests__/ArcheologyPreflightModal.test.tsx`.
   Test commands:

   ```bash
   cd packages/ui && npx vitest run                 # and: npx vitest run src/components/navigation
   npm test -w code-index-dashboard                 # the dashboard suite, created in Task 2
   ```

---

## File Structure

Ownership, task by task. **A file listed under two tasks is edited twice, in that
order** — nobody edits out of turn, and §3 names the lines that are single-owner
even within a shared file.

| File | Task(s) | Responsibility |
|---|---|---|
| `packages/ui/src/components/navigation/ProjectList.tsx` | **1, 8, 9, 10** | **Modify.** T1 dead colour classes + the locked-row ground. T8 the operations trigger and the `role="button"` removal. T9 full replacement — controls out, indicators in (374 → 238 lines). T10 the collapsed rail (238 → 361). |
| `packages/ui/src/components/navigation/__tests__/ProjectList.tokens.test.ts` | **1** | **Create.** Source-inspection guard: no dead colour class survives. (T1 also creates the `navigation/__tests__/` directory.) |
| `packages/ui/src/types.ts` | **2** | **Modify.** `auto_rebuild_enabled?` and `status_known?` on `ProjectSummary`. |
| `src/prep/dashboard/src/hooks/useProjectManager.ts` | **2, 8** | **Modify.** T2 exports the mapper, maps both fields, and fixes `handleSaveConfig`'s refresh. T8 the `opsProjectId` handlers and the §12 hoist. |
| `src/prep/dashboard/vitest.config.ts` | **2** | **Create.** `happy-dom`, `globals: false`, the two `@prep/ui` aliases. Sole owner — T11 must not create it. |
| `src/prep/dashboard/package.json` | **2** | **Modify.** The `scripts` block only — adds `test`. |
| `src/prep/dashboard/src/hooks/__tests__/toProjectSummary.test.ts` | **2** | **Create.** The mapper's two new fields. |
| `src/prep/dashboard/src/hooks/__tests__/saveConfigRefresh.test.tsx` | **2** | **Create.** Settings writes reach the row. |
| `packages/ui/src/components/status/StatusBadge.tsx` | **3** | **Modify.** The `dot` variant, `STATUS_DOT_BASE`, and its own solid-fill tone map. |
| `packages/ui/src/components/status/__tests__/StatusBadge.test.tsx` | **3** | **Create.** Tone distinctness + the measured hex table. |
| `packages/ui/scripts/check-dot-contrast.mjs` | **3** | **Create.** The §5a gate for palette shades. Outside `src`, so neither tsc nor vitest picks it up. |
| `packages/ui/src/components/navigation/ProjectRowIndicators.tsx` | **4** | **Create.** The read-only strip for one row. No callbacks. |
| `packages/ui/src/components/navigation/__tests__/ProjectRowIndicators.test.tsx` | **4** | **Create.** |
| `packages/ui/scripts/check-indicator-contrast.mjs` | **4** | **Create.** The §5a gate for semantic-token marks. |
| `packages/ui/src/components/navigation/ProjectOperationsPanel.tsx` | **4, 6** | **Create (T4, interface pin) → Modify (T6, the shell, dismissal, a11y).** |
| `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx` | **4, 7, 11** | **Create (T4, interface pin) → Modify (T7, the three zone bodies) → Modify (T11, the archeology section).** |
| `packages/ui/src/components/navigation/__tests__/navigationExports.test.ts` | **4** | **Create.** The barrel carries every new name. |
| `packages/ui/src/components/navigation/index.ts` | **4** | **Modify.** Three appended lines. Sole owner. |
| `packages/ui/src/index.ts` | **4, 11** | **Modify.** T4 replaces the two `from './components/navigation'` lines together, once (§3). T11 touches **only** the `export type { … } from './types'` block, for `ArcheologyPreflight` and `ArcheologyAuthorizeArgs`. |
| `packages/ui/src/components/navigation/AppShell.tsx` | **5** | **Modify.** The `overlay` slot, anchored to the content region. |
| `packages/ui/src/components/navigation/__tests__/AppShell.test.tsx` | **5** | **Create.** |
| `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx` | **6, 7, 11** | **Create (T6) → Modify (T7, four describes) → Modify (T11, one describe).** |
| `packages/ui/src/components/navigation/__tests__/ProjectList.trigger.test.tsx` | **8** | **Create.** The trigger renders on every row. |
| `src/prep/dashboard/src/App.tsx` | **8, 9, 10, 11** | **Modify.** T8 `opsProjectId` state + panel wiring. T9 the dead bindings the row no longer takes. T10 the collapse fix. T11 the pre-flight modal mount. |
| `packages/ui/src/components/navigation/__tests__/ProjectList.row.test.tsx` | **9** | **Create.** The row reports and no longer controls. |
| `packages/ui/src/stories/dashboard/FullDashboard.stories.tsx` | **9, 12** | **Modify.** T9 is the mandatory call-site repair for removed props, in the removal's own commit (§3's exception). T12 brings the composition up to date with Tasks 5, 8, 9, 10 — no new story. |
| `packages/ui/src/components/navigation/__tests__/ProjectList.collapsed.test.tsx` | **10** | **Create.** The rail survives collapse. |
| `docs/Phase150_Dashboard-IA-Redesign/D1a_PLAN_project-row-and-operations-panel.md` | **10** | **Modify.** One sentence in *Out of scope, deliberately*. T10 is its only editor. |
| `packages/ui/src/api/client.ts` | **11** | **Modify.** The `ApiClient` **interface** only — `PrepApiClient` already has both archeology methods. |
| `packages/ui/src/api/mock.ts` | **11** | **Modify.** Two stubs, so `implements ApiClient` still holds. |
| `packages/ui/src/api/__tests__/archeologyClientSurface.test.ts` | **11** | **Create.** |
| `src/prep/dashboard/src/hooks/useArcheologyPreflight.ts` | **11** | **Create.** Pre-flight GET on open, `runArcheology` POST on authorize. |
| `src/prep/dashboard/src/hooks/__tests__/useArcheologyPreflight.test.tsx` | **11** | **Create.** |
| `packages/ui/src/stories/navigation/ProjectRowIndicators.stories.tsx` | **12** | **Create.** +14 stories. |
| `packages/ui/src/stories/navigation/ProjectOperationsPanel.stories.tsx` | **12** | **Create.** +7 stories. |
| `packages/ui/src/stories/navigation/ProjectList.stories.tsx` | **12** | **Create.** +5 stories. |
| `packages/ui/src/stories/navigation/AppShell.stories.tsx` | **12** | **Modify.** +1 story; fixture fields; `CollapsedSidebar` renders the real rail. |
| `packages/ui/src/stories/status/StatusBadge.stories.tsx` | **12** | **Modify.** +1 story; `variant` in `argTypes`. |

**Not touched by any task, on purpose:** `packages/ui/src/components/navigation/SidebarPipelineQueue.tsx`
and `SidebarAIGateway.tsx` (only *when* they mount changes, and that change is at
the call site), `packages/ui/src/components/primitives/{Button,ConfirmDialog,Checkbox,Toggle}.tsx`
(shared primitives — see *Out of scope*), `packages/ui/src/components/project/ProjectSettingsPanel.tsx`
(§6: it is already the auto-build editor), `packages/ui/.storybook/main.ts`, and
every Python file. **This plan makes zero backend changes.**

---

## Final verification

Run after Task 12, from the worktree root.

- [ ] **Both suites, stated as totals against your own Task 0 recording**

```bash
cd packages/ui && npx vitest run
npm test -w code-index-dashboard
```

`packages/ui` must be the §1 baseline (23 files / 311 tests) plus every file the
twelve tasks added, with **zero failures** and nothing regressed. The dashboard
suite must be green — it did not exist before Task 2, and without this line the
mapper is executed once during Task 2 and never again (`packages/ui/vitest.config.ts`
sets `include: ['src/**/*.test.{ts,tsx}']` relative to `packages/ui` and cannot
see it).

- [ ] **Typecheck both workspaces**

```bash
cd packages/ui && npx tsc --noEmit -p tsconfig.json; echo "ui exit=$?"
cd ../../src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c "error TS"
```

Expected: `ui exit=0` with no output, and **exactly `6`** — the same six
`TS2322`s in `src/hooks/useEnrichment.ts`. Not "about six", and not "no errors".

- [ ] **Both contrast gates, re-run rather than trusted**

```bash
node packages/ui/scripts/check-dot-contrast.mjs; echo "exit=$?"
node packages/ui/scripts/check-indicator-contrast.mjs; echo "exit=$?"
```

Both must exit 0. §5a is an acceptance test, not a preference.

- [ ] **Both Storybook builds**

```bash
cd packages/ui && npx storybook build --quiet -o /tmp/sb-private; echo "private exit=$?"
cd packages/ui && STORYBOOK_PUBLIC=true npx storybook build --quiet -o /tmp/sb-public; echo "public exit=$?"
```

Both must exit 0. The public build is not optional: Storybook renders component
JSDoc in the docs page and prop JSDoc in the Controls panel even with autodocs
off, so a `file:line` citation in a prop comment ships to whoever can see that
bundle.

- [ ] **Run the app and look at it.** Nothing below is covered by a test, and
      several items cannot be — happy-dom performs no layout, so every geometry
      claim in this plan is a class assertion until a human resizes a window.

```bash
npm run dev
```

- The panel starts at the sidebar's right edge after dragging the sidebar to
  **both** extremes (240px and 480px), and the canvas does not reflow when it
  opens.
- A canvas click does **not** dismiss the panel. Escape does. The panel sits
  **above** the freeze-badge popover's catcher, not beneath it.
- **Two-layer Escape:** with the pre-flight modal open, Escape closes only the
  modal — the panel is still there behind it — and a second Escape closes the
  panel.
- At a window ≤ 900px wide with the sidebar at its 480px maximum, the panel's
  right border is still visible and its content is not cut off.
- The panel opens on a **locked** row and on an **unselected** row, and closing
  it returns focus to the trigger that opened it.
- **On the Free tier**, the Active checkbox is visibly dead and its reason is
  readable without hovering.
- **The delete confirmation's confirm button is visually distinguishable from
  Cancel.** It is *not*, today, for the `destructive` reason under *Out of
  scope* — look at it anyway and confirm that is still the only thing wrong.
- Collapse the sidebar: the rows are still there, each with a two-letter
  monogram; clicking one switches project; the selected one keeps its left rail;
  hovering shows the full name. Count the AI gateways while collapsed —
  **exactly one**, in the sidebar footer.
- **The worst case at 64px:** the selected project with `priority_level:
  'exclusive'`, auto-build configured and a known build status. The strip wraps
  onto a second line rather than being cut off, and the operations trigger below
  it is still clickable.
- In **light** mode — the default — every indicator is visible against white at
  arm's length, and the marks on one row are distinguishable from each other.

---

## Out of scope, deliberately

Everything here was found, verified and left alone. None of it is a discovery
waiting to happen; each is a decision with a reason.

- **The queue and the AI gateway.** `SidebarPipelineQueue` and `SidebarAIGateway`
  are clumsy and acknowledged as such, and the founder took them off the table in
  the 2026-09-10 narrowing. They reach `ProjectList` as `beforeActions` and render
  in a pinned block below the list. This plan does not change what
  `SidebarPipelineQueue` or `SidebarAIGateway` render — neither file is modified.
  Task 10 does change *when* they mount: the `{!sidebarCollapsed && …}` wrapper
  that unmounted the whole list is replaced by `beforeActions` / `extraActions`
  props gated on the same flag, so both stay unmounted while the sidebar is
  collapsed exactly as they are today, and the collapsed gateway in the
  `Sidebar` footer remains the only one on screen.
  **Correction for the tracker:** TODO S1c lists `ProjectList.beforeActions` as
  dead code "when queue moves" — the queue is not moving, so `beforeActions` is
  load-bearing and must not be removed.

  > **Task 10 is the sole editor of this bullet** and replaces the sentence
  > *"Nothing in this plan touches that seam."* with a precise statement of what
  > it does change: neither file is modified, but the `{!sidebarCollapsed && …}`
  > wrapper that unmounted the whole list becomes `beforeActions` / `extraActions`
  > props gated on the same flag, so both stay unmounted while collapsed exactly
  > as they do today. Leave the sentence intact until Task 10 runs — it is that
  > step's anchor.

- **S1a, the grid defect.** `DashboardGrid.tsx:34` `useState(1200)` and `:93`
  `overflow-x-hidden` are the real 1280px clipping fix, and they are independent
  of the left edge. The proposal claimed this work fixes it; **it does not.**
  Keep it its own row.

- **Zone 1's git branch, commit SHA and remote-sync pill.** No field, no endpoint
  and no type exists for any of the three. `ProjectSummary` carries none of them
  and `project_to_dict` ships none of them, so a row or a panel showing them
  would be inventing data. Adding them is backend work plus a type change, not a
  UI task.

- **Active MCP — named in the founder directive, and not built.** The directive
  asks for *"all the UI for each project, including active mcp"*. **This plan
  does not deliver it, and no task pretends to.** The reason is that no
  per-project MCP signal exists anywhere in the system: the only MCP routes are
  `/mcp/config`, `/mcp/sse` and `/mcp/message`; `packages/ui/src/api/client.ts`
  has no MCP method at all; and the daemon's session registry is not
  project-scoped (`mcp_sse.py:70`). Connected clients, exposed tools and index
  freshness all require **per-project attribution first** — that is new backend
  work, and it is the hard part, not the endpoint. The panel's Active control is
  therefore worded as what `config.active` actually gates — *"Run builds and keep
  this project's index in sync"* (`services/project_helpers.py:276-285`) — and it
  makes **no MCP claim**. Zone 4's MCP client list is out for the same reason.
  This is the one directive item this plan closes by naming, not by shipping.

- **Archeology's progress, resting state and blueprints** (ADDENDUM §4(2)–(4)).
  Task 11 delivers §4(1) — the launch affordance and its pre-flight fetch — end
  to end, GET on open and POST on authorize. What stays out: the dashboard-side
  status thread that would let `ArcheologyWaves` mount (nothing in
  `useDashboardPanels.tsx` mentions archeology, so `onRerunArcheology`,
  `onCancelArcheology` and `onDiscardArcheology` are dead props), the
  `subsystem-blueprints` panel registration (nothing satisfies `App.tsx`'s
  `allPanelDefs.some(...)` guard, so `SubsystemBlueprintsPanel` never renders),
  `ArcheologyFreezeBadge.onRerun` (it reports the **selected** project while the
  pre-flight binds to `opsProjectId` — reconciling that is a product decision
  about what "re-run" means with two projects on screen), and
  `getArcheologySnapshot` / `discardArcheology`, which are on `PrepApiClient` but
  not on the `ApiClient` interface. Both components are finished and tested in
  `packages/ui`; what is missing is dashboard-side wiring.

  > This supersedes the earlier bullet *"Backend archeology wiring. Not fully
  > wired; Task 11 stops at the UI affordance"* and D-6's *"Task 11 adds only
  > that"*. Both were written against a stale read: `getArcheologyPreflight`
  > (`client.ts:518`), `runArcheology` (`:535`) and both routes
  > (`archeology.py:187`, `:340`) already exist. The pass-1 escape hatch "if the
  > API client has no `getArcheologyPreflight`, stop here" can never fire and is
  > deleted.

- **The two auto-build switches that do not agree.** `config.auto_rebuild.enabled`
  is per-project persisted intent, written by Settings → Trace & Indexing and by
  `ProjectSettingsPanel.tsx:427-433`. The watcher is started from the **global**
  `localStorage['prep_index_auto_rebuild']` flag (`useTraceSystem.ts:136` →
  `useProjectManager.ts:381`), reconciled with `config.auto_config.fastSync`. A
  project can therefore report "auto-build configured" with no watcher running,
  or the reverse. §6 makes this a tracker row and forbids a second editor in the
  panel; until it is reconciled, **no surface can offer a per-project auto-build
  control honestly**, which is why the panel only reports. It is also the
  prerequisite for the row indicator ever meaning "a watcher is running for this
  row". Related and equally unfixed: the backend refuses `auto_rebuild.enabled`
  for `pipeline_mode: 'reverse_engineer'` (`crud.py:376-383`) and `ProjectSummary`
  carries no `pipeline_mode`, so no UI could gate on it even if it wanted to.

- **The dashboard's Tailwind config and the primitives that depend on it.**
  `src/prep/dashboard/tailwind.config.js` maps no `destructive`, `input`,
  `secondary` or `accent`, while `packages/ui/tailwind.config.js` maps all four.
  So in the shipped app: `Button`'s `destructive`, `outline`, `ghost` and
  `secondary` variants are partly or wholly unstyled, and `ConfirmDialog`'s
  confirm button — which defaults to `variant="destructive"` (`ConfirmDialog.tsx:45`)
  and which §8 makes this plan's delete **and** archive confirmation host —
  renders as a transparent rectangle beside its ghost Cancel. The dialog's own
  chrome (`border-error/30`, `bg-error/10`, `text-error`) *is* mapped and still
  reads as dangerous, which is the only reason this is survivable. The fix is
  either adding the four colours to the dashboard config or migrating the
  primitives to `error`; both are whole-design-system decisions with call sites
  far outside this plan. **Do not read Storybook as evidence these buttons are
  styled** — Storybook builds with the other config. The durable fix underneath
  all of it is a **config-parity test**, which does not exist.

- **The existing house dots elsewhere in the app.** `TraceCoveragePanel.tsx:155`
  and `GraphStructurePanel.tsx:163,173,288` all render
  `w-2 h-2 rounded-full bg-primary animate-pulse` — 8px, colour-only, and pulsing,
  and `animate-pulse` drops opacity to .5 for half of every cycle, which no
  palette colour survives at 3:1 on both grounds. They fail exactly the two gates
  §5a closes for this plan's marks. This is a design-system sweep across the
  trace and viz panels; `check-dot-contrast.mjs` is checked in so whoever takes it
  already has the gate. Two pill defects are in the same family: the pill tones
  are near-illegible in the app's default light theme (the reasoning above
  `statusConfig` says "in dark mode" explicitly), and `stale` and `paused` carry
  byte-identical pill classes so only the text label distinguishes them. The dot
  fixes both for the dot; the pill is locked by §10.

- **The locked row's `opacity-40`, and the empty scrim it leaves behind.** On a
  locked row `ProjectList.tsx` wraps the left group in `opacity-40`; any mark
  composited at 0.4 collapses (`--text-muted` → 1.69 / 2.09, `--primary` → 1.81 /
  1.74, `--error` → 1.72 / 1.59), so the row-level dimming of locked content is a
  **pre-existing §5a failure**. The indicator strip escapes it only because it
  lands in the row's right-hand group. This plan does not fix it and must not
  extend it. Separately, §7 removes the scrim's padlock badge and §3/§4 freeze
  the host string, so what survives is an `absolute inset-0 z-0` div with no fill
  and no children — dead markup, one deletion, owned by whoever next holds the
  locked-row treatment.

- **The queued-behind-exclusive gate under-reports.** `scheduler.py` stamps
  `reason="exclusive"` holds on every *other* project with an active stage, not
  only the `priority_level: 'none'` ones, so a boosted project is held too and
  shows an unqualified star. Task 4 preserves today's exact gate so the inversion
  is behaviour-neutral; widening the signal is a vocabulary decision to take
  explicitly. In the same family: `boost` and `exclusive` are the same blue star
  differing only by a `drop-shadow` glow — both clear 3:1, and they never appear
  side by side, but at 12px a glow is a weak answer to "which one is this row?".

- **`packages/ui` has no browser test runner.** happy-dom performs no layout, so
  nothing in CI can assert that the 64px collapsed rail actually fits, or that
  the panel is not clipped at a narrow width. The durable fix is a Storybook
  interaction test or a Playwright run measuring
  `row.scrollWidth <= row.clientWidth` on the worst case. That is infrastructure,
  not a task in this plan; until it exists, the hand-checks in *Final
  verification* are the gate. Likewise, **nothing in CI runs any workspace's
  vitest**: root `package.json` has no `test` script, `turbo.json` declares no
  `test` task, and no workflow under `.github/workflows/` runs vitest. Wiring
  `"test": "turbo run test"` at the root would fan out to `@prep/ui`,
  `@prep/paperclip-plugin` and the dashboard, and would rescue two existing
  orphans (`routeParser.test.ts`, `devGate.test.ts`). Its own task, with its own
  green gate. The dashboard also does not **declare** its test dependencies —
  `vitest`, `happy-dom` and `@testing-library/react` resolve from the hoisted root
  `node_modules` — and fixing that needs a lockfile update.

- **The `--z-*` token scale** in `tokens/index.css:150-157`. Used zero times and
  disagreeing with real usage (it calls 50 "dropdown" while modals actually live
  there). Dead. Leave it.

- **Three UI preferences that never reach the backend.** `prep_ui_mode`,
  `prep_ui_theme` and `prep_bg_image` are mirrored to
  `api.updateGlobalConfig({ ui_preferences: … })`; `prep_sidebar_collapsed` — like
  `prep_sidebar_width` before it — is local-only, so the sidebar's shape does not
  follow the user to another machine. Deliberate here, because it matches the
  width's existing behaviour, but it deserves one decision rather than two
  accidents.

- **Two small things a later editor should take, recorded so they are not
  rediscovered.** (a) `ProjectListProps`' JSDoc for `operationsProjectId` and
  `collapsed` cites `contract §8` and `Sidebar.tsx:86`; `react-docgen-typescript`
  renders prop JSDoc in the Controls panel even with autodocs off, which is why
  `ProjectList.stories.tsx` has to omit `component`. Rewrite both to state the
  rule without the citation, then add `component` and `tags: ['autodocs']`.
  (b) `StatusBadge.test.tsx`'s `ACTIVITY_TONES` still lists
  `'bg-transparent border-text-subtle'`, the tone §5a rejected at 2.71:1 — the
  guard stays green and stays sound, but that entry now describes a tone nothing
  renders. Neither is fixed here because both files are frozen to other tasks.

- **A `Radio` / `RadioGroup` primitive.** The scheduler-priority group is the one
  place in `packages/ui` that styles a native input directly. Not a prerequisite:
  `accent-primary` compiles in both configs, and native radios carry roving tab
  order and arrow-key selection that a `role="radio"` button group would have to
  reimplement. Worth having; not worth blocking on.

---

## AMENDMENT A1 — two independent toggles (founder, 2026-09-11)

**This overrides contract §6 and every task written against it. Apply it before executing.**

### What was wrong

The plan treated the existing `active` toggle as one thing and made auto-build a **read-only
report**. Both were wrong. The founder's correction:

> *"the 'active' IS the existing toggle. The problem with the existing toggle is there's no single
> UI to stop incremental builds, so we need a dedicated toggle for active MCP and a toggle for
> running the automatic incremental pipeline (not just one toggle) … we can simply have some
> projects exposed and others off (like currently), we just need to be able to do that
> independently from the auto-run."*

So the defect is not that `active` is dangerous — it is that **one switch carries two meanings**,
and there is consequently **no way to stop a project's incremental builds** without also pulling it
out of MCP. That is the actual bug this panel exists to fix.

### The two toggles

| Panel control | Backing state | Meaning |
|---|---|---|
| **Serve over MCP** | the existing `active` mechanism — `handleToggleActive`, `ProjectConfig.active`, `activity_status` | Whether this project's index is exposed to connected tools. Unchanged semantics: some projects exposed, others off, exactly as today. |
| **Auto-run incremental builds** | `config.auto_rebuild.enabled` | Whether the project rebuilds itself on file change. **Independent of the above.** |

Neither implies the other. A project may be served but frozen, or building but unexposed.

### Consequences for the tasks

1. **Contract §6 is reversed.** Auto-build is a **live control**, not a read-only report.
   Restore `onSetAutoBuild(enabled: boolean)` to `ProjectOperationsSectionsProps` and
   `handleSetAutoBuild(projectId, enabled)` to `useProjectManager` — the dedicated write path
   described in the pass-2 draft (optimistic local update + `api.updateProject`, never
   piggybacking on `handleSaveConfig`, which closes over a stale `projectConfig`).
2. **Task 7** renders two checkboxes, not one plus a report. Its test
   `reports auto-build read-only and names the switch that owns it` is replaced by tests asserting
   the toggle fires and that the two controls are independent.
3. **Guard the one case the backend refuses.** `projects/crud.py:376-383` rejects enabling
   auto-build for a `pipeline_mode: 'reverse_engineer'` project with `AUTO_REBUILD_NOT_ALLOWED`.
   The toggle must be **disabled with an explanatory label** for those projects rather than firing a
   400 the panel cannot explain. This requires `pipeline_mode` on `ProjectSummary` — add it in
   Task 2 alongside `auto_rebuild_enabled` (it is already on `p.config`, so no backend work).
4. **Resolve the two-switch divergence, do not inherit it.** The dashboard currently starts watchers
   from a global `localStorage['prep_index_auto_rebuild']` (`useTraceSystem.ts:136` →
   `useProjectManager.ts:381`) while `config.auto_rebuild.enabled` is per-project persisted intent.
   With a real per-project control, the per-project flag is the authority: the watcher-start at
   `useProjectManager.ts:381` must consult the selected project's `auto_rebuild.enabled`, not only
   the global flag. This is the "no single UI to stop incremental builds" complaint, fixed at source.
5. **Tier guards apply to MCP exposure only.** Contract §7's
   `(!isPro && isActive) || isLocked` disable rule belongs to **Serve over MCP** — it exists because
   Free tier has one active slot. Auto-run carries no such rule; it is gated only by (3) above and
   by `isLocked`.
6. **Row indicators map one-to-one** onto the two toggles — "served over MCP" and "auto-run on".
   This is exactly the founder's *"we only need indicators if something is active or can auto
   build"*, and both are per-row truthful (contract §5). Task 4's `aria-label` for the auto-build
   mark becomes **`Auto-run on`**; the §6 wording "Auto-build configured" is withdrawn along with
   the read-only decision.

### Still out of scope

A *separate* MCP surface — connected clients, exposed tool counts, index freshness — remains
unbuilt: no per-project endpoint, type or client method exists. The founder's point is that
exposure itself is already expressible through `active`, and that is what this amendment wires.

---

## Task 1: Repair `ProjectList`'s dead colour classes — and give the shipped app a `destructive` colour

> **Anchors win over line numbers.** Every edit in this task is anchored on the
> quoted source text shown beside it. Line numbers appear only as a parenthetical
> hint, and they drift the moment an earlier task lands. If a quoted anchor is not
> found at the cited line, **search for the anchor and edit there** — never edit by
> number. Every number below was re-verified against the merge-base `a92257fd` on
> 2026-09-11; where a previous revision of this task was wrong, the correction is
> called out inline.

`ProjectList` carries six colour references that compile to nothing in the
shipped app. Four name tokens that do not exist; one names a Tailwind colour
mapped in `packages/ui`'s config but **not** in the dashboard's; one names a CSS
variable that was never declared.

The load-bearing one is the locked-row treatment. Repairing it is not a string
swap: **`bg-muted` would be exactly as invisible as `bg-surface-base`.** In the
dark theme `--muted` (`packages/ui/src/tokens/index.css`, anchor
`--muted: 217 33% 17%`, hint `:248`) is byte-identical to `--surface`
(`--surface: 217 33% 17%`, hint `:235`); in the light theme `--muted`
(`--muted: 210 15% 96%`, hint `:187`) is byte-identical to `--surface-raised`
(`--surface-raised: 210 15% 96%`, hint `:175`) — the hover and selected ground.
The only ground token that differs from the list's ground in **both** themes is
`--background`:

| Token | light | dark |
|---|---|---|
| `--surface` — list container ground, and `Sidebar.tsx` (`bg-surface`, hint `:85`) | `0 0% 100%` (`:174`) | `217 33% 17%` (`:235`) |
| `--surface-raised` — row hover + selected (`ProjectList.tsx:75,76`) | `210 15% 96%` (`:175`) | `215 28% 22%` (`:236`) |
| `--muted` | `210 15% 96%` (`:187`) — collides with `surface-raised` | `217 33% 17%` (`:248`) — collides with `surface` |
| **`--background`** | `210 20% 98%` (`:170`) | `222 47% 11%` (`:231`) |

`--background` is a real ~6pt lightness step down in dark and only a ~2pt step in
light, so per contract §4 the locked branch also claims the 4px left border the
row already reserves (`:76` gives every unselected row
`border-l-4 border-l-transparent`, and a locked Free-tier row is never selected —
`handleClick` returns before `onClick()`, hint `:59-69`). The rail carries the
cue where the fill is thin. Contract §4, verbatim and non-negotiable:

```
isLocked && 'bg-background hover:bg-background border-l-border'
```

Guard it by **resolved token value**, not by class name, so a future swap to
another colliding token fails here instead of shipping a second invisible
treatment.

### And one thing the previous revision deferred and should not have

`src/prep/dashboard/tailwind.config.js` maps **no `destructive` colour**. Its
semantic colour block (anchor `// Semantic colors`, hint `:79-119`) runs
`background, foreground, surface, border, primary, text, muted, success,
warning, error, info` and stops. `packages/ui/tailwind.config.js` maps it
(anchor `destructive: {`, hint `:127-130`), and that config is what Storybook
compiles — so `destructive` looks correct in Storybook and is **dead in the
product**, whose Tailwind pass is the dashboard config (its content globs
include `"../../../packages/ui/src/**/*.{js,ts,jsx,tsx}"`, hint `:7`).

That matters here because of one component:

- `ConfirmDialog`'s confirm button renders `variant={variant}`
  (`ConfirmDialog.tsx`, anchor `variant={variant}`, hint `:118` — **the prompt's
  `:117` is the opening `<Button`; the prop is on the next line**), and `variant`
  **defaults to `'destructive'`** (anchor `variant = 'destructive',`, hint `:45`).
- `Button` implements that variant as
  `bg-destructive text-destructive-foreground hover:bg-destructive/90 …`
  (`primitives/Button.tsx`, anchor `destructive: "bg-destructive`, hint **`:13`**
  — **not `:12`; `:12` is the `default` variant**).
- Contract §8 makes `ConfirmDialog` the **delete and archive confirmation surface
  for this entire plan** (Tasks 7, 8, 9, 11 all route through it).

Verified empirically, not asserted. Compiling `bg-destructive
text-destructive-foreground hover:bg-destructive/90` through the **real,
unmodified** dashboard config with the repo's own Tailwind (`3.4.19`) emits:

```
.bg-error          { background-color: hsl(var(--error)) }
.text-error        { color: hsl(var(--error)) }
```

…and nothing else. No `bg-destructive`, no `text-destructive-foreground`, no
hover rule. The plan's primary destructive button is a **transparent rectangle
with inherited body text** sitting inside a `bg-surface` dialog panel — fill
versus ground **1.00:1**, i.e. no button boundary at all, a flat WCAG 1.4.11
failure. An unstyled primary control on a destructive confirmation is not
shippable, and every other task in this plan depends on it.

So this task fixes it at the source: it adds `destructive` to the dashboard
config's semantic colour block, mapped exactly the way `packages/ui`'s config
already maps it.

**This is a deliberate, authorised departure from contract §10's last sentence**
("`ConfirmDialog`'s own `variant="destructive"` confirm button is unstyled in
the dashboard for the same reason — TODO row, not fixed here"). The composition
review lifted that deferral for `destructive` specifically. Nothing else in §10
changes:

- §10's **rule still stands**: new destructive affordances written by this plan
  use **`error`**, not `destructive`. Tasks 3, 4, 6, 7, 9, 10, 11 and 12 all use
  `error` and none of them needs an edit.
- §10's safe-in-both-configs list gains **`destructive` (+`foreground`)** after
  this task. `secondary`, `accent` and `input` remain unmapped and remain a TODO.

---

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectList.tsx` — anchors below;
  hints `:77`, `:137`, `:157`, `:159`, `:214`, `:254` (pre-edit numbering)
- Modify: `src/prep/dashboard/tailwind.config.js` — one insertion in the semantic
  colour block (anchor: the `text: {` key)
- Create: `packages/ui/src/components/navigation/__tests__/ProjectList.tokens.test.ts`
  (the `__tests__/` directory does **not** exist under `navigation/` yet —
  `mkdir -p` it; `archeology/`, `llm/`, `pipeline/`, `project/`, `settings/`,
  `trace/` and `viz/` have one, `navigation/` does not)
- Create: `packages/ui/src/components/primitives/__tests__/tailwindConfigParity.test.ts`
  (`primitives/__tests__/` does **not** exist either — `mkdir -p` it too)

**Sole owner of `src/prep/dashboard/tailwind.config.js`.** No other task in this
plan edits that file — verified by grep across `final/task-*.md`. Contract §3's
ownership table should be read as gaining this row.

**Scope note.** Task 9 later deletes the star button (`:145-193`) and the delete
button (`:210-221`), which is where three of the six `ProjectList` defects live.
They are repaired here anyway: Task 1 is the task that makes the "no dead colour
class in `ProjectList`" guard true, and a guard that has to whitelist three
exceptions until Task 9 lands is a guard nobody trusts. The two survivors — the
locked-row ground and the container ground — are what Tasks 4 and 9 build on.

**No prop changes.** `ProjectListProps` (`:8-26`) and `ProjectListItemProps`
(`:28-41`) are untouched, so the four existing call sites —
`src/prep/dashboard/src/App.tsx:1227`,
`packages/ui/src/stories/navigation/AppShell.stories.tsx:37,67`,
`packages/ui/src/stories/dashboard/FullDashboard.stories.tsx:1427` — need no
edit, and `noUnusedLocals` has nothing new to catch. `packages/ui/src/index.ts:131-132`
already exports `ProjectList`/`ProjectListProps`; those two lines belong to
Task 4 (contract §3) and this task does not touch them.

---

- [ ] **Step 1: Start clean and confirm the contract §1 baselines**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output.** If anything is listed, stash or commit it before
starting — every number below is stated against a clean merge-base
(`a92257fd`).

```bash
cd packages/ui && npx vitest run 2>&1 | tail -4
```

Expected — contract §1, re-verified on `a92257fd`:

```
 Test Files  23 passed (23)
      Tests  311 passed (311)
```

```bash
cd packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1: `exit=0`, no output. **`packages/ui` is clean and must
stay clean.** `tsconfig.json` sets `noUnusedLocals` and `noUnusedParameters`
(anchors `"noUnusedLocals": true` / `"noUnusedParameters": true`, hint
**`:15-16`** — a previous revision of this task said `:20-21`, which is wrong;
`:20` is `"declarationMap"` and `:21` is `"baseUrl"`), so an orphaned import is
a hard build failure, not a warning.

```bash
cd src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected — contract §1: **`6`**, all `TS2322` in `src/hooks/useEnrichment.ts` at
110, 111, 285, 286, 657, 658. This task now touches a dashboard file, so unlike
the previous revision it **does** check this gate — at Step 9.

---

- [ ] **Step 2: Write the failing `ProjectList` colour test**

```bash
mkdir -p packages/ui/src/components/navigation/__tests__
```

Create `packages/ui/src/components/navigation/__tests__/ProjectList.tokens.test.ts`:

```ts
/**
 * Task 1 guard — ProjectList colour classes.
 *
 * Source-inspection guard. Pattern: `trace/__tests__/statsSafeState.test.ts`
 * (anchor: `const SRC = readFileSync(`, hint `:24-27`) — the one test in
 * packages/ui that reads its own subject off disk, and the proof that
 * `__dirname` resolves under this vitest runner despite the package being
 * `"type": "module"` (package.json:5). `ModelCard.test.tsx` is NOT this
 * pattern: it imports and calls exported functions (hint `:16-17`).
 *
 * vitest.config.ts:14 sets `globals: false`, so describe/it/expect are imported.
 *
 * Two different defects are pinned here.
 *
 * 1. CLASSES THAT COMPILE TO NOTHING.
 *    `surface-elevated`, `surface-muted`, `surface-base`, `surface-sunken` are
 *    neither tokens in tokens/index.css nor colours in either tailwind.config.js.
 *    `destructive` IS a colour in packages/ui/tailwind.config.js (hint :127) and
 *    — after this same task's config fix — in src/prep/dashboard/tailwind.config.js
 *    too. This file still bans it, because contract §10's rule is unchanged:
 *    plan code writes `error`, and `--destructive` is literally `var(--error)`
 *    (tokens/index.css hint :200 light, :261 dark), so the two are the same
 *    colour and one spelling is enough.
 *    `var(--color-primary)` is dead everywhere: the token is `--primary`
 *    (tokens/index.css hint :191 light, :252 dark) and it holds a bare HSL
 *    triplet.
 *
 * 2. CLASSES THAT COMPILE BUT PAINT NOTHING.
 *    Swapping a dead class for a live one is not a fix if the live one resolves
 *    to the same colour as the ground beneath it. In dark, `--muted` is
 *    byte-identical to `--surface`; in light, `--muted` is byte-identical to
 *    `--surface-raised`. The second describe block therefore resolves the locked
 *    row's background class through the real token tables and asserts it differs
 *    from the list container's ground AND from the hover/selected ground, in
 *    BOTH themes.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const SRC = readFileSync(
  resolve(__dirname, '..', 'ProjectList.tsx'),
  'utf-8',
);

const CSS = readFileSync(
  resolve(__dirname, '..', '..', '..', 'tokens', 'index.css'),
  'utf-8',
);

/**
 * Merge every declaration block whose selector text contains `selector`, in
 * source order — the same way the cascade resolves them. tokens/index.css
 * declares `:root` eight times (hints `:24, :42, :73, :102, :117, :131, :149,
 * :168`) and the dark block once (`.dark,` / `[data-theme="dark"] {`, hints
 * `:228-229`). No block nests, so a flat brace scan is sufficient; verified
 * against the file's brace map.
 */
function tokenMap(selector: string): Record<string, string> {
  const map: Record<string, string> = {};
  let from = 0;
  for (;;) {
    const at = CSS.indexOf(selector, from);
    if (at === -1) break;
    const open = CSS.indexOf('{', at);
    const close = CSS.indexOf('}', open);
    if (open === -1 || close === -1) break;
    for (const line of CSS.slice(open + 1, close).split('\n')) {
      const decl = /^\s*(--[a-z0-9-]+)\s*:\s*([^;]+);/.exec(line);
      if (decl) map[decl[1]] = decl[2].trim();
    }
    from = close + 1;
  }
  return map;
}

const THEMES: Array<[string, Record<string, string>]> = [
  ['light', tokenMap(':root')],
  ['dark', tokenMap('[data-theme="dark"]')],
];

/** The bare `bg-*` class in a class string — ignores `hover:`/`focus:` variants. */
function bareBackground(classes: string): string | null {
  const m = /(?:^|\s)bg-([a-z-]+)(?:\/\d{1,3})?(?=\s|$)/.exec(classes);
  return m ? m[1] : null;
}

/**
 * The class string on the `isLocked &&` branch of the row's `cn(...)` call.
 * Single-quoted and containing a `bg-`, which distinguishes it from the two
 * double-quoted `isLocked && "opacity-40"` uses further down the file.
 */
const lockedBranch = /isLocked && '([^']*\bbg-[^']*)'/.exec(SRC)?.[1] ?? '';
const lockedBg = bareBackground(lockedBranch);

/** The ground class on the ProjectList container element. */
const containerBg = /flex flex-col h-full bg-([a-z-]+)/.exec(SRC)?.[1] ?? null;

const UNDEFINED_SURFACES = [
  'surface-elevated',
  'surface-muted',
  'surface-base',
  'surface-sunken',
];

describe('ProjectList colour classes compile', () => {
  for (const name of UNDEFINED_SURFACES) {
    it(`does not use the undefined class "${name}"`, () => {
      expect(SRC).not.toContain(name);
    });
  }

  it('still uses surface-raised, which is mapped in both tailwind configs', () => {
    expect(SRC).toContain('surface-raised');
  });

  it('uses no -destructive colour class (contract §10: plan code writes error)', () => {
    expect(SRC).not.toMatch(
      /\b(?:text|bg|border|ring|fill|stroke|from|via|to)-destructive\b/,
    );
  });

  it('references no var(--color-*) variable (the token is --primary)', () => {
    expect(SRC).not.toMatch(/var\(--color-[a-z-]+\)/);
  });
});

describe('ProjectList locked-row ground resolves to a visible token', () => {
  it('names a bare background class on the isLocked branch', () => {
    expect(lockedBranch).not.toBe('');
    expect(lockedBg).not.toBeNull();
  });

  it('names a bare background class on the list container', () => {
    expect(containerBg).not.toBeNull();
  });

  for (const [theme, tokens] of THEMES) {
    it(`resolves both grounds to declared tokens in the ${theme} theme`, () => {
      expect(tokens[`--${lockedBg}`]).toBeDefined();
      expect(tokens[`--${containerBg}`]).toBeDefined();
    });

    it(`keeps the locked ground distinct in the ${theme} theme`, () => {
      const locked = tokens[`--${lockedBg}`];
      expect(locked).toBeDefined();
      // Distinct from the list container's ground…
      expect(locked).not.toBe(tokens[`--${containerBg}`]);
      // …and from the hover / selected ground, or locked would read as selected.
      expect(locked).not.toBe(tokens['--surface-raised']);
    });
  }

  it('carries a non-transparent left rail, so the light theme has a cue too', () => {
    expect(lockedBranch).toContain('border-l-border');
  });
});
```

---

- [ ] **Step 3: Run it and verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.tokens.test.ts 2>&1 | tail -3
```

Expected — **10 of the 14 fail**:

```
 Test Files  1 failed (1)
      Tests  10 failed | 4 passed (14)
```

Exactly these ten:

| Test | Why it fails today (anchor) |
|---|---|
| `does not use the undefined class "surface-elevated"` | `hover:bg-surface-elevated` (`:214`) |
| `does not use the undefined class "surface-base"` | `bg-surface-base` (`:77`, `:137`) |
| `does not use the undefined class "surface-sunken"` | `bg-surface-sunken` (`:254`) |
| `uses no -destructive colour class` | `text-destructive` (`:157`, `:214`) |
| `references no var(--color-*) variable` | `var(--color-primary)` (`:159`) |
| `resolves both grounds to declared tokens in the light theme` | `--surface-base` / `--surface-sunken` are undeclared |
| `keeps the locked ground distinct in the light theme` | both resolve to `undefined`, i.e. equal |
| `resolves both grounds to declared tokens in the dark theme` | same |
| `keeps the locked ground distinct in the dark theme` | same |
| `carries a non-transparent left rail` | the branch is `'bg-surface-base'` only |

The four that pass now and must keep passing: `"surface-muted"` (never present
in this file), `still uses surface-raised`, and the two "names a bare background
class" extractor sanity checks.

---

- [ ] **Step 4: Make the six `ProjectList` edits**

In `packages/ui/src/components/navigation/ProjectList.tsx`. **Find each quoted
anchor; the line hint is only a hint.**

**The locked-row ground** (hint `:77`). Replace

```tsx
        isLocked && 'bg-surface-base', // Mute background
```

with

```tsx
        // --background is the one ground token that differs from the list's
        // --surface in BOTH themes; --muted is byte-identical to --surface in
        // dark (tokens/index.css:248 vs :235) and to --surface-raised in light
        // (:187 vs :175), so it would paint nothing. hover: is pinned too, or
        // hovering a locked row restores the ground it was recessed from. The
        // rail carries the cue in light, where the fill delta is only 2pt L.
        isLocked && 'bg-background hover:bg-background border-l-border',
```

`cn()` is `twMerge(clsx(...))` (`src/lib/utils.ts`, anchor `return twMerge(clsx(inputs));`,
hint `:9`), so the later `border-l-border` wins over the `border-l-transparent`
emitted at `:76` while `border-l-4` survives. Verified:

```
twMerge(
  'w-full text-left px-4 py-3 border-b border-border group relative overflow-hidden',
  'hover:bg-surface-raised transition-colors cursor-pointer',
  'border-l-4 border-l-transparent',
  'bg-background hover:bg-background border-l-border')
→ "w-full text-left px-4 py-3 border-b border-border group relative overflow-hidden
   transition-colors cursor-pointer border-l-4 bg-background hover:bg-background
   border-l-border"
```

`hover:bg-surface-raised` and `border-l-transparent` both drop out; `border-l-4`
survives. A locked row that is *also* `selected` (possible only if a selected
project is archived under you) likewise resolves to `bg-background` +
`border-l-border`, because the `isLocked` branch comes after the `selected`
branch — the recess wins over the selection rail, which is the right precedence
for a row you can no longer use.

**The lock overlay** (hint `:137`). Replace

```tsx
            <div className="absolute inset-0 z-0 bg-surface-base/50 flex items-center justify-center pointer-events-none">
```

with

```tsx
            /* Positioning host for the padlock only - no fill. It sits at
               z-0 beneath the row content (`relative z-10`), so it cannot dim
               anything; the content's own `opacity-40` does that. A second
               wash in the row's own ground token would composite to zero. The
               recess lives on the row element's isLocked branch. */
            <div className="absolute inset-0 z-0 flex items-center justify-center pointer-events-none">
```

**Use `/* … */`, not `{/* … */}`.** This position is the expression slot of
`{isLocked && (` (hint `:136`), not a JSX children slot, so a JSX comment there
is a **syntax error**. Writing `{/* … */}` here produces nine parse errors —
`TS1005`, `TS1382`, `TS17015`, `TS1381`, `TS1003`, `TS1128`, `TS1109` — and,
because *no test in `packages/ui` renders `ProjectList`*, the vitest suite still
reports all-green. Step 9's `tsc` is the only gate that catches it. Do not skip
Step 9.

This is contract §4: the overlay gets **no fill at all**, rather than a
`bg-background/50`-style replacement. The premise that it "must dim the row
content behind it" does not hold — the overlay is `z-0` and every content node
is `relative z-10` (hints `:143`, `:224`), so it renders *under* the content, and
a `/50` wash of the row's own `--background` over an opaque `--background` row is
arithmetically the same colour. Dropping the fill removes a dead class instead
of trading it for a second one, and the padlock badge
(`bg-surface p-1.5 rounded-full shadow-sm border border-border`, hint `:138`) now
reads against the recessed `--background` row rather than against an identical
ground.

**The deprioritized star** (hint `:157`). Replace

```tsx
                    ? 'text-destructive opacity-60'  // Red outline — deprioritized
```

with

```tsx
                    ? 'text-error opacity-60'  // Red outline — deprioritized
```

`--destructive` is declared as `var(--error)` (`tokens/index.css`, anchor
`--destructive: var(--error);`, hints `:200` light, `:261` dark), so `text-error`
is the identical colour — and it is the spelling contract §10 reserves for plan
code. It is mapped in both configs regardless of this task's config fix
(`src/prep/dashboard/tailwind.config.js`, anchor `error: {`, hint `:112-115`
pre-edit / `:116-119` post-edit).

**The exclusive-priority glow** (hint `:159`). Replace

```tsx
                      ? 'fill-primary text-primary drop-shadow-[0_0_4px_var(--color-primary)]'  // Gold with glow
```

with

```tsx
                      ? 'fill-primary text-primary drop-shadow-[0_0_4px_hsl(var(--primary))]'  // Gold with glow
```

There is no `--color-primary` anywhere in `tokens/index.css`; the token is
`--primary` (hints `:191` light, `:252` dark) and it holds a bare HSL triplet, so
it must be wrapped in `hsl()` at the point of use — the same form
`packages/ui/tailwind.config.js` uses (anchor `DEFAULT: 'hsl(var(--primary))',`,
hint `:114`). Contract §4.

**The delete button** (hint `:214`). Replace

```tsx
                    "p-1 hover:bg-surface-elevated rounded text-text-muted hover:text-destructive transition-all relative z-20 pointer-events-auto",
```

with

```tsx
                    "p-1 hover:bg-surface-raised rounded text-text-muted hover:text-error transition-all relative z-20 pointer-events-auto",
```

**The list container ground** (hint `:254`). Replace

```tsx
    <div className={cn('flex flex-col h-full bg-surface-sunken overflow-hidden relative', className)}>
```

with

```tsx
    <div className={cn('flex flex-col h-full bg-surface overflow-hidden relative', className)}>
```

Intentionally a visual no-op: `bg-surface-sunken` compiled to nothing, so the
list was transparent and showed the sidebar's own `bg-surface` through it.
Declaring `bg-surface` makes the ground explicit and — critically — makes the
guard's "locked ground ≠ container ground" comparison resolvable, which it
cannot be while the container names a non-existent token. Contract §4.

**Do not touch** `variant="destructive"` on the delete `<Button>` (hint `:112`).
Its classes live in `packages/ui/src/components/primitives/Button.tsx:13`, a
shared primitive — and Steps 6 and 7 are about to make that variant actually
paint, so changing it here would be working against the same task.

**Do not touch** `isLocked && "opacity-40"` at hints `:144` and `:224`. It is the
one locked-row treatment that renders today; the new fill supplements it rather
than replacing it.

---

- [ ] **Step 5: Run the `ProjectList` test and verify it passes**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.tokens.test.ts 2>&1 | tail -3
```

Expected:

```
 Test Files  1 passed (1)
      Tests  14 passed (14)
```

The four value assertions now resolve `--background` (`210 20% 98%` light /
`222 47% 11%` dark) against `--surface` (`0 0% 100%` / `217 33% 17%`) and
`--surface-raised` (`210 15% 96%` / `215 28% 22%`): all four comparisons unequal.

---

- [ ] **Step 6: Write the failing Tailwind-config parity guard**

```bash
mkdir -p packages/ui/src/components/primitives/__tests__
```

Create `packages/ui/src/components/primitives/__tests__/tailwindConfigParity.test.ts`:

```ts
/**
 * Task 1 guard — the two Tailwind colour maps must agree on `destructive`.
 *
 * Same source-inspection pattern as ProjectList.tokens.test.ts (precedent:
 * trace/__tests__/statsSafeState.test.ts). It reads text off disk rather than
 * importing the configs, because they live outside this package's Vite root and
 * a dynamic import across that boundary is a resolution risk the guard does not
 * need to take.
 *
 * WHY THIS EXISTS. The shipped dashboard compiles packages/ui's classes with
 * src/prep/dashboard/tailwind.config.js (its content globs include
 * "../../../packages/ui/src/**", hint :7). Storybook compiles them with
 * packages/ui/tailwind.config.js. The two maps had silently diverged, so
 * `variant="destructive"` rendered correctly in Storybook and emitted no CSS at
 * all in the product — proven by compiling the class list through the real
 * config with tailwindcss 3.4.19. ConfirmDialog's confirm button defaults to
 * that variant and is this plan's delete/archive confirmation surface
 * (contract §8), so the divergence has to be closed and then held closed.
 *
 * `__dirname` -> packages/ui/src/components/primitives/__tests__, so six `..`
 * reach the repo root.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const REPO = resolve(__dirname, '..', '..', '..', '..', '..', '..');
const UI_CONFIG = readFileSync(resolve(REPO, 'packages/ui/tailwind.config.js'), 'utf-8');
const APP_CONFIG = readFileSync(resolve(REPO, 'src/prep/dashboard/tailwind.config.js'), 'utf-8');
const TOKENS = readFileSync(resolve(__dirname, '..', '..', '..', 'tokens', 'index.css'), 'utf-8');
const BUTTON = readFileSync(resolve(__dirname, '..', 'Button.tsx'), 'utf-8');
const DIALOG = readFileSync(resolve(__dirname, '..', 'ConfirmDialog.tsx'), 'utf-8');

const DESTRUCTIVE_BLOCK =
  /destructive:\s*\{\s*DEFAULT:\s*'hsl\(var\(--destructive\)\)',\s*foreground:\s*'hsl\(var\(--destructive-foreground\)\)',\s*\}/;

describe('ConfirmDialog still depends on the destructive Button variant', () => {
  it("ConfirmDialog's confirm button defaults to variant='destructive'", () => {
    expect(DIALOG).toMatch(/variant\s*=\s*'destructive'/);
    expect(DIALOG).toContain('variant={variant}');
  });

  it('the destructive variant paints with bg-destructive / text-destructive-foreground', () => {
    const variant = /destructive:\s*"([^"]*)"/.exec(BUTTON)?.[1] ?? '';
    expect(variant).toContain('bg-destructive');
    expect(variant).toContain('text-destructive-foreground');
  });
});

describe('both Tailwind configs map destructive', () => {
  it('packages/ui/tailwind.config.js maps it', () => {
    expect(UI_CONFIG).toMatch(DESTRUCTIVE_BLOCK);
  });

  it('src/prep/dashboard/tailwind.config.js maps it too', () => {
    expect(APP_CONFIG).toMatch(DESTRUCTIVE_BLOCK);
  });
});

describe('the tokens the mapping points at are declared in both themes', () => {
  for (const name of ['--destructive', '--destructive-foreground']) {
    it(`${name} is declared twice (light :root and the dark block)`, () => {
      const hits = TOKENS.match(new RegExp(`^\\s*${name}:`, 'gm')) ?? [];
      expect(hits.length).toBeGreaterThanOrEqual(2);
    });
  }
});
```

```bash
cd packages/ui && npx vitest run src/components/primitives/__tests__/tailwindConfigParity.test.ts 2>&1 | tail -4
```

Expected — **exactly one of the six fails**, and it is the dashboard config one:

```
 Test Files  1 failed (1)
      Tests  1 failed | 5 passed (6)
```

The five that already pass are the load-bearing premises: `ConfirmDialog`
really does default to `destructive`, `Button` really does paint it with
`bg-destructive` / `text-destructive-foreground`, `packages/ui`'s config really
does map it, and both tokens really are declared in both themes. If any of those
five fails instead, **stop** — the premise this fix rests on has moved and the
mapping below may be the wrong repair.

---

- [ ] **Step 7: Map `destructive` in the dashboard config**

In `src/prep/dashboard/tailwind.config.js`, inside `theme.extend.colors`, insert
the block immediately **before** the `text` key, which is where
`packages/ui/tailwind.config.js` puts it relative to its neighbours. Anchor —
find this (hint `:95-96`):

```js
        text: {
          DEFAULT: 'hsl(var(--text))',
```

and replace it with:

```js
        destructive: {
          DEFAULT: 'hsl(var(--destructive))',
          foreground: 'hsl(var(--destructive-foreground))',
        },
        text: {
          DEFAULT: 'hsl(var(--text))',
```

That anchor is unique in the file — the Tremor blocks above use
`content: 'hsl(var(--text-muted))'`, never a `text: {` key. Verify before
editing:

```bash
grep -c "        text: {" src/prep/dashboard/tailwind.config.js   # expect 1
```

**Why exactly this shape.** It is byte-for-byte the mapping
`packages/ui/tailwind.config.js` already uses (anchor `destructive: {`, hint
`:127-130`). Only `DEFAULT` and `foreground` are mapped — same as `packages/ui`
— and deliberately no `muted`: `--error-muted` already carries its own alpha
(`0 84% 60% / 15%`, hint `:214`), so a Tailwind opacity modifier on it would
produce invalid CSS.

**The tokens exist.** Verified in `packages/ui/src/tokens/index.css`:

```
--destructive: var(--error);              (light :200,  dark :261)
--destructive-foreground: var(--background);  (light :201,  dark :262)
```

`--error` is `0 84% 60%` light (`:213`) / `0 75% 60%` dark (`:272`);
`--background` is `210 20% 98%` light (`:170`) / `222 47% 11%` dark (`:231`).
Both hold bare HSL triplets, so `hsl(var(--destructive))` and the
`hover:bg-destructive/90` modifier both resolve — confirmed by compiling through
the patched real config with tailwindcss 3.4.19:

```
.bg-destructive               { background-color: hsl(var(--destructive)) }
.text-destructive-foreground  { color: hsl(var(--destructive-foreground)) }
.hover\:bg-destructive\/90:hover { background-color: hsl(var(--destructive) / 0.9) }
```

Re-run the guard:

```bash
cd packages/ui && npx vitest run src/components/primitives/__tests__/tailwindConfigParity.test.ts 2>&1 | tail -3
```

Expected:

```
 Test Files  1 passed (1)
      Tests  6 passed (6)
```

#### Contrast of the resulting button — computed, both themes

Resolved through the real tokens; sRGB relative luminance per WCAG 2.x.

| | light | dark |
|---|---|---|
| `bg-destructive` = `hsl(var(--error))` | `hsl(0 84% 60%)` → **#ef4343** (L 0.2276) | `hsl(0 75% 60%)` → **#e64c4c** (L 0.2251) |
| `text-destructive-foreground` = `hsl(var(--background))` | `hsl(210 20% 98%)` → **#f9fafb** (L 0.9539) | `hsl(222 47% 11%)` → **#0f1729** (L 0.0087) |
| **label vs button fill** | **3.62:1** | **4.69:1** |
| **button fill vs dialog `bg-surface`** (`#ffffff` / `#1d283a`) | **3.78:1** | **3.88:1** |
| label vs hover fill (`/90` over the dialog surface) | 3.25:1 | 4.07:1 |
| *before this fix:* button fill vs dialog ground | **1.00:1** | **1.00:1** |

Verdicts, stated plainly rather than rounded in this task's favour:

- **WCAG 1.4.11 non-text contrast, 3:1 — PASS in both themes** (3.78 / 3.88).
  This is the gate contract §5a names, and it is the one this fix exists to
  close: before the mapping the fill was identical to the dialog panel, 1.00:1,
  so the control had no boundary at all.
- **WCAG 1.4.3 text contrast, 4.5:1 — dark PASSES (4.69), light FAILS (3.62).**
  The button label is `text-sm`, so the 3:1 large-text allowance does not apply.
  This is **not a regression introduced here** — it is the `--error` token's
  light-theme lightness, and `bg-error text-background` would land on exactly the
  same 3.62:1. Going from "invisible control" to "visible control whose label is
  0.88 short of AA" is a strict improvement, but it is not finished, and it is
  recorded as **TODO-1** below with the computed remedy.

---

- [ ] **Step 8: Run the whole `packages/ui` suite against the Step 1 baseline**

```bash
cd packages/ui && npx vitest run 2>&1 | tail -4
```

Expected — **+2 test files and +20 tests** over the contract §1 baseline of
23 files / 311 tests (14 from Step 2, 6 from Step 6):

```
 Test Files  25 passed (25)
      Tests  331 passed (331)
```

Any other delta is a regression this task caused.

---

- [ ] **Step 9: Typecheck both workspaces — the load-bearing gate**

```bash
cd packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected: `exit=0` with no output — unchanged from the contract §1 baseline.

This step is not a formality. No test in `packages/ui` imports or renders
`ProjectList` (the only importers are `index.ts:131`, `components/index.ts:16`,
`navigation/index.ts:2` and two story files), so Step 8 stays green even if
`ProjectList.tsx` does not parse. `tsc` is the only thing that catches the
`{/* … */}` mistake called out in Step 4, and the only thing that catches an
orphan left by `noUnusedLocals` / `noUnusedParameters` (`tsconfig.json:15-16`).

This task adds no imports to `ProjectList.tsx` and removes none. Both new test
files use every binding they declare — `SRC`, `CSS`, `tokenMap`, `THEMES`,
`bareBackground`, `lockedBranch`, `lockedBg`, `containerBg`,
`UNDEFINED_SURFACES`; and `REPO`, `UI_CONFIG`, `APP_CONFIG`, `TOKENS`, `BUTTON`,
`DIALOG`, `DESTRUCTIVE_BLOCK`.

```bash
cd src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected: **`6`** — unchanged from contract §1. A Tailwind config is not in the
dashboard `tsconfig`'s `include`, so this gate cannot move; running it proves
that rather than assuming it, because this task is the first one in the plan to
write under `src/prep/dashboard/`.

---

- [ ] **Step 10: Look at it in both themes**

The guards prove the tokens differ and the configs agree; only a human can
confirm the difference reads. `ProjectList` has no Storybook story of its own
yet — that is Task 12's job under contract §3 (**Task 1 adds no stories**).
Until then, check it in the app:

```bash
npm run dev
```

*The locked row:*

1. On the Free tier, hover a spare project row, click the `×`, then
   **Archive (Lock)** (anchor `<Lock className="w-3 h-3" /> Archive (Lock)`,
   hint `:107`). The row becomes locked.
2. In DevTools console: `document.documentElement.classList.add('dark')`.
   The locked row must sit visibly *below* its neighbours — a darker slab with a
   grey left rail, the padlock badge legible against it.
3. `document.documentElement.classList.remove('dark')`. The light-mode row shows
   a faint recess and — the load-bearing cue here — a clearly visible grey left
   rail where every other unselected row has none.
4. Hover the locked row. The recess must hold; it must not flash back to the
   hover ground.
5. Confirm no *selected* row's blue left rail was affected.

*The destructive button (the Step 7 fix):*

6. Hover any project row and click its `×`. The inline confirmation appears
   (`ProjectList.tsx` hint `:110-120`). Before this task its **Delete** button was
   a transparent rectangle with body-coloured text, visually indistinguishable
   from the label beside it. It must now render as a **solid red button with a
   near-white label**, and darken slightly on hover.
7. Toggle `.dark` and confirm the same button renders solid red with a
   **near-black** label — `--destructive-foreground` is `var(--background)`, so
   the label flips with the theme.
8. Press Escape to dismiss without deleting anything.

---

- [ ] **Step 11: Commit**

```bash
git add packages/ui/src/components/navigation/ProjectList.tsx \
        packages/ui/src/components/navigation/__tests__/ProjectList.tokens.test.ts \
        packages/ui/src/components/primitives/__tests__/tailwindConfigParity.test.ts \
        src/prep/dashboard/tailwind.config.js
git commit -m "fix(ui): ProjectList's locked-row treatment named colours that do not paint

Six colour references in ProjectList compiled to nothing in the shipped app.
bg-surface-base (:77, :137), hover:bg-surface-elevated (:214) and
bg-surface-sunken (:254) are neither tokens in tokens/index.css nor colours in
either tailwind config. text-destructive (:157, :214) is mapped in
packages/ui/tailwind.config.js but not in src/prep/dashboard/tailwind.config.js,
which is the config that compiles packages/ui for the product (its content globs
include ../../../packages/ui/src/**). And var(--color-primary) (:159) was never
declared at all; the token is --primary and it holds a bare HSL triplet, so the
drop-shadow now reads hsl(var(--primary)).

The locked row is now bg-background, not bg-muted. bg-muted would have been the
obvious swap and would have been just as invisible: in dark --muted
(tokens/index.css:248) is byte-identical to --surface (:235), which is the list
container's ground, and in light --muted (:187) is byte-identical to
--surface-raised (:175), which is the hover and selected ground. --background
differs from both in both themes. Because the light-mode delta is only ~2pt of
lightness, the locked branch also claims the 4px left border the row already
reserves, as border-l-border; twMerge keeps border-l-4 and drops the
border-l-transparent from the line above.

The z-0 lock overlay loses its fill entirely rather than gaining a new one: it
renders beneath the row content (relative z-10), so it never dimmed anything,
and a second wash in the row's own ground token composites to zero. It stays as
the padlock's positioning host, and the badge now reads against a recessed row.

The same config divergence had a worse victim than a star glyph. ConfirmDialog's
confirm button renders variant={variant}, defaulting to 'destructive', which
Button implements as bg-destructive text-destructive-foreground. The dashboard
config mapped no destructive colour, so compiling those classes through it
emitted no CSS at all: the app's primary destructive control was a transparent
rectangle with inherited body text inside a bg-surface dialog -- fill against
ground 1.00:1, no boundary. destructive is now mapped in the dashboard config
exactly as packages/ui maps it, pointing at --destructive (var(--error)) and
--destructive-foreground (var(--background)), both already declared in both
themes. Measured after: fill against the dialog ground 3.78:1 light and 3.88:1
dark, clearing WCAG 1.4.11's 3:1. The label clears 1.4.3 in dark at 4.69:1 and
still falls short in light at 3.62:1, which is the --error token's light
lightness rather than anything this change introduced; a token-level fix is
recorded as a TODO.

Two source-inspection guards hold both repairs. The first resolves ProjectList's
two ground classes through the real token tables in tokens/index.css and asserts
they differ from each other and from --surface-raised in both themes, so a future
swap to another colliding token fails there instead of shipping another invisible
treatment. The second asserts both tailwind configs carry the same destructive
block, that ConfirmDialog still defaults to that variant, and that Button still
paints it with those two classes -- so the configs cannot silently diverge again."
```

---

### Line-number ledger for the tasks that follow

**`packages/ui/src/components/navigation/ProjectList.tsx` grows from 303 to 314
lines.** Every later task that cites a line in this file must use the
post-Task-1 numbers — and should anchor on text regardless.

| Thing | Before | After |
|---|---|---|
| `isLocked &&` row-ground branch | `:77` | `:83` (comment `:77-82`) |
| lock overlay `<div>` | `:137` | `:148` (comment `:143-147`) |
| `{isLocked && (` opening the overlay | `:136` | `:142` |
| deprioritized star colour | `:157` | `:168` |
| exclusive-priority glow | `:159` | `:170` |
| star `<button>` block | `:145-193` | `:156-204` |
| delete `<button>` classNames | `:214` | `:225` |
| delete `<button>` block | `:210-221` | `:221-232` |
| path `<span>` | `:224` | `:235` |
| list container `<div>` | `:254` | `:265` |

Unmoved because they precede every edit: `ProjectListProps` `:8-26`,
`ProjectListItemProps` `:28-41`, the Pro `'locked'`→`'inactive'` normalisation
`:51`, `isToggleDisabled` `:57`, `handleClick` `:59-69`, the row wrapper
`:72-84`, the archive branch `:96-108`, `variant="destructive"` `:112`,
`onDelete?.(!isPro)` `:116`, the padlock badge `:138`.

**`src/prep/dashboard/tailwind.config.js` grows from 161 to 165 lines**, with
everything from the old `:95` shifted **+4**. No task in this plan edits that
file, and no task uses it as an edit anchor — every mention is a prose citation
— but the citations below are now off by four and should be read accordingly:

| Cited in | Cites | Now |
|---|---|---|
| this task, TODO-2 · `task-10.md` (hint in TODO 3) · `task-11.md` (hint in the `outline` note) | colour block `:79-119` | `:79-123` |
| `task-4.md` (hint in the `text-destructive` note) | block `:47-120`, `error` `:112-115` | `:47-124`, `:116-119` |
| `task-4.md` (hint in the `text-text-muted` note) · `task-11.md` (hint in the `text-text-muted` note) | `text` block `:95-99` / `:96-99` | `:99-103` |
| new | `destructive` block | `:95-98` |

Those same frozen tasks also state, in prose, that the dashboard config "maps no
`destructive`". **After this task that sentence is stale** — but every *decision*
it supports is unaffected, because all of them chose `error`, which is mapped in
both configs either way and remains what contract §10 requires of plan code. No
frozen task needs an edit. Specifically: `task-3.md`'s colour guard still bans
`destructive` in its own component and should keep doing so; `task-4.md`'s
`text-error` choice stands; `task-9.md`'s "no `destructive` colour class after
this commit" refers to `ProjectList.tsx` and stays true.

The `ConfirmDialog`-is-unstyled TODO rows carried by `task-3.md` (T3-TODO-4),
`task-6.md` (T6-TODO-2), `task-7.md` (T7-TODO-1), `task-8.md`, `task-9.md` and
`task-12.md` are **closed by this commit** for `destructive`. Their sibling
concerns — `input`, `accent`, `secondary` — are not, and stay open as TODO-2
below.

### Recorded, not fixed — do not let this commit close them

1. **The destructive button's label is 3.62:1 in the light theme.** Measured in
   Step 7: `#f9fafb` on `#ef4343`. WCAG 1.4.3 wants 4.5:1 for `text-sm`, and
   light is the app's default theme (contract §5a; `App.tsx` anchor
   `localStorage.getItem('prep_ui_mode') ?? 'light'`). Non-text contrast (1.4.11,
   3:1) passes at 3.78:1, so the control is now properly bounded — the shortfall
   is the label. The cause is the token, not the wiring: `--error` is
   `0 84% 60%` in light, and `bg-error text-background` would measure the same.
   Computed remedy: **`--error: 0 84% 48%`** in the light `:root` block reaches
   **4.65:1** (`#e11414` on `#f9fafb`); `50%` reaches only 4.33:1 and `55%` only
   4.03:1. That is a one-token change with app-wide reach — every `text-error`,
   `bg-error`, `border-error/30` surface in both workspaces moves with it,
   including `ConfirmDialog`'s own chrome — so it belongs to a design-system
   pass with its own contrast sweep, not to this plan.
2. **`--secondary`, `--accent` and `--input` are declared as tokens but still
   unmapped in the dashboard config** (`tokens/index.css:196-202`, `:257-263` vs
   the dashboard's colour block; `packages/ui/tailwind.config.js` maps all three
   at hints `:112`, `:119`, `:123`). This is visible in the very dialog Step 7
   just repaired: `ConfirmDialog`'s **Cancel** button is `variant="outline"`
   (anchor `variant="outline"`, hint `:110`), which `Button.tsx:14` implements as
   `border border-input bg-background hover:bg-accent hover:text-accent-foreground`
   — so it has no border and no hover in the shipped app, sitting beside a
   now-solid red Delete. Same root cause as the one this task fixed, and worth
   one deliberate pass rather than one class at a time. The parity guard added in
   Step 6 is the natural place to extend once that pass happens.
3. **`ProjectList` has no Storybook story.** Task 12 owns every story file
   (contract §3) and should add one with a locked row rendered under both the
   light and `.dark` decorators, so the treatment this task repairs is
   reviewable rather than only asserted.
4. **Config parity is asserted for one colour, not enumerated.** Step 6's guard
   pins `destructive` because that is what this task fixed. The durable version
   walks every colour key in `packages/ui/tailwind.config.js` and requires the
   dashboard config to carry it — which would fail today on `input`, `secondary`,
   `accent` and `primary.foreground`, i.e. it cannot be written until TODO-2 is
   done. Sequence it after, not before.

---

## Task 2: Carry auto-build intent and status-knownness onto `ProjectSummary`

The row indicator strip (Task 4) reads `ProjectSummary`. This task puts the two
facts it needs onto that type, maps them in `toProjectSummary`, and closes the
one write path that left them stale. It also stands up the dashboard workspace's
first vitest config, because the mapper is dashboard-side code and
`packages/ui`'s runner cannot reach it.

Both field names are fixed by **contract §2** and may not be renamed:

```ts
auto_rebuild_enabled?: boolean;   // config.auto_rebuild.enabled — PERSISTED INTENT (see §6)
status_known?: boolean;           // ps !== null || building — gates the build dot (see §5)
```

**Contract §6 governs what `auto_rebuild_enabled` may be said to mean.**
`config.auto_rebuild.enabled` is persisted intent. The live watcher starts from a
separate localStorage flag, `prep_index_auto_rebuild` (`useTraceSystem.ts:136`,
arriving in this hook as `deps.indexAutoRebuild` → `indexAutoRebuildRef`
`useProjectManager.ts:100-101`, read at `:381`), reconciled with
`config.auto_config.fastSync` (`useTraceSystem.ts:896`). Nothing on either side
of the wire reads `auto_rebuild.enabled` to launch a watcher. Every piece of copy
this task writes therefore says **configured** — never "on", "armed", or "watcher
running". Task 4's indicator `aria-label` is `Auto-build configured`, also §6.
The divergence between the two switches is a real product bug and is recorded as
a TODO row at the end of this task, not fixed here.

**Contract §5 governs `status_known`.** `projectStatuses` is a
`Record<string, ProjectStatus>` that is only ever added to
(`useProjectManager.ts:111`; written at `:166`, `:198`, `:265` and `:361`, never
cleared on project switch), and `buildingProjects` is a live set. So `status` is
truthful for any project whose status has ever been fetched **and** for any project
currently building. `status_known: ps !== null || building` is exactly that
predicate, and Task 4 renders the build dot iff it is true — **not** gated on
selection.

**Contract §3 ownership.** This task is the **sole owner** of
`src/prep/dashboard/vitest.config.ts` (`environment: 'happy-dom'`) — Task 11 must
not create it — and the **sole owner** of the `handleSaveConfig` +
`await refreshProjects()` edit at `useProjectManager.ts:504` — Task 8 must not
repeat it. This task does **not** touch `packages/ui/src/index.ts:131-132`
(Task 4) and adds **no** Storybook stories (Task 12).

**Contract §12 (TDZ) is satisfied without action here.** `refreshProjects` is
declared at `:154`, well above `handleSaveConfig` at `:484`, so adding it to that
dep array creates no temporal-dead-zone hazard. The `selectedProject` memo at
`:660` is untouched by this task; hoisting it is Task 8's job.

**Findings dispositions** (`findings/task-2.md`):

1. *[CRITICAL] `config.auto_rebuild.enabled` arms nothing* — **substance adopted
   in full, remedy partly declined.** The finding's evidence is correct and I
   re-verified it: `grep -n prep_index_auto_rebuild src/prep/dashboard/src/hooks/useTraceSystem.ts`
   returns `:136`, `:494`, `:562`, and no Python reads `auto_rebuild.enabled` to
   start a watcher. **Declined:** re-sourcing the field to `auto_config.fastSync`
   and renaming it `auto_build_enabled` — contract §2 pins both the source
   (`config.auto_rebuild.enabled`) and the symbol (`auto_rebuild_enabled`), and
   five downstream tasks bind that symbol. **Adopted:** every piece of copy the
   finding objected to. The JSDoc, the inline comments, the test names and the
   commit message say "configured", never "armed". Adopted too: the panel gets
   **no** auto-build editor (contract §6 — there is no `onSetAutoBuild` anywhere
   in this plan), so the "control that lies about what it does" never ships.
2. *[HIGH] `projects[].config` goes stale after a Settings save* — **adopted.**
   Steps 6-8 add the failing test, the `await refreshProjects()`, and the
   dep-array fix. The finding's own caveat is honoured: `handleToggleActive` and
   the priority handler keep their optimistic `setProjects` and are not touched.
3. *[MEDIUM] the test is orphaned* — **adopted.** Step 1 gives the workspace a
   real `vitest.config.ts` and a `test` script, so the suite is invocable as
   `npm test -w code-index-dashboard`. The "Plan-level requirement" note at the
   end of this task gives the exact line the plan's Final-verification block
   (`D1a_PLAN…md:2093-2100`) must carry. The turbo/root wiring the finding called
   optional is **declined** here and filed as a TODO: root `package.json:12-17`
   has scripts `dev`/`build`/`lint`/`typecheck` only, and `turbo.json:3-22`
   declares no `test` task, so `turbo run test` would need a new root script that
   fans out to three suites — a green-gate change over packages this plan never
   touches.
4. *[MEDIUM] a whole second test environment for one `??`* — **declined on the
   verdict, adopted on the substance.** The environment is no longer
   hypothetical: Step 1 configures it explicitly, so nothing "silently picks up
   the root config". And the payoff is no longer one `??` — the suite also covers
   `status_known` (the gate contract §5 rests on) and the save-path
   reconciliation of finding 2, neither of which can be tested from
   `packages/ui`, because `useProjectManager` lives in the dashboard workspace.

**Files:**
- Modify: `packages/ui/src/types.ts` — `ProjectSummary` (`:63-75`), two fields appended after `priority_level?: PriorityLevel;` at `:74`
- Modify: `src/prep/dashboard/src/hooks/useProjectManager.ts` — `:29` (export the mapper), `:40-41` (two new mappings), `:504`/`:509` (`handleSaveConfig`)
- Create: `src/prep/dashboard/vitest.config.ts`
- Modify: `src/prep/dashboard/package.json` — `scripts` block only (`:7-11`)
- Create: `src/prep/dashboard/src/hooks/__tests__/toProjectSummary.test.ts` (the `__tests__/` directory does **not** exist under `src/hooks/` yet — `mkdir -p` it)
- Create: `src/prep/dashboard/src/hooks/__tests__/saveConfigRefresh.test.tsx`

**No backend change.** `project_to_dict` already ships the whole `config` object
for every project in the list response (`src/prep/services/project_helpers.py:73-88`,
`"config": proj.config` at `:79`), and `toProjectSummary` already reads
`p.config?.priority_level` off it (`useProjectManager.ts:40`).

**Call sites — nothing is orphaned.**
`grep -rn "toProjectSummary" src packages --include=*.ts --include=*.tsx` returns
exactly two hits before this task, both inside `useProjectManager.ts`: the
declaration (`:29`) and the `projectSummaries` memo (`:669`). Nothing else
constructs a `ProjectSummary` in the dashboard workspace. Both new fields are
**optional**, so no existing `ProjectSummary` literal — including
`packages/ui/src/stories/navigation/AppShell.stories.tsx` and
`packages/ui/src/stories/dashboard/FullDashboard.stories.tsx` — gains a required
key, and `noUnusedLocals` / `noUnusedParameters` (`packages/ui/tsconfig.json:15-16`,
`src/prep/dashboard/tsconfig.json:15-16`) have nothing new to catch. This task
removes no prop from anything.

---

- [ ] **Step 0: Start clean and confirm the contract §1 baselines**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output** (Task 1 is committed, nothing else in flight).

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1: `exit=0`, no output.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep "error TS" | sed 's/(.*//' | sort | uniq -c
```

Expected — contract §1, the dashboard's standing 6-error baseline:

```
   6 src/hooks/useEnrichment.ts
```

All six are `TS2322: Type 'string | null | undefined' is not assignable to type
'string | undefined'` at `(110,5) (111,5) (285,9) (286,9) (657,7) (658,7)`.
"Unchanged" below always means *exactly these six lines and nothing else*.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected — contract §1's `23 files / 311 tests` **plus Task 1's `+14 tests` in
one new file**, i.e. `Test Files 24 passed (24)` · `Tests 325 passed (325)`.
This task adds **no** `packages/ui` test, so that number must not move.

The dashboard has **no** test runner at this point — Step 1 creates it.

---

- [ ] **Step 1: Give the dashboard workspace a test runner**

`src/prep/dashboard` has two test files today
(`src/components/settings/v2/__tests__/routeParser.test.ts`, `devGate.test.ts`)
and nothing that can run them: `package.json:7-11` declares only
`dev`/`build`/`preview`, and there is no `vitest.config.*` — only `vite.config.ts`,
which has no `test` block. Running `npx vitest` there would fall back to
`vite.config.ts` with vitest's own defaults (`environment: 'node'`, vitest's
default include glob). Configure it explicitly instead. Contract §3 makes this
file **Task 2's alone**, with `environment: 'happy-dom'`.

Create `src/prep/dashboard/vitest.config.ts`:

```ts
/**
 * The dashboard workspace's test runner.
 *
 * Deliberately separate from vite.config.ts: that config carries the dev
 * server's proxy table (14 upstream entries) and its `server.fs.allow` root,
 * none of which a headless test run wants. The @prep/ui aliases are copied
 * from it verbatim — the hooks under test import the package by name, and the
 * workspace symlink resolves to a `dist/` build that is not rebuilt on every
 * source edit.
 *
 * vitest, happy-dom, @vitejs/plugin-react and @testing-library/react resolve
 * from the hoisted node_modules at the worktree root. This workspace does not
 * declare them itself — see the TODO rows at the end of Task 2.
 */
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

const uiSrcPath = new URL('../../../packages/ui/src', import.meta.url).pathname

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: [
      // Bare import '@prep/ui' -> index.ts
      { find: /^@prep\/ui$/, replacement: `${uiSrcPath}/index.ts` },
      // Sub-path imports '@prep/ui/foo' -> src/foo
      { find: /^@prep\/ui\/(.*)$/, replacement: `${uiSrcPath}/$1` },
    ],
    extensions: ['.ts', '.tsx', '.js', '.jsx', '.json'],
  },
  test: {
    // happy-dom, not node (contract §3): useProjectManager's build poll reads
    // `document.hidden` (useProjectManager.ts:261), and Step 6's test renders
    // a hook with @testing-library/react.
    environment: 'happy-dom',
    // Matches packages/ui/vitest.config.ts:14 — every test file imports
    // describe/it/expect from 'vitest' explicitly.
    globals: false,
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
  },
})
```

No `setupFiles`: `packages/ui/vitest.setup.ts` exists to load
`@testing-library/jest-dom/vitest` and shim React Flow's measurements, and
neither test added here makes a DOM assertion or renders a component.

In `src/prep/dashboard/package.json`, add the `test` script — **scripts block
only**, leave `dependencies` and `devDependencies` untouched so no lockfile
change is dragged into a UI refactor:

```json
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build",
    "preview": "vite preview",
    "test": "vitest run"
  },
```

Run it — the two pre-existing test files must pass before anything is added:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm test -w code-index-dashboard 2>&1 | tail -6
```

Expected — the workspace's first green run, `+2 files / +12 tests` where there
was no runner at all:

```
 Test Files  2 passed (2)
      Tests  12 passed (12)
```

10 from `routeParser.test.ts`, 2 from `devGate.test.ts`.

> A `Browserslist: browsers data (caniuse-lite) is 8 months old` notice prints on
> runs where `@vitejs/plugin-react`'s Babel pass actually transforms a file. It
> is pre-existing repo noise, not a failure, and it is not a signal about this
> task either way.

---

- [ ] **Step 2: Write the failing mapping test**

```bash
mkdir -p /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard/src/hooks/__tests__
```

Create `src/prep/dashboard/src/hooks/__tests__/toProjectSummary.test.ts`:

```ts
/**
 * The row indicator strip reads ProjectSummary, so the mapping from the list
 * endpoint's payload is the contract the whole strip rests on.
 *
 * auto_rebuild_enabled is *configured intent*, not live watcher state: the
 * watcher is started from the global localStorage flag prep_index_auto_rebuild
 * (useTraceSystem.ts:136, reaching this hook as deps.indexAutoRebuild ->
 * indexAutoRebuildRef at :100-101, read at :381), never from this config key.
 * The test names below say "configured" for that reason (contract §6).
 */
import { describe, it, expect } from 'vitest'
import type { ProjectListItem, ProjectStatus } from '@prep/ui'
import { toProjectSummary } from '../useProjectManager'

const base: ProjectListItem = {
  id: 'p1',
  name: 'Demo',
  path: '/tmp/demo',
  mode: 'standalone',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  activity_status: 'active',
}

const withConfig = (config: Record<string, unknown>): ProjectListItem =>
  ({ ...base, config } as unknown as ProjectListItem)

const freshStatus = {
  building: false,
  stale: false,
  index: { exists: true, total_chunks: 42, last_build_at: '2026-01-02T00:00:00Z' },
} as unknown as ProjectStatus

describe('toProjectSummary auto_rebuild_enabled', () => {
  it('is true when auto-build is configured on', () => {
    const s = toProjectSummary(withConfig({ auto_rebuild: { enabled: true } }), null, false)
    expect(s.auto_rebuild_enabled).toBe(true)
  })

  it('is false when auto-build is configured off', () => {
    const s = toProjectSummary(withConfig({ auto_rebuild: { enabled: false } }), null, false)
    expect(s.auto_rebuild_enabled).toBe(false)
  })

  it('is false when the project ships no config at all', () => {
    const s = toProjectSummary(base, null, false)
    expect(s.auto_rebuild_enabled).toBe(false)
  })
})

describe('toProjectSummary status_known', () => {
  it('is false when no status has ever been fetched for this project', () => {
    const s = toProjectSummary(base, null, false)
    expect(s.status_known).toBe(false)
    expect(s.status).toBe('pending')
  })

  it('is true once a status exists, even for an unselected project', () => {
    const s = toProjectSummary(base, freshStatus, false)
    expect(s.status_known).toBe(true)
    expect(s.status).toBe('fresh')
  })

  it('is true while the project is building, before any status arrives', () => {
    const s = toProjectSummary(base, null, true)
    expect(s.status_known).toBe(true)
    expect(s.status).toBe('building')
  })
})
```

The two `as unknown as` casts are deliberate and minimal. `ProjectConfig`
(`packages/ui/src/types.ts:946-965`) requires six keys the mapper never reads,
and `ProjectStatus` (`:1067-1082`) requires full `trace`/`watch` blocks it never
touches. Every other field on `base` is real and typed — no blanket `as any` on
the fixture, so a future rename of `ProjectListItem`'s required fields
(`packages/ui/src/api/types.ts:25-30`) still breaks this test loudly. The last
two `status_known` cases pin contract §5 directly: knowledge, not selection.

---

- [ ] **Step 3: Run the test to verify it fails**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx vitest run src/hooks/__tests__/toProjectSummary.test.ts 2>&1 | tail -6
```

Expected: FAIL — `Test Files 1 failed (1)` · `Tests 6 failed (6)`, every one of
the six reporting

```
TypeError: (0 , toProjectSummary) is not a function
```

because the mapper is still module-private at `useProjectManager.ts:29`, so the
named import resolves to `undefined`.

---

- [ ] **Step 4: Declare the fields and map them**

In `packages/ui/src/types.ts`, inside `ProjectSummary`, immediately after
`priority_level?: PriorityLevel;` (`:74`) and before the closing brace (`:75`):

```ts
  /**
   * Whether auto-build is *configured* on for this project — sourced from
   * `config.auto_rebuild.enabled`, which the list endpoint ships for every
   * project (`project_to_dict`, `services/project_helpers.py:79`).
   *
   * PERSISTED INTENT, NOT LIVE WATCHER STATE. The dashboard starts watchers
   * from the global localStorage flag `prep_index_auto_rebuild`
   * (`useTraceSystem.ts:136`, arriving here as `deps.indexAutoRebuild` ->
   * `indexAutoRebuildRef`, `useProjectManager.ts:100-101`, read at `:381`)
   * reconciled with `config.auto_config.fastSync`. Nothing on either side of
   * the wire reads this key to launch a watcher, so a surface built on it says
   * "Auto-build configured" — never "on", "armed", or "watcher running".
   */
  auto_rebuild_enabled?: boolean;
  /**
   * Whether `status` reflects a real observation or the mapper's fallback.
   *
   * `projectStatuses` in useProjectManager is a never-cleared accumulator
   * keyed by project id, so `status` is truthful for any project whose status
   * has ever been fetched, and for any project currently building — but
   * `deriveStatus` also returns 'pending' when no status exists at all, which
   * is indistinguishable from a genuinely queued build. Render build-status
   * affordances only when this is true.
   */
  status_known?: boolean;
```

Both are **optional**, so no existing `ProjectSummary` literal needs to change.

> **Why `status_known` rather than widening `StatusState`.** `status` is a
> *required* field (`types.ts:68`) and `StatusState` (`types.ts:9-17`) has no
> "unknown" member. Adding one is an immediate compile error in
> `StatusBadge.tsx`, whose `statusConfig` is an exhaustive
> `Record<StatusState, …>`, and it would ripple through every file that
> references the union — including Task 3's new `dot` variant. A sibling boolean
> gives Task 4 the gate contract §5 asks for without touching the union at all.

In `src/prep/dashboard/src/hooks/useProjectManager.ts`, export the mapper —
replace line `29`:

```ts
function toProjectSummary(p: ProjectListItem, ps: ProjectStatus | null, building: boolean): ProjectSummary {
```

with:

```ts
/**
 * Exported for the mapping tests under __tests__/ — the row indicator strip
 * reads ProjectSummary, so this mapper is the contract the whole strip rests on.
 */
export function toProjectSummary(p: ProjectListItem, ps: ProjectStatus | null, building: boolean): ProjectSummary {
```

and add the two mappings at the end of its returned object, directly after the
`priority_level` entry (`:40-41`), so the tail of the return block reads:

```ts
    priority_level: (p.config?.priority_level as PriorityLevel | undefined)
      ?? (p.config?.is_starred ? 'boost' : 'none'),
    // Persisted intent, not live watcher state — see the JSDoc on
    // ProjectSummary.auto_rebuild_enabled.
    auto_rebuild_enabled: p.config?.auto_rebuild?.enabled ?? false,
    // Mirrors deriveStatus's own guard above: `building` wins, then `!ps`
    // falls back to 'pending'. projectStatuses is never cleared, so a
    // previously-visited project still has real status to show.
    status_known: ps !== null || building,
  }
}
```

`status_known` mirrors `deriveStatus`'s guard (`:21-22`: `building` wins, then
`!ps` falls back to `'pending'`), so the two can never disagree. No import is
added or removed in either file.

---

- [ ] **Step 5: Run the test to verify it passes**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx vitest run src/hooks/__tests__/toProjectSummary.test.ts 2>&1 | tail -5
```

Expected: PASS — `Test Files 1 passed (1)` · `Tests 6 passed (6)`.
That is **+6 tests in this file** over the Step 1 dashboard run.

---

- [ ] **Step 6: Write the failing save-reconciliation test**

The row indicators read `projects[].config`, which only `refreshProjects()`
replaces (`:154-161`, `setProjects(data.projects)` at `:157`). `handleSaveConfig`
(`:484-509`) PUTs the config and then only calls `setConfigDirty(false)` at
`:504` — it never touches `projects`. Meanwhile the Settings "Live updates"
toggle writes *exactly* `auto_rebuild.enabled` through that path
(`src/prep/dashboard/src/components/settings/v2/pages/TraceIndexing.tsx:53-63` →
`handleProjectConfigChange` → the 500 ms autosave at `App.tsx:553-560` →
`handleSaveConfig`). So the indicator this task adds goes stale the moment the
user changes it.

Create `src/prep/dashboard/src/hooks/__tests__/saveConfigRefresh.test.tsx`:

```tsx
/**
 * The row indicators read projects[].config. handleSaveConfig is the write path
 * the Settings "Live updates" toggle uses
 * (settings/v2/pages/TraceIndexing.tsx:53-63), and it used to leave projects[]
 * untouched — so the indicator kept the pre-save value until a reload.
 *
 * The refetch is preferred over an optimistic merge because the server can
 * rewrite what it was sent: PUT /projects/{id} forces auto_rebuild.enabled =
 * False whenever the effective pipeline_mode is reverse_engineer
 * (src/prep/api/routers/projects/crud.py:384-394), and refuses the write
 * outright when it is being turned on (:377-383, HTTP 400).
 */
import * as React from 'react'
import { describe, it, expect, vi } from 'vitest'
import { renderHook, act, waitFor } from '@testing-library/react'
import { ApiClientProvider, type ApiClient, type ProjectListItem, type ProjectStatus } from '@prep/ui'
import { useProjectManager } from '../useProjectManager'

const project = (enabled: boolean): ProjectListItem =>
  ({
    id: 'p1',
    name: 'Demo',
    path: '/tmp/demo',
    mode: 'standalone',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    activity_status: 'active',
    config: {
      include_globs: ['**/*.ts'],
      exclude_globs: [],
      max_file_bytes: 400_000,
      use_gitignore: true,
      trace: { enabled: false },
      auto_rebuild: { enabled, debounce_ms: 5000 },
    },
  } as unknown as ProjectListItem)

const idleStatus = {
  building: false,
  stale: false,
  index: { exists: true, total_chunks: 1 },
} as unknown as ProjectStatus

describe('handleSaveConfig', () => {
  it('reconciles projects[] so the row indicator is not stale', async () => {
    // The stub server flips the stored value when the PUT lands, so a stale
    // projects[] and a reconciled one are distinguishable.
    let enabled = false
    const api = {
      listProjects: vi.fn(async () => ({ projects: [project(enabled)], total: 1 })),
      getProject: vi.fn(async () => ({ project: project(enabled) })),
      getProjectStatus: vi.fn(async () => idleStatus),
      updateProject: vi.fn(async () => {
        enabled = true
        return { project: project(true) }
      }),
    } as unknown as ApiClient

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(ApiClientProvider, { client: api, children })

    const { result } = renderHook(() => useProjectManager({ onError: () => {} }), { wrapper })

    await act(async () => {
      await result.current.refreshProjects()
    })
    await waitFor(() => expect(result.current.selectedProjectId).toBe('p1'))
    expect(result.current.projectSummaries[0].auto_rebuild_enabled).toBe(false)

    await act(async () => {
      await result.current.handleSaveConfig()
    })
    await waitFor(() =>
      expect(result.current.projectSummaries[0].auto_rebuild_enabled).toBe(true),
    )
    expect(api.listProjects).toHaveBeenCalledTimes(2)
  })
})
```

Three deliberate choices in the fixture:

- `getProjectStatus` **resolves** rather than rejecting. The hydration effect
  retries a rejection twice on real 2 s / 4 s timers (`:192`, `delays = [2000, 4000]`); resolving
  keeps the test off timers entirely and still exercises the real selection path.
  `building: false` means the auto-poll effect never starts — its guard at `:256`
  returns unless the backend reports `building`.
- `selectedProjectId` is set by the auto-select effect (`:243-247`), not by hand —
  the test drives the hook the way the app does.
- `React.createElement` rather than JSX for the wrapper, so the file's only JSX
  need is none at all; the config's `@vitejs/plugin-react` covers it either way.

---

- [ ] **Step 7: Run the test to verify it fails**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx vitest run src/hooks/__tests__/saveConfigRefresh.test.tsx 2>&1 | tail -20
```

Expected: FAIL — `Test Files 1 failed (1)` · `Tests 1 failed (1)`, the final
`waitFor` (the `auto_rebuild_enabled` assertion after `handleSaveConfig`) timing
out after ~1 s with

```
- Expected
+ Received

- true
+ false
```

That is the stale row, reproduced: the PUT landed, the server's stored value
flipped, and `projectSummaries[0].auto_rebuild_enabled` is still the pre-save
`false`.

---

- [ ] **Step 8: Reconcile `projects[]` after a successful save**

In `src/prep/dashboard/src/hooks/useProjectManager.ts`, inside `handleSaveConfig`,
after the `await api.updateProject(...)` call succeeds — this replaces the lone
`setConfigDirty(false)` at `:504` and the dep array at `:509`:

```ts
      setConfigDirty(false)
      // The row indicators read projects[].config, and the Settings "Live
      // updates" toggle writes auto_rebuild.enabled through this very path
      // (settings/v2/pages/TraceIndexing.tsx:53-63). Without this the row kept
      // the pre-save value until a reload. Refetch rather than merge locally:
      // the server can rewrite what it was sent (api/routers/projects/crud.py
      // forces auto_rebuild.enabled = False for a reverse_engineer project),
      // so only its response is authoritative.
      await refreshProjects()
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn’t save settings. Please try again.', 'warning')
    }
  }, [api, projectConfig, selectedProjectId, refreshProjects])
```

Keep the `'Couldn’t save settings. Please try again.'` escape exactly as it
is in the file — it is a `’` escape in source, not a literal apostrophe.

`refreshProjects` is a `useCallback` declared at `:154` with deps `[api]`, so it
is stable across renders and adding it to this dep array neither loops nor hits
contract §12's TDZ trap (it is declared 330 lines above this handler).

Cost check: `handleSaveConfig` has exactly one caller, the 500 ms debounced
autosave effect at `App.tsx:553-560`, and it only fires while `configDirty` is
set — one extra `GET /projects` per settled edit, not per keystroke.

Deliberately **not** changed: `handleToggleActive` (`:520`), `handleCyclePriority`
(`:598`) and the archive/unarchive/delete handlers. They already keep
the row in sync with an optimistic `setProjects`, and the one server rejection
they can provoke (`crud.py:377-383`, HTTP 400) lands in a `catch` that already
calls `refreshProjects()`. A success-path refetch there would be a second round
trip for nothing.

---

- [ ] **Step 9: Run the whole dashboard suite to verify it passes**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm test -w code-index-dashboard 2>&1 | tail -6
```

Expected — **+2 files / +7 tests** over the Step 1 run (12 pre-existing, +6
mapping, +1 reconciliation):

```
 Test Files  4 passed (4)
      Tests  19 passed (19)
```

---

- [ ] **Step 10: Typecheck both workspaces against the contract §1 baselines**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1: `exit=0`, no output. **`packages/ui` is clean and must
stay clean.**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep "error TS" | sed 's/(.*//' | sort | uniq -c
```

Expected — contract §1's 6-error baseline, unmoved:

```
   6 src/hooks/useEnrichment.ts
```

In particular **no** line for `src/hooks/__tests__/`. That directory *is*
typechecked: `src/prep/dashboard/tsconfig.json:24` sets `"include": ["src"]`, and
`:15-16` set `noUnusedLocals` / `noUnusedParameters`, so an unused import in a new
test file is `TS6196` and a hard build failure — delete the import rather than
suppressing it. (`vitest.config.ts` sits outside `src/`, so it is typechecked by
neither `tsconfig.json` nor `tsconfig.node.json`, whose `include` is
`["vite.config.ts"]`.)

Then prove the `packages/ui` type change is purely additive:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected — **unchanged from Step 0**: `Test Files 24 passed (24)` ·
`Tests 325 passed (325)` (contract §1's 23/311 plus Task 1's +14). Both new
fields are optional; no fixture or story gains a required key.

---

- [ ] **Step 11: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/types.ts \
        src/prep/dashboard/src/hooks/useProjectManager.ts \
        src/prep/dashboard/vitest.config.ts \
        src/prep/dashboard/package.json \
        src/prep/dashboard/src/hooks/__tests__/toProjectSummary.test.ts \
        src/prep/dashboard/src/hooks/__tests__/saveConfigRefresh.test.tsx
git commit -m "feat(ui): ProjectSummary carries auto-build intent and status-knownness

The row indicator strip needs two facts the summary did not carry.

auto_rebuild_enabled comes from config.auto_rebuild.enabled, which the list
endpoint already ships for every project (project_to_dict, project_helpers.py:79).
It is persisted intent, not live watcher state: the dashboard starts watchers
from the global localStorage flag prep_index_auto_rebuild (useTraceSystem.ts:136)
reconciled with config.auto_config.fastSync, and nothing on either side of the
wire reads this key to launch one. The type, its JSDoc and the test names all say
'configured', so no surface built on it can claim a running watcher.

status_known distinguishes 'a status was observed' from 'no status yet'.
projectStatuses is a never-cleared accumulator, so status is truthful for any
project it holds an entry for and for any project currently building;
deriveStatus's 'pending' fallback is otherwise indistinguishable from a genuinely
queued build. The build dot gates on this, not on selection.

handleSaveConfig now refetches the project list on success. The rows read
projects[].config and the Settings 'Live updates' toggle writes exactly that key
through this path, so without the refetch the indicator kept the pre-save value
until a reload. Refetch rather than local merge, because the server can rewrite
what it was sent: a reverse-engineering project has auto_rebuild.enabled forced
back to False.

Adds the dashboard workspace's first vitest config and a test script. Two test
files already lived under src/ with nothing able to run them."
```

---

### Consumed by later tasks

| Symbol | Where | Who reads it |
|---|---|---|
| `ProjectSummary.auto_rebuild_enabled?: boolean` | `packages/ui/src/types.ts` | Task 4 (indicator, `aria-label` **`Auto-build configured`**), Task 7 (read-only report), Task 12 (story fixtures) |
| `ProjectSummary.status_known?: boolean` | `packages/ui/src/types.ts` | Task 4 — the build dot renders **iff** this is true (contract §5) |
| `toProjectSummary` (now exported) | `src/prep/dashboard/src/hooks/useProjectManager.ts:33` | this task's tests only; the app still calls it from the `projectSummaries` memo |
| `src/prep/dashboard/vitest.config.ts` | new | Task 11 must **not** create it (contract §3); any later dashboard test just lands under `src/**/*.test.{ts,tsx}` |
| `npm test -w code-index-dashboard` | `package.json` script | the plan's Final-verification block, below |

**Line drift for tasks that follow.** `useProjectManager.ts` grows from **715 to
734 lines**. Post-Task-2 numbers for the anchors other tasks cite:

| Thing | Before | After |
|---|---|---|
| `toProjectSummary` declaration | `:29` | `:33` |
| `handleSaveConfig` | `:484` | `:495` |
| `handleSaveConfig` dep array | `:509` | `:527` |
| `selectedProject` memo (contract §12 hoist target) | `:660` | `:679` |
| `projectSummaries` memo | `:668` | `:687` |

Unmoved because they precede every edit: the `deriveStatus` helper `:20-27`,
`DEFAULT_CONFIG` `:45-55`, `indexAutoRebuildRef` `:100-101`,
`selectedProjectId` `:110`, `projectStatuses` `:111`, `refreshProjects` `:154`.

### Plan-level requirement (finding 3)

The plan's **Final verification** block (`D1a_PLAN_project-row-and-operations-panel.md:2093-2100`)
must run the dashboard suite too, or this mapping is executed once during Task 2
and never again — `packages/ui/vitest.config.ts:16` sets
`include: ['src/**/*.test.{ts,tsx}']` relative to `packages/ui` and cannot see
it. Append immediately after the existing `cd packages/ui && npx vitest run`
line:

```bash
npm test -w code-index-dashboard
```

Expected there: `Test Files 4 passed (4)` · `Tests 19 passed (19)`.

### Recorded, not fixed — do not let this commit close them

1. **Two auto-build switches that do not agree.** `config.auto_rebuild.enabled`
   (written by `settings/v2/pages/TraceIndexing.tsx:53-63` and
   `packages/ui/src/components/project/ProjectSettingsPanel.tsx:427-433`) starts
   nothing. The watcher is started from the global localStorage flag
   `prep_index_auto_rebuild` (`useTraceSystem.ts:136`, written at `:494` and
   `:562`) reconciled with the per-project `config.auto_config.fastSync`
   (`useTraceSystem.ts:896`). A project can therefore show "auto-build
   configured" with no watcher running, or a live watcher with the switch off.
   Contract §6 makes this a TODO row, not a fix, and forbids a second editor in
   the panel: `ProjectSettingsPanel.tsx:427` is already the editor, and the
   backend refuses the write for `pipeline_mode: 'reverse_engineer'`
   (`crud.py:377-383`, HTTP 400 `AUTO_REBUILD_NOT_ALLOWED`) — a second unguarded
   editor would produce a 400 the panel cannot explain.
2. **Nothing runs the dashboard suite in CI.** The `test` script added here makes
   it invocable; root `package.json:12-17` has no `test` script, `turbo.json:3-22`
   declares no `test` task, and no workflow under `.github/workflows/` runs vitest
   for any workspace. Wiring `"test": "turbo run test"` at the root would fan out
   to `@prep/ui`, `@prep/paperclip-plugin` and the dashboard — its own task, with
   its own green-gate verification. It would also rescue the two existing orphans
   (`routeParser.test.ts`, `devGate.test.ts`).
3. **The dashboard does not declare its test dependencies.** `vitest`,
   `happy-dom` and `@testing-library/react` resolve from the hoisted root
   `node_modules` (installed by `packages/ui` and the root package). Declaring
   them in `src/prep/dashboard/package.json` needs a lockfile update, which is
   not something to slip into a UI refactor.

---

## Task 3: Give `StatusBadge` a `dot` variant with its own measured, solid-fill tone map

> **Anchors win over line numbers.** Every edit below is anchored on **quoted source
> text**. Line numbers appear only as a parenthetical hint and will drift as Tasks 1
> and 2 land ahead of this one. If a quoted anchor is not found verbatim, stop and
> re-read the file — do **not** apply an edit by line number.

The row needs a wordless build-status indicator. `StatusBadge` already owns the
eight-state **label** vocabulary, so the label half is reused. The **tone** half is
not, and contract §2 says so in one line:

```
// variant 'dot' uses its OWN solid-fill tone map, NOT statusConfig's tinted-pill classes.
```

`statusConfig` (`StatusBadge.tsx`, the map opening
`const statusConfig: Record<StatusState, { label: string; classes: string }> = {`,
~`:20-53`) is a map for *tinted pills*: the colour lives in `text-*-300` over a
10%-alpha fill, and the comment above it says exactly that — the 300 shade exists
"so it stays legible on the faint /10 tinted backgrounds **in dark mode**". Strip
the text and `fresh`, `stale` and `error` become three pale hairlines; `stale` and
`paused` are byte-identical (`'bg-amber-500/10 text-amber-300 border-amber-500/40'`
appears twice); and `pending`, `cancelled` and `disabled` all resolve to
`bg-surface-raised … border-border` — which is the **selected row's own
background** (`ProjectList.tsx`, the line
`selected ? 'bg-surface-raised border-l-4 border-l-primary' : …`) behind a
`--border`/`--surface-raised` hairline. `line-through` and `opacity-60` do nothing
at all on a childless span.

So: a **second constant beside `statusConfig`**, with `statusConfig` left
byte-identical. That is the strongest possible reading of D-7 ("reuse that map, do
not refactor it" — it protects the pill's deliberate contrast trade-off) while
giving the dot a tone it can actually paint.

---

### What contract §5a changed, and the measurements that settle it

The composition critic proved the previous draft of this task shipped a map that
**fails WCAG 1.4.11 (3:1 non-text contrast) in the light theme**, which is the app's
default (`src/prep/dashboard/src/App.tsx`, anchor:
`(localStorage.getItem('prep_ui_mode') as 'light' | 'dark') ?? 'light'`, ~`:133`).
The founder's acceptance test is "legible and distinguishable at 8px in **both**
themes". The map below answers yes, by measurement.

**The band.** A solid fill clears 3:1 against light `--surface` (`0 0% 100%` →
`#ffffff`) *and* dark `--surface` (`217 33% 17%` → `#1d283a`) **iff its WCAG
relative luminance is in `[0.16, 0.30]`**. Note the dark ground is `#1d283a`; the
`/* #1e293b */` comment next to the token is approximate, so the script derives it
from the HSL triplet rather than trusting the comment.

**Why the semantic tokens are out.** Each one meets exactly one ground:

| token | light value | on white | dark value | on `#1d283a` |
|---|---|---|---|---|
| `--success` | `#21c45d` | **2.30 FAIL** | `#26d968` | 7.91 PASS |
| `--warning` | `#f59f0a` | **2.13 FAIL** | `#f9a91f` | 7.57 PASS |
| `--info` | `#0da2e7` | **2.86 FAIL** | `#25b2f4` | 6.18 PASS |
| `--text-subtle` | `#939eae` | **2.71 FAIL** | `#65758b` | 3.16 PASS |
| `--border` | `#dae0e7` | **1.33 FAIL** | `#384252` | **1.46 FAIL** |
| `--error` | `#ef4343` | 3.78 PASS | `#e64c4c` | 3.88 PASS |
| `--text-muted` | `#65758b` | 4.70 PASS | `#94a3b8` | 5.78 PASS |

The old map's `bg-success` / `bg-warning` / `bg-info` / `border-text-subtle` /
`border-border` tones are five of those failures. A token whose light and dark
values are *chosen to contrast with their own theme's text* cannot also sit in a
band narrow enough to work as a fill on both grounds. So the dot tones are
**palette shades picked by measurement**, not tokens picked by name. This is
allowed in both Tailwind configs: `packages/ui/tailwind.config.js` and
`src/prep/dashboard/tailwind.config.js` both use `theme: { extend: { colors: … } }`,
so the default palette survives alongside the semantic names — and the existing
pill map already ships `bg-emerald-500/10` through the dashboard config today,
which is direct evidence.

**Why there is no `animate-pulse`.** Tailwind's pulse animates `opacity` to `.5`
for half of every cycle. §5a bans alpha and `opacity-*` because they composite the
fill toward the ground; a pulse is the same defect with a timer on it. The script's
`--all` mode brute-forces the whole palette and reports:

```
animate-pulse trough (opacity .5): NO palette colour clears 3:1 on both grounds — pulse is unusable here
```

`building` therefore signals progress with **`motion-safe:animate-spin`** — a
transform, so the measured 3:1 holds through the entire cycle — on a square glyph,
where the rotation is actually visible (a spinning circle is not). Under
`prefers-reduced-motion` the class drops out and the cyan square still reads on hue
and glyph alone. **This is a deliberate divergence from the house idiom**
(`TraceCoveragePanel.tsx:155`, `GraphStructurePanel.tsx:163,173,288`, all
`w-2 h-2 rounded-full bg-primary animate-pulse`), and those house dots carry the
same defect — filed as **T3-TODO-3**, not fixed here.

**The eight tones, measured.** Every ratio below is computed output, not an
estimate; re-derive with `node packages/ui/scripts/check-dot-contrast.mjs`.

| state | fill + border | hex | glyph | on light `#ffffff` | on dark `#1d283a` | verdict |
|---|---|---|---|---|---|---|
| `fresh` | `bg-emerald-600 border-emerald-600` | `#059669` | disc | **3.77** | **3.93** | PASS both |
| `stale` | `bg-amber-600 border-amber-600` | `#d97706` | square | **3.19** | **4.65** | PASS both |
| `building` | `bg-cyan-600 border-cyan-600` | `#0891b2` | square + spin | **3.68** | **4.03** | PASS both |
| `pending` | `bg-slate-500 border-slate-500` | `#64748b` | diamond | **4.76** | **3.11** | PASS both |
| `paused` | `bg-violet-500 border-violet-500` | `#8b5cf6` | disc | **4.23** | **3.50** | PASS both |
| `cancelled` | `bg-fuchsia-600 border-fuchsia-600` | `#c026d3` | square | **4.71** | **3.15** | PASS both |
| `error` | `bg-red-600 border-red-600` | `#dc2626` | diamond | **4.83** | **3.07** | PASS both |
| `disabled` | `bg-zinc-500 border-zinc-500` | `#71717a` | disc | **4.83** | **3.07** | PASS both |

Border matches fill on every tone so the whole 10px reads as one colour — the base
keeps `border` because the *activity* dot's inactive tone is an outline and needs a
width to paint (contract §2, Task 4).

**Why all eight are now mutually distinguishable.** The critic's three complaints
are each closed:

- `pending` / `cancelled` / `disabled` no longer collapse: three different fills,
  three different hue families, **three different glyphs**.
- `cancelled` no longer collides with the activity strip's `inactive` tone — it is
  `bg-fuchsia-600`, and *no* status tone is `bg-transparent` or `*-text-subtle` any
  more, because every tone is now a solid fill.
- Nothing is told apart by fill-vs-outline of one hue. The second channel is a
  **glyph**, and the assignment is constrained, not decorative: green, amber and
  red converge under red-green colour blindness, so `fresh`/`stale`/`error` are
  forced into three *different* glyph groups; and the two greys (`pending` slate,
  `disabled` zinc) are forced apart the same way. The groups then read as a
  mnemonic — disc = settled, square = a job exists, diamond = blocked or failed —
  but the CVD constraint is what fixes the assignment, and a test pins it.

Glyphs are pure CSS on a 10×10 box: disc inherits `rounded-full` from the base,
square is `rounded-[2px]`, diamond is `rounded-[1px] rotate-45`. `cn` is
`twMerge(clsx(…))` (`src/lib/utils.ts:8`), so a tone's radius replaces the base's
`rounded-full` and everything else survives.

---

**Three further things this task settles, because they are properties of the class
strings it writes:**

1. **Geometry per §5a.** `w-2.5 h-2.5` (10px, up from 8px) with `ring-1
   ring-surface` so two adjacent marks stay separable at the row's density. The ring
   is the ground colour, so it is a separator, not a contrast contributor — the 3:1
   above is fill-against-ground and unaffected by it.
2. **No collision with the activity dot.** `ProjectRowIndicators` (Task 4) puts its
   own dot next to this one, toned `bg-primary border-primary` /
   `bg-transparent border-text-subtle` (contract §2/§7). This task exports the one
   geometry string so it is not re-typed, keeps every build-status tone off
   `primary` and off `transparent`, and locks the non-collision with a test.
3. **Contract §10 colour rule.** The only *semantic* utility in the dot map is
   `ring-surface`, and `surface.DEFAULT` is mapped in **both** configs. No
   `destructive`, `secondary`, `accent` or `input`; no
   `surface-elevated`/`-muted`/`-base`/`-sunken`. A test pins it.

**Reachability.** `deriveStatus`
(`src/prep/dashboard/src/hooks/useProjectManager.ts:20-27`) can only return
`building`, `stale`, `fresh` or `pending`. Those four get the design attention. The
`Record<StatusState, …>` is still total — `variant="dot"` is on a shared component
and any caller may pass any of the eight states (`types.ts:9-18`) — so the other
four get real, measured, distinct tones too.

**Why `pending` matters more than it looks.** Contract §5 gates the build dot on
`status_known`, **not** on `selected`. `projectStatuses` is a never-cleared
accumulator, so `pending` is a *common* on-screen state rather than a rarity — which
is why it gets a full-strength slate diamond at 4.76 / 3.11 instead of the pill
map's invisible `bg-surface-raised`.

**Files:**
- Modify: `packages/ui/src/components/status/StatusBadge.tsx`
- Create: `packages/ui/src/components/status/__tests__/StatusBadge.test.tsx`
  (the `__tests__/` directory does **not** exist under `status/` yet — `mkdir -p`
  it; `archeology/`, `llm/`, `pipeline/`, `project/`, `settings/`, `trace/` and
  `viz/` have one, `status/` does not)
- Create: `packages/ui/scripts/check-dot-contrast.mjs` (the `scripts/` directory
  does not exist under `packages/ui/` yet either). It is outside `src`, so
  `tsconfig.json`'s `"include": ["src"]` never typechecks it and
  `vitest.config.ts`'s `include: ['src/**/*.test.{ts,tsx}']` never runs it. It is
  the founder's acceptance test made re-runnable, and it is what guards the hex
  table in the test against a Tailwind upgrade reshading the palette.

**No barrel or index changes.** `packages/ui/src/index.ts` already exports
`StatusBadge` and `StatusBadgeProps` (anchor: the `// Components - Status` block,
~`:108-110`), and `variant` is an **optional** prop added to the existing interface,
so no export line moves. `packages/ui/src/index.ts:131-132` belongs to Task 4
(contract §3) and is not touched here. `STATUS_DOT_BASE` is deliberately **not**
added to `components/status/index.ts` or to `src/index.ts`: Task 4's consumer lives
inside `packages/ui` and imports it by path, exactly as five existing components
already import `StatusBadge` (`navigation/SidebarPipelineQueue.tsx`,
`trace/TraceStatusCard.tsx`, `project/FileExplorerDetail.tsx`,
`dashboard/IndexStatusCard.tsx`, `agents/AgentCard.tsx`).

**No stories.** Contract §3: Task 12 is the sole owner of every Storybook story
file, and Tasks 3 and 5 add **none**.
`packages/ui/src/stories/status/StatusBadge.stories.tsx` is left exactly as it is —
including its `argTypes` block (~`:8-22`), which gains no `variant` control here.
What Task 12 needs from this task is recorded under "Contract this task hands
forward" below.

**No call site changes, and nothing orphaned.** `variant` is optional and defaults
to `'badge'`, so all **26 non-story** `<StatusBadge …>` call sites (plus 13 more
inside `src/stories/`) compile untouched — including the eight that pass a literal
`labelOverride` (`GraphEnrichmentPipeline.tsx:2059`, `TraceStatusCard.tsx:66,69`,
`AtlasLensPanel/StatusStrip.tsx:32`, `FileExplorerDetail.tsx:65,67`,
`IndexStatusCard.tsx:198,207`) and the one that passes
`labelOverride={… : undefined}` (`SidebarPipelineQueue.tsx:395`), which still falls
through to `config.label` via `??`. `packages/ui`'s `tsconfig.json` has
`noUnusedLocals` and `noUnusedParameters` on — **`tsconfig.json:15-16`**, not
`:20-21`; `:20-21` is the `paths` block — this task adds no import to any existing
file and removes none, and every binding the new test declares is used.

---

### Findings dispositions

`findings/task-3.md` carries six findings that all name the same defect — the dot
reusing the pill tint. All six are **adopted in substance**. Where they disagree
with each other, the contract or the tree decides:

- **Finding 3's "add a third field to the existing map"** (`{ label; classes; dot }`)
  — declined in favour of a separate `statusDotConfig` const. Contract §2 says the
  dot uses its *own* map; a separate const leaves `statusConfig` literally
  byte-identical, which is the strongest reading of D-7's lock, and keeps the pill's
  eight entries readable rather than doubling their width. Every concrete tone the
  finding asked for is delivered: opaque fills, `line-through` dropped as inert on
  an empty span, and `disabled` deliberately *not* `bg-transparent
  border-text-subtle` — that is the activity dot's inactive tone. The one ask
  **reversed** is "keep the pulse on `building`": measured, it cannot stay (see
  above).
- **Finding 3's raw-palette suggestion** (`bg-emerald-500 border-emerald-600`) —
  **now adopted**, against the previous draft of this task, which declined it in
  favour of semantic tokens. §5a forced the measurement, and the measurement says
  the semantic tokens fail light by 2.1–2.9:1. The finding was right for a reason it
  did not state: the palette is the only place with enough shades to land inside the
  0.16–0.30 luminance band. (The exact shades differ from the finding's — `emerald-600`,
  not `emerald-500`, which is `#10b981` and misses the band on white.)
- **Finding 1's "leave `paused`/`cancelled`/`error`/`disabled` undesigned"** —
  declined. `Record<StatusState, …>` is total and any caller may reach
  `variant="dot"`, so all eight get a real, measured tone. What is scoped to the
  reachable four is the design attention.
- **Finding 1 item 5 and Finding 3's story asks** — declined **here**: contract §3
  gives every story file to Task 12. Handed forward below instead.
- **Finding 2 item 3 — extend the row's `aria-label` to include the status label** —
  declined here; it is not this file, and contract §9 supersedes it: **never**
  `aria-label={project.name}` on the row, because an `aria-label` overrides
  descendant content and would silence every indicator this redesign exists to add.
  With the name as text content, this dot's own `aria-label` is announced as part of
  the row automatically.
- **Finding 2 item 2 — drop `title={label}`** — adopted. The span is not focusable,
  so a `title` tooltip is mouse-only, and it would duplicate the name `aria-label`
  already supplies. A test pins its absence.
- **Finding 5's "drop Task 3 entirely, keep a local `Dot` helper in
  `ProjectRowIndicators`"** — declined. `StatusBadge` already owns the eight labels,
  and a local helper would duplicate them or hard-code four strings. Contract §2 also
  names `STATUS_DOT_BASE` as a `StatusBadge.tsx` export, which presumes this task
  exists. The *other* half of Finding 5 is adopted in full: the geometry string
  exists once and is exported, no build-status tone uses `primary`, and both a test
  and Task 12's story pin the non-collision. Folding activity tones into
  `statusConfig` (the finding's other option) is declined too: `active`/`inactive`/
  `locked` are not `StatusState` values and putting them there would make a status
  map lie.
- **Finding 6's "run `scripts/check_contrast.py`"** — the *script* is declined (no
  such file exists in this repository:
  `find . -name 'check_contrast*' -not -path './node_modules/*'` returns nothing; it
  is a convention from a different codebase) but its **substance is now adopted in
  full**: this task ships `packages/ui/scripts/check-dot-contrast.mjs`, which is that
  convention rebuilt for this repo's palette and grounds, plus an in-suite assertion
  so the gate runs on every `npx vitest run`.

`findings/task-global.md` raises nothing that touches this file: its four findings
are about the plan's D-4 z-index table and the scoped-out MCP item. Contract §11
already carries the corrected z-index scale; this task edits no plan decision
section.

---

- [ ] **Step 1: Start clean and record the inherited baselines**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output.** Tasks 1 and 2 are committed ahead of this one; anything
else listed must be stashed or committed first.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected: contract §1's `packages/ui` baseline of **23 files / 311 tests** plus Task
1's frozen **+1 file / +14 tests** (`ProjectList.tokens.test.ts`). Task 2 adds
nothing to this workspace — its two suites are dashboard-side. Write the two numbers
down; Step 7 compares against **this** reading, not against §1 directly.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1: `exit=0`, no output. **`packages/ui` is the clean workspace
and must stay clean.**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c "error TS"
```

Expected — contract §1: `6`, all `TS2322` in `src/hooks/useEnrichment.ts` at 110,
111, 285, 286, 657, 658. This task touches no dashboard file, but the dashboard
typechecks `packages/ui` **source** through its `tsconfig.json` alias
`"@prep/ui": ["../../../packages/ui/src/index.ts"]` (~`:20`), so a change to
`StatusBadgeProps` is inside its graph and the number has to be re-read in Step 7.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && \
  mkdir -p packages/ui/src/components/status/__tests__ packages/ui/scripts
```

---

- [ ] **Step 2: Write the contrast gate**

Create `packages/ui/scripts/check-dot-contrast.mjs`:

```js
/**
 * WCAG 1.4.11 (non-text contrast, 3:1) gate for StatusBadge's `dot` tone map.
 *
 *   node packages/ui/scripts/check-dot-contrast.mjs          # check the shipped tones
 *   node packages/ui/scripts/check-dot-contrast.mjs --all    # every palette entry that clears both
 *
 * Light is the app's default theme (src/prep/dashboard/src/App.tsx —
 * `(localStorage.getItem('prep_ui_mode') as 'light' | 'dark') ?? 'light'`), so a
 * dot tone has to clear 3:1 against BOTH `--surface` grounds, not just the dark
 * one. Solid fills only: an alpha fill composites toward the ground, and
 * `animate-pulse` drops opacity to .5 for half of every cycle, which is the same
 * defect with a timer on it — `--all` below proves no palette colour survives it.
 *
 * The hex values are not typed in here twice: they are read back out of the test
 * file, so a Tailwind upgrade that reshades the palette fails this script instead
 * of silently invalidating the table the test asserts against.
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const TEST_FILE = resolve(HERE, '../src/components/status/__tests__/StatusBadge.test.tsx');

const srgb = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
const lum = ([r, g, b]) => 0.2126 * srgb(r) + 0.7152 * srgb(g) + 0.0722 * srgb(b);
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const toHex = (c) => '#' + c.map((v) => v.toString(16).padStart(2, '0')).join('');
function hsl(h, s, l) {
  s /= 100; l /= 100;
  const k = (n) => (n + h / 30) % 12;
  const a = s * Math.min(l, 1 - l);
  const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
  return [f(0), f(8), f(4)].map((v) => Math.round(v * 255));
}

// packages/ui/src/tokens/index.css — `--surface: 0 0% 100%` (light) and
// `--surface: 217 33% 17%` (dark).
const LIGHT = hsl(0, 0, 100);
const DARK = hsl(217, 33, 17);
const f2 = (n) => n.toFixed(2);

console.log(`grounds: light ${toHex(LIGHT)}  dark ${toHex(DARK)}`);
console.log(
  `a solid fill clears 3:1 on both iff its relative luminance is in ` +
  `[${f2(3 * (lum(DARK) + 0.05) - 0.05)}, ${f2(1.05 / 3 - 0.05)}]`,
);

const { default: palette } = await import('tailwindcss/colors.js');
const paletteHex = (cls) => {
  const m = /^bg-([a-z]+)-(\d{2,3})$/.exec(cls);
  if (!m) return null;
  const fam = palette[m[1]];
  return typeof fam?.[m[2]] === 'string' ? fam[m[2]] : null;
};

if (process.argv.includes('--all')) {
  console.log('\nevery palette entry clearing 3:1 on BOTH grounds:');
  for (const fam of Object.keys(palette)) {
    const shades = palette[fam];
    if (!shades || typeof shades !== 'object') continue;
    for (const shade of Object.keys(shades)) {
      const h = shades[shade];
      if (typeof h !== 'string' || !/^#[0-9a-f]{6}$/i.test(h)) continue;
      const c = rgb(h);
      if (ratio(c, LIGHT) >= 3 && ratio(c, DARK) >= 3) {
        console.log(`  ${`${fam}-${shade}`.padEnd(14)} ${h}  ${f2(ratio(c, LIGHT))}  ${f2(ratio(c, DARK))}`);
      }
    }
  }
  // The pulse proof, recomputed rather than asserted.
  const over = (c, g, a) => c.map((v, i) => a * v + (1 - a) * g[i]);
  let pulseSurvivor = null;
  for (const fam of Object.keys(palette)) {
    const shades = palette[fam];
    if (!shades || typeof shades !== 'object') continue;
    for (const shade of Object.keys(shades)) {
      const h = shades[shade];
      if (typeof h !== 'string' || !/^#[0-9a-f]{6}$/i.test(h)) continue;
      const c = rgb(h);
      if (ratio(c, LIGHT) >= 3 && ratio(c, DARK) >= 3 &&
          ratio(over(c, LIGHT, 0.5), LIGHT) >= 3 && ratio(over(c, DARK, 0.5), DARK) >= 3) {
        pulseSurvivor = `${fam}-${shade}`;
      }
    }
  }
  console.log(
    `\nanimate-pulse trough (opacity .5): ` +
    (pulseSurvivor ? `survivor ${pulseSurvivor}` : 'NO palette colour clears 3:1 on both grounds — pulse is unusable here'),
  );
}

const source = readFileSync(TEST_FILE, 'utf8');
const table = [...source.matchAll(/'(bg-[a-z]+-\d{2,3})':\s*'(#[0-9a-f]{6})'/g)];
if (table.length === 0) {
  console.error(`\nno FILL_HEX table found in ${TEST_FILE}`);
  process.exit(1);
}

console.log('\nshipped dot tones:');
console.log('  class'.padEnd(20), 'hex'.padEnd(9), 'light'.padEnd(7), 'dark'.padEnd(7), 'verdict');
let failed = 0;
for (const [, cls, hexInTest] of table) {
  const fromPalette = paletteHex(cls);
  if (fromPalette && fromPalette.toLowerCase() !== hexInTest.toLowerCase()) {
    console.error(`  ${cls}: test says ${hexInTest}, tailwind says ${fromPalette} — palette drift`);
    failed++;
    continue;
  }
  const c = rgb(hexInTest);
  const rl = ratio(c, LIGHT);
  const rd = ratio(c, DARK);
  const ok = rl >= 3 && rd >= 3;
  if (!ok) failed++;
  console.log(`  ${cls.padEnd(20)}${hexInTest.padEnd(9)}${f2(rl).padEnd(7)}${f2(rd).padEnd(7)}${ok ? 'PASS both' : 'FAIL'}`);
}
console.log(failed === 0 ? `\nall ${table.length} tones clear 3:1 on both grounds` : `\n${failed} tone(s) FAILED`);
process.exit(failed === 0 ? 0 : 1);
```

Two things to know before transcribing it. `packages/ui/package.json` has
`"type": "module"`, so a `.mjs` here is plain ESM and needs no shim. And the import
is `'tailwindcss/colors.js'` **with the extension** — bare `'tailwindcss/colors'`
throws `ERR_MODULE_NOT_FOUND` under Node's ESM resolver even though the CJS resolver
accepts it.

---

- [ ] **Step 3: Write the failing test**

Create `packages/ui/src/components/status/__tests__/StatusBadge.test.tsx`:

```tsx
/**
 * Task 3 guard — the `dot` variant's tone map.
 *
 * vitest.config.ts sets `globals: false`, so describe/it/expect/afterEach are
 * imported explicitly. vitest.setup.ts pulls in
 * `@testing-library/jest-dom/vitest`, so `toBeInTheDocument` and
 * `toHaveAttribute` are available. The include glob matches a `__tests__/`
 * sibling under src, so no config change is needed.
 *
 * `STATUS_DOT_BASE` is read through a namespace import on purpose: a static
 * named import of an export that does not exist yet can fail the whole module at
 * link time, which would turn the red step's granular failures into a single
 * collection error. Through the namespace it is simply `undefined` until the
 * implementation lands.
 */
import type { ReactElement } from 'react';
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { StatusBadge } from '../StatusBadge';
import * as statusBadgeModule from '../StatusBadge';
import type { StatusState } from '../../../types';

afterEach(cleanup);

const ALL_STATES: StatusState[] = [
  'fresh',
  'stale',
  'building',
  'pending',
  'paused',
  'cancelled',
  'error',
  'disabled',
];

/**
 * The two tone strings ProjectRowIndicators paints on its activity dot. The
 * build-status dot sits immediately beside it, so no status tone may resolve to
 * either — two adjacent marks carrying the same classes read as a rendering bug,
 * not as two indicators.
 */
const ACTIVITY_TONES = ['bg-primary border-primary', 'bg-transparent border-text-subtle'];

/**
 * Geometry every dot keeps whatever its glyph. `rounded-full` is NOT in here:
 * the square and diamond glyphs legitimately override it, and `cn` is
 * twMerge(clsx(…)), so the later radius wins.
 */
const INVARIANT_GEOMETRY = [
  'inline-block',
  'w-2.5',
  'h-2.5',
  'border',
  'ring-1',
  'ring-surface',
  'shrink-0',
];

/**
 * WCAG 2.1 relative luminance, used to gate 1.4.11 (non-text contrast, 3:1).
 * Light is the app's default theme, so every tone is measured against BOTH
 * `--surface` grounds.
 */
const GROUNDS = {
  // tokens/index.css — light `--surface: 0 0% 100%`
  light: [255, 255, 255] as const,
  // tokens/index.css — dark `--surface: 217 33% 17%`
  dark: [29, 40, 58] as const,
};

/**
 * Tailwind 3.4.19 palette values for the eight shipped fills. Kept here rather
 * than imported so the test needs no build-tool resolution at runtime;
 * `packages/ui/scripts/check-dot-contrast.mjs` reads this table back and fails
 * if a Tailwind upgrade reshades any of them.
 */
const FILL_HEX: Record<string, string> = {
  'bg-emerald-600': '#059669',
  'bg-amber-600': '#d97706',
  'bg-cyan-600': '#0891b2',
  'bg-slate-500': '#64748b',
  'bg-violet-500': '#8b5cf6',
  'bg-fuchsia-600': '#c026d3',
  'bg-red-600': '#dc2626',
  'bg-zinc-500': '#71717a',
};

function channel(c: number): number {
  const s = c / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}
function luminance([r, g, b]: readonly number[]): number {
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}
function contrast(a: readonly number[], b: readonly number[]): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}
const toRgb = (hex: string): number[] => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

function classesOf(ui: ReactElement): string {
  const { container, unmount } = render(ui);
  const cls = (container.firstElementChild as HTMLElement).className;
  unmount();
  return cls;
}

const dotClasses = (status: StatusState) =>
  classesOf(<StatusBadge status={status} variant="dot" />);

const tokensOf = (status: StatusState) => dotClasses(status).split(/\s+/);
const fillOf = (status: StatusState) => tokensOf(status).find((t) => t.startsWith('bg-'));

/** The glyph axis: which radius/rotation classes a state resolves to. */
const glyphOf = (status: StatusState) =>
  tokensOf(status)
    .filter((t) => t.startsWith('rounded') || t.startsWith('rotate'))
    .sort()
    .join(' ');

describe('StatusBadge dot variant', () => {
  it('renders no visible text', () => {
    render(<StatusBadge status="fresh" variant="dot" />);
    expect(screen.getByRole('img').textContent).toBe('');
  });

  it('names the state for assistive tech', () => {
    render(<StatusBadge status="stale" variant="dot" />);
    expect(screen.getByRole('img', { name: 'Stale' })).toBeInTheDocument();
  });

  it('lets labelOverride drive the accessible name', () => {
    render(<StatusBadge status="building" variant="dot" labelOverride="Swarming" />);
    expect(screen.getByRole('img', { name: 'Swarming' })).toBeInTheDocument();
  });

  it('sets no title attribute', () => {
    // A `title` on a non-focusable span is mouse-only, and duplicates the
    // accessible name aria-label already supplies.
    render(<StatusBadge status="fresh" variant="dot" />);
    expect(screen.getByRole('img')).not.toHaveAttribute('title');
  });

  it('exports the geometry the activity dot reuses', () => {
    // ProjectRowIndicators imports this instead of re-typing it. 10px with a
    // surface-coloured ring so two adjacent marks stay separable.
    expect(statusBadgeModule.STATUS_DOT_BASE).toBe(
      'inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0',
    );
  });

  it('applies the invariant geometry and still merges a caller className', () => {
    const cls = classesOf(<StatusBadge status="fresh" variant="dot" className="ml-1" />);
    for (const token of INVARIANT_GEOMETRY) {
      expect(cls.split(/\s+/)).toContain(token);
    }
    expect(cls.split(/\s+/)).toContain('ml-1');
  });

  it('gives every state a distinct class list', () => {
    const seen = new Map<string, StatusState>();
    for (const status of ALL_STATES) {
      const cls = dotClasses(status);
      const clash = seen.get(cls);
      expect(clash, `${status} renders the same dot as ${clash}`).toBeUndefined();
      seen.set(cls, status);
    }
    expect(seen.size).toBe(ALL_STATES.length);
  });

  it('gives every state a distinct fill class', () => {
    // pending/cancelled/disabled used to collapse onto one treatment. No two
    // tones may share a fill, so eight states means eight fills.
    const seen = new Map<string, StatusState>();
    for (const status of ALL_STATES) {
      const fill = fillOf(status);
      expect(fill, `${status} has no bg-* fill`).toBeTruthy();
      const clash = seen.get(fill as string);
      expect(clash, `${status} shares fill ${fill} with ${clash}`).toBeUndefined();
      seen.set(fill as string, status);
    }
    expect(seen.size).toBe(ALL_STATES.length);
  });

  it("never paints a dot in the selected row's own background", () => {
    // The selected row is `bg-surface-raised`. The pill map gives
    // pending/cancelled/disabled exactly that fill, which would make the most
    // common state invisible on the row it matters most on.
    for (const status of ALL_STATES) {
      expect(dotClasses(status)).not.toContain('bg-surface-raised');
    }
  });

  it('uses solid fills: no alpha, no opacity modifier, no pulse', () => {
    for (const status of ALL_STATES) {
      const cls = dotClasses(status);
      expect(cls, `${status} carries an alpha fill`).not.toMatch(/-\d{2,3}\/\d+\b/);
      expect(cls, `${status} carries an opacity modifier`).not.toMatch(/(?:^|\s|:)opacity-/);
      // animate-pulse drives opacity to .5 for half of every cycle, which
      // composites the fill toward the ground exactly like an alpha fill does.
      expect(cls, `${status} pulses`).not.toContain('animate-pulse');
    }
  });

  it('clears WCAG 1.4.11 (3:1 non-text) on both --surface grounds', () => {
    for (const status of ALL_STATES) {
      const fill = fillOf(status) as string;
      const hex = FILL_HEX[fill];
      expect(hex, `no verified hex recorded for ${fill} (${status})`).toBeTruthy();
      const rgb = toRgb(hex);
      expect(
        contrast(rgb, GROUNDS.light),
        `${status} (${fill}) on the light ground`,
      ).toBeGreaterThanOrEqual(3);
      expect(
        contrast(rgb, GROUNDS.dark),
        `${status} (${fill}) on the dark ground`,
      ).toBeGreaterThanOrEqual(3);
    }
  });

  it('never lets two of fresh/stale/error share a glyph', () => {
    // Green, amber and red converge under red-green colour blindness, so the
    // three health states are the pairs that most need a non-colour axis.
    const glyphs = (['fresh', 'stale', 'error'] as StatusState[]).map(glyphOf);
    expect(new Set(glyphs).size, `glyphs were ${JSON.stringify(glyphs)}`).toBe(3);
  });

  it('marks building with motion rather than with a tone change', () => {
    const cls = dotClasses('building');
    // A spin is a transform: unlike a pulse it never changes opacity, so the
    // measured 3:1 holds through the whole cycle. motion-safe: honours
    // prefers-reduced-motion, where the cyan square still reads on hue alone.
    expect(cls).toContain('motion-safe:animate-spin');
    expect(glyphOf('building')).not.toBe('rounded-full');
  });

  it('never collides with the activity dot beside it', () => {
    for (const status of ALL_STATES) {
      const tokens = new Set(tokensOf(status));
      for (const tone of ACTIVITY_TONES) {
        const wholeTone = tone.split(' ').every((t) => tokens.has(t));
        expect(wholeTone, `${status} collides with the activity dot`).toBe(false);
      }
    }
  });

  it('uses only colour utilities both tailwind configs resolve', () => {
    // The dashboard tailwind config maps no destructive/secondary/accent/input
    // colour, and surface-elevated/-muted/-base/-sunken exist in neither config.
    // A class naming one compiles to nothing in the shipped app while rendering
    // fine in Storybook. The default palette (emerald/amber/cyan/slate/violet/
    // fuchsia/red/zinc) survives in both, because both extend `theme.colors`
    // rather than replacing it.
    const UNMAPPED =
      /\b(?:bg|text|border|ring)-(?:destructive|secondary|accent|input|surface-elevated|surface-muted|surface-base|surface-sunken)\b/;
    for (const status of ALL_STATES) {
      expect(dotClasses(status)).not.toMatch(UNMAPPED);
    }
  });
});

describe('StatusBadge badge variant is unchanged', () => {
  it('still renders a labelled pill by default', () => {
    render(<StatusBadge status="fresh" />);
    expect(screen.getByText('Fresh')).toBeInTheDocument();
  });

  it('still honours labelOverride', () => {
    render(<StatusBadge status="building" labelOverride="Swarming" />);
    expect(screen.getByText('Swarming')).toBeInTheDocument();
  });

  it('still renders an empty pill when showLabel is false', () => {
    const { container } = render(<StatusBadge status="fresh" showLabel={false} />);
    expect((container.firstElementChild as HTMLElement).textContent).toBe('');
  });

  it('still carries the original pill tones', () => {
    // statusConfig stays byte-identical: the /10-tint-plus-300-text pairing is a
    // deliberate contrast decision recorded in the comment above it.
    expect(classesOf(<StatusBadge status="fresh" />)).toContain(
      'bg-emerald-500/10 text-emerald-300 border-emerald-500/40',
    );
  });
});
```

Transcribe the file exactly as written. In particular do **not** "helpfully" spell
the include glob out inside that opening block comment: a literal
`src/**/*.test.{ts,tsx}` contains `*/`, which would close the comment early and
leave the rest of it as broken syntax.

The `FILL_HEX` table and the two `GROUNDS` entries are the only hard-coded colour
data in the task. Both are guarded: the script cross-checks `FILL_HEX` against the
installed Tailwind palette and derives the grounds from the HSL triplets in
`tokens/index.css`, so nothing here can drift silently.

---

- [ ] **Step 4: Run the test to verify it fails**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/status/__tests__/StatusBadge.test.tsx 2>&1 | tail -4
```

Expected — **19 tests in this file, 13 of them red** (this is measured output, not a
prediction):

```
 Test Files  1 failed (1)
      Tests  13 failed | 6 passed (19)
```

Exactly these thirteen, and exactly for these reasons:

| Test | Failure today |
|---|---|
| `renders no visible text` | `Unable to find an accessible element with the role "img"` — `variant` is ignored, a pill renders |
| `names the state for assistive tech` | same, with name `"Stale"` |
| `lets labelOverride drive the accessible name` | same, with name `"Swarming"` |
| `sets no title attribute` | same |
| `exports the geometry the activity dot reuses` | `expected undefined to be 'inline-block w-2.5 h-2.5 rounded-fu…'` |
| `applies the invariant geometry and still merges a caller className` | `expected [ Array(13) ] to include 'inline-block'` — the pill's 13 classes |
| `gives every state a distinct class list` | `paused renders the same dot as stale` |
| `gives every state a distinct fill class` | `cancelled shares fill bg-surface-raised with pending` |
| `never paints a dot in the selected row's own background` | pill `pending` is `bg-surface-raised` |
| `uses solid fills: no alpha, no opacity modifier, no pulse` | pill `fresh` is `bg-emerald-500/10` |
| `clears WCAG 1.4.11 … on both --surface grounds` | `no verified hex recorded for bg-emerald-500/10 (fresh)` |
| `never lets two of fresh/stale/error share a glyph` | `glyphs were ["rounded-full","rounded-full","rounded-full"]: expected 1 to be 3` |
| `marks building with motion rather than with a tone change` | pill `building` carries `animate-pulse`, not `motion-safe:animate-spin` |

The six that already pass and must keep passing: `never collides with the activity
dot beside it`, `uses only colour utilities both tailwind configs resolve`, and all
four `badge variant is unchanged` tests — that last group is the point: it is the
regression net around `statusConfig`, and it is green before **and** after.

Note that the test passes `variant="dot"`, a prop that does not exist yet, so
`npx tsc` would fail at this point. That is expected and is why the type gate runs
in Step 7, after the implementation, not here. Vitest does not typecheck.

---

- [ ] **Step 5: Implement the variant — three anchored edits**

All three are in `packages/ui/src/components/status/StatusBadge.tsx`. `statusConfig`
is not touched: after this step `git diff` on the file must show **84 insertions, 2
deletions**, and no `+`/`-` line inside the `statusConfig` literal.

**Edit 5a — add the optional prop.** Anchor (the last member plus the closing brace
of `StatusBadgeProps`):

```tsx
  labelOverride?: string;
}
```

Replace with:

```tsx
  labelOverride?: string;
  /**
   * 'badge' (default) is the labelled pill. 'dot' is the dense-row form: a
   * wordless 10px indicator whose label moves to `aria-label`, so the state is
   * still announced even though no text is painted.
   */
  variant?: 'badge' | 'dot';
}
```

**Edit 5b — add the two new constants after `statusConfig`.** Anchor (the last
entry of `statusConfig` plus its closing brace — this exact three-line run occurs
once):

```tsx
    classes: 'bg-surface-raised text-text-subtle border-border opacity-60'
  },
};
```

Replace with that same run followed by:

```tsx
    classes: 'bg-surface-raised text-text-subtle border-border opacity-60'
  },
};

/**
 * Geometry for the `dot` variant, exported so the project row's activity
 * indicator imports this one string instead of re-typing it. The two dots sit
 * side by side and must stay the same size and shape while never sharing a
 * tone, so tone is deliberately NOT part of this constant.
 *
 * 10px rather than 8px, and `ring-1 ring-surface` rather than nothing, so two
 * adjacent marks stay separable at the row's density. `border` stays in the
 * base because the activity dot's inactive tone is an outline
 * (`bg-transparent border-text-subtle`) and needs a width to paint.
 */
export const STATUS_DOT_BASE =
  'inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0';

// A dot has no text, so it cannot reuse `statusConfig.classes`: those tones put
// the colour in `text-*-300` over a 10% fill (see the comment above), which on a
// childless span leaves a near-invisible wash — and pending/cancelled/disabled
// all collapse onto `bg-surface-raised`, which is the selected row's own
// background. Hence a second map rather than a refactor of the first: every
// string above stays byte-identical.
//
// CONTRAST. Light is the app's default theme, so each fill must clear WCAG
// 1.4.11 (3:1 non-text) against BOTH `--surface` grounds — white and
// `217 33% 17%`. That band is narrow (relative luminance 0.16–0.30) and the
// semantic tokens miss it: `--success` is 2.30:1 on white, `--warning` 2.13:1,
// `--info` 2.86:1, `--text-subtle` 2.71:1, `--border` 1.33:1. These tones are
// therefore palette shades picked by measurement, not tokens picked by name.
// Re-derive the numbers with `node packages/ui/scripts/check-dot-contrast.mjs`;
// the test asserts them on every run.
//
// SOLID FILLS ONLY. No `/alpha`, no `opacity-*`, and no `animate-pulse`: pulse
// drives opacity to .5 for half of every cycle, and no palette colour clears 3:1
// on both grounds once composited at .5 (the script's `--all` mode proves it).
// `building` therefore signals progress with `motion-safe:animate-spin`, a
// transform that never touches opacity.
//
// GLYPH AXIS. Colour alone would be WCAG 1.4.1. Three glyphs carry a second
// channel — disc (`rounded-full`, inherited from the base), square
// (`rounded-[2px]`), diamond (`rounded-[1px] rotate-45`) — assigned so that no
// two states a colour-blind reader could confuse share one: fresh/stale/error
// (green/amber/red, the classic red-green collapse) get three different glyphs,
// and the two greys (pending slate, disabled zinc) sit in different groups.
//
// No tone here uses `primary`, and none is `bg-transparent`: those are the
// activity dot's two tones and it sits immediately beside this one.
const statusDotConfig: Record<StatusState, string> = {
  // disc — settled
  fresh: 'bg-emerald-600 border-emerald-600',
  paused: 'bg-violet-500 border-violet-500',
  disabled: 'bg-zinc-500 border-zinc-500',
  // square — a job exists
  stale: 'bg-amber-600 border-amber-600 rounded-[2px]',
  building: 'bg-cyan-600 border-cyan-600 rounded-[2px] motion-safe:animate-spin',
  cancelled: 'bg-fuchsia-600 border-fuchsia-600 rounded-[2px]',
  // diamond — blocked or failed
  pending: 'bg-slate-500 border-slate-500 rounded-[1px] rotate-45',
  error: 'bg-red-600 border-red-600 rounded-[1px] rotate-45',
};
```

The map is written in glyph order, not `StatusState` order, so the three groups are
visible at a glance. TypeScript's `Record<StatusState, string>` still checks
totality regardless of key order.

**Edit 5c — branch the component.** Anchor (the whole signature line plus the two
lines after it):

```tsx
export function StatusBadge({ status, className, showLabel = true, labelOverride }: StatusBadgeProps) {
  const config = statusConfig[status];

  return (
```

Replace with:

```tsx
export function StatusBadge({
  status,
  className,
  showLabel = true,
  labelOverride,
  variant = 'badge',
}: StatusBadgeProps) {
  const config = statusConfig[status];
  const label = labelOverride ?? config.label;

  if (variant === 'dot') {
    return (
      <span
        role="img"
        aria-label={label}
        className={cn(STATUS_DOT_BASE, statusDotConfig[status], className)}
      />
    );
  }

  return (
```

and then, in the pill body below it, anchor:

```tsx
      {showLabel && (labelOverride ?? config.label)}
```

Replace with:

```tsx
      {showLabel && label}
```

Three notes on what this does and does not change:

- **No `title`.** Finding 2 is fixed rather than papered over: the span is not
  focusable, so a `title` tooltip is mouse-only, and it would duplicate the name
  `aria-label` already gives. Some screen readers announce the pair twice.
- **`label` is hoisted above the branch.** In the `badge` path `{showLabel && label}`
  renders exactly what `{showLabel && (labelOverride ?? config.label)}` rendered
  before — including `SidebarPipelineQueue.tsx:395`'s
  `labelOverride={… : undefined}`, where `??` still falls through to `config.label`.
  The fourth `badge variant is unchanged` test is what proves the pill did not move.
- **`cn` is `twMerge(clsx(…))`** (`src/lib/utils.ts:8`), so on the square and diamond
  glyphs the base's `rounded-full` is dropped in favour of the tone's radius while
  every other geometry class survives. Verified against `tailwind-merge` as
  installed — this is the exact output the distinctness, fill-uniqueness, glyph and
  collision tests read:

  ```
  fresh     "inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0 bg-emerald-600 border-emerald-600"
  stale     "inline-block w-2.5 h-2.5 border ring-1 ring-surface shrink-0 bg-amber-600 border-amber-600 rounded-[2px]"
  building  "inline-block w-2.5 h-2.5 border ring-1 ring-surface shrink-0 bg-cyan-600 border-cyan-600 rounded-[2px] motion-safe:animate-spin"
  pending   "inline-block w-2.5 h-2.5 border ring-1 ring-surface shrink-0 bg-slate-500 border-slate-500 rounded-[1px] rotate-45"
  paused    "inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0 bg-violet-500 border-violet-500"
  cancelled "inline-block w-2.5 h-2.5 border ring-1 ring-surface shrink-0 bg-fuchsia-600 border-fuchsia-600 rounded-[2px]"
  error     "inline-block w-2.5 h-2.5 border ring-1 ring-surface shrink-0 bg-red-600 border-red-600 rounded-[1px] rotate-45"
  disabled  "inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0 bg-zinc-500 border-zinc-500"
  ```

  Eight distinct strings, eight distinct fills, no alpha and no `opacity-*` anywhere,
  and none a superset of either activity tone. Both activity tones keep **every**
  token of `STATUS_DOT_BASE` when merged, which is what Task 4's own geometry test
  iterates over:

  ```
  activity  "inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0 bg-primary border-primary"
  activity  "inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0 bg-transparent border-text-subtle"
  ```

---

- [ ] **Step 6: Run the test and the contrast gate**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/status/__tests__/StatusBadge.test.tsx 2>&1 | tail -3
```

Expected — **+19 tests in this file**, all green:

```
 Test Files  1 passed (1)
      Tests  19 passed (19)
```

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && node packages/ui/scripts/check-dot-contrast.mjs; echo "exit=$?"
```

Expected, verbatim (`exit=0`):

```
grounds: light #ffffff  dark #1d283a
a solid fill clears 3:1 on both iff its relative luminance is in [0.16, 0.30]

shipped dot tones:
  class              hex       light   dark    verdict
  bg-emerald-600      #059669  3.77   3.93   PASS both
  bg-amber-600        #d97706  3.19   4.65   PASS both
  bg-cyan-600         #0891b2  3.68   4.03   PASS both
  bg-slate-500        #64748b  4.76   3.11   PASS both
  bg-violet-500       #8b5cf6  4.23   3.50   PASS both
  bg-fuchsia-600      #c026d3  4.71   3.15   PASS both
  bg-red-600          #dc2626  4.83   3.07   PASS both
  bg-zinc-500         #71717a  4.83   3.07   PASS both

all 8 tones clear 3:1 on both grounds
```

A `palette drift` line instead means Tailwind was upgraded and a shade moved — re-run
with `--all`, pick replacements from the 31 entries it lists, and update both the map
and `FILL_HEX`. Do **not** silence it by editing only the test table.

---

- [ ] **Step 7: Verify nothing else moved**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected: **+1 test file and +19 tests** over the reading you wrote down in Step 1.
Measured on the merge-base (Tasks 1 and 2 not yet applied) this task alone takes
contract §1's 23 files / 311 tests to **24 files / 330 tests**; with Task 1's frozen
+1/+14 in front of it the reading is 25 files / 344 tests. Any other delta means this
task moved something it should not have — `statusConfig` is byte-identical and
`variant` is optional, so no pre-existing suite may change by a single test.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected: `exit=0` with no output — unchanged from contract §1. This is the gate that
catches a `noUnusedLocals` / `noUnusedParameters` orphan (`tsconfig.json:15-16`) and,
because `include: ["src"]` covers `__tests__/`, it typechecks the new test file too —
which is where `statusBadgeModule.STATUS_DOT_BASE` is proved to be a real export and
not a stray property access. It does **not** cover
`packages/ui/scripts/check-dot-contrast.mjs`, which is outside `src` by design.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep "error TS" | sort
```

Expected — contract §1's baseline, **exactly six lines, unchanged**:

```
src/hooks/useEnrichment.ts(110,5): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(111,5): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(285,9): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(286,9): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(657,7): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(658,7): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
```

A seventh line, or any error outside `useEnrichment.ts`, means the optional `variant`
prop broke a dashboard call site — it cannot, since none of them passes it, but the
`@prep/ui` alias puts `packages/ui/src` inside this program, so the number is worth
re-reading rather than assuming.

---

- [ ] **Step 8: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/components/status/StatusBadge.tsx \
        packages/ui/src/components/status/__tests__/StatusBadge.test.tsx \
        packages/ui/scripts/check-dot-contrast.mjs
git commit -m "feat(ui): StatusBadge dot variant with a measured solid-fill tone map

The pill tones carry their colour in text-*-300 over a 10% fill — the comment above
statusConfig says so, and says it about dark mode — so reusing them for a childless
span paints a near-invisible wash. Worse, it collapses states: stale and paused are
byte-identical, and pending, cancelled and disabled all resolve to bg-surface-raised,
which is the selected row's own background; line-through and opacity-60 are inert on
an empty span.

The dot gets a second map instead of a refactor: statusConfig stays byte-identical.

Light is the app's default theme, so every dot fill is measured against BOTH
--surface grounds (#ffffff and #1d283a) and clears WCAG 1.4.11's 3:1. That rules out
the semantic tokens, which each meet only one ground: --success is 2.30:1 on white,
--warning 2.13, --info 2.86, --text-subtle 2.71, --border 1.33. The tones are
therefore palette shades chosen inside the 0.16-0.30 luminance band that satisfies
both: emerald-600 3.77/3.93, amber-600 3.19/4.65, cyan-600 3.68/4.03, slate-500
4.76/3.11, violet-500 4.23/3.50, fuchsia-600 4.71/3.15, red-600 4.83/3.07, zinc-500
4.83/3.07.

No alpha, no opacity-*, and no animate-pulse: pulse drops opacity to .5 for half of
every cycle, and no palette colour clears 3:1 on both grounds once composited at .5.
building signals progress with motion-safe:animate-spin instead — a transform, so the
ratio holds through the whole cycle.

Eight distinct fills and a glyph axis so the mark is not colour alone: disc, square
(rounded-[2px]) and diamond (rounded-[1px] rotate-45), assigned so no two states that
converge under red-green colour blindness share a glyph. pending, cancelled and
disabled no longer collapse onto one treatment, and no tone uses primary or
bg-transparent, which are the activity dot's two tones beside it.

STATUS_DOT_BASE moves to 10px with ring-1 ring-surface so two adjacent marks stay
separable, and is exported so that neighbouring dot shares the geometry rather than
re-typing it.

Drops the title tooltip the draft carried: the span is not focusable, so it was
mouse-only, and it duplicated the accessible name aria-label already supplies.

+19 tests in packages/ui/src/components/status/__tests__/StatusBadge.test.tsx,
including the 3:1 gate on both grounds, per-state fill uniqueness and the glyph
rule. packages/ui/scripts/check-dot-contrast.mjs re-derives the ratios from the
installed Tailwind palette and fails on palette drift."
```

---

### Contract this task hands forward

1. **`STATUS_DOT_BASE` changed shape under contract §5a.** It is now
   `'inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0'` —
   10px with a ring, not the 8px string quoted in contract §2 and echoed in Task 4's
   prose. §5a is the corrected authority and §2's literal is superseded for geometry
   only; the export name, its module, and the "tone is not part of it" rule are
   unchanged. **Task 4 needs no edit**: it imports the constant
   (`import { STATUS_DOT_BASE } from '../../status/StatusBadge';`), composes
   `cn(STATUS_DOT_BASE, ACTIVITY_TONE[activity])`, and its geometry assertion
   iterates `STATUS_DOT_BASE.split(' ')` rather than hard-coding tokens — verified
   green against the new string, with both activity tones keeping every base token
   through `twMerge`. Only Task 4's *narration* ("the same 8px circle") is now
   stale prose.
2. The activity tones stay exactly `bg-primary border-primary` and
   `bg-transparent border-text-subtle` (contract §2/§7). If either ever changes,
   `ACTIVITY_TONES` in this task's test changes with it — that test is the guard
   against the two dots converging. Note that §5a's own rule ("two marks that differ
   only by fill-vs-outline in the same hue are not distinguishable") is satisfied
   there by hue, not by fill-vs-outline: `primary` blue against `text-subtle` grey.
3. Per contract §5, Task 4 gates the build dot on `project.status_known`, never on
   `selected`. This map is designed for that: `pending` gets a full-strength slate
   diamond (4.76 / 3.11) because it is a common state, not a rarity.
4. Per contract §9, the row must not carry `aria-label={project.name}`; the name
   stays as text content so this dot's `aria-label` reaches the accessible name for
   free.
5. **Task 12**, which owns every story file, should replace the single
   `SelectedWithBuildStatus` story idea with: (a) a `Dot` story
   (`args: { status: 'fresh', variant: 'dot' }`), (b) a story rendering all eight
   states **twice — once on `bg-surface` and once on `bg-surface-raised`** — with the
   four `deriveStatus` can produce (`fresh`/`stale`/`building`/`pending`) grouped
   first; `bg-surface-raised` is the selected row's background and the ground this
   task's invisibility failure mode lived on, and both Storybook themes must be
   flipped to review the light default rather than only dark, and (c) a story placing
   the activity dot beside the status dot in both `active` and `inactive` tones, so
   the non-collision is reviewable and not only asserted. Task 12 should also add
   `variant: { control: 'inline-radio', options: ['badge', 'dot'] }` to the `argTypes`
   block in `StatusBadge.stories.tsx` (~`:8-22`), which this task leaves untouched.

### TODO rows this task files rather than fixes

| id | row |
|---|---|
| **T3-TODO-1** | The **pill** tones are near-illegible in the app's default theme. `src/prep/dashboard/src/App.tsx` defaults `prep_ui_mode` to `'light'`, and `text-emerald-300` / `text-amber-300` / `text-sky-300` / `text-red-300` over a 10% tint sit on `--surface-raised: 210 15% 96%` (`#f1f5f9`) in light mode. The reasoning recorded above `statusConfig` is explicitly *"in dark mode"*. D-7 locks the map; not touched here. The dot no longer shares this defect. |
| **T3-TODO-2** | `stale` and `paused` carry byte-identical **pill** classes (`'bg-amber-500/10 text-amber-300 border-amber-500/40'` appears twice in `statusConfig`), so the pill cannot distinguish them either — only its text label does. The dot map fixes this for the dot (`stale` is an amber square, `paused` a violet disc); the pill is untouched. |
| **T3-TODO-3** | **Every existing house dot fails the same two gates this task just closed.** `TraceCoveragePanel.tsx:155` and `GraphStructurePanel.tsx:163,173,288` all render `w-2 h-2 rounded-full bg-primary animate-pulse`: 8px, colour-only, and pulsing — and `animate-pulse` drops opacity to .5 for half of every cycle, which no palette colour survives at 3:1 on both grounds (`node packages/ui/scripts/check-dot-contrast.mjs --all` proves it). `bg-primary` itself is fine (5.17 light / 4.07 dark); the pulse and the missing non-colour axis are not. This is a design-system sweep across the trace/viz panels, not a Task 3 row — the script is checked in so whoever takes it has the gate already. |
| **T3-TODO-4** | Contract §10 already files `ConfirmDialog`'s `variant="destructive"` confirm button as a TODO — it compiles to nothing in the shipped dashboard, whose tailwind config maps no `destructive` colour. Noted here only because this task's §10 audit of the tone map re-surfaced it; the fix belongs with whichever task adopts `ConfirmDialog` under contract §8. |
| **T3-TODO-5** | `ProjectList.tsx` carries `isLocked && 'bg-surface-base'`, and `surface-base` is mapped in neither tailwind config (contract §10 lists it as invalid) — so the locked row's "Mute background" compiles to nothing today. Task 1 owns that line (contract §3/§4) and replaces it with `bg-background hover:bg-background border-l-border`; recorded here only because this task read the row to establish the selected-row ground. |

---

## Task 4: `ProjectRowIndicators`, and the one replacement of the navigation barrel

> **Anchors win over line numbers.** Every edit below is anchored on **quoted source
> text**. Line numbers appear only as a parenthetical hint and drift as Tasks 1, 2
> and 3 land ahead of this one. If a quoted anchor is not found verbatim, stop and
> re-read the file — do **not** apply an edit by line number. This is not a
> formality: the plan already contained one edit cited at a merge-base line for
> `selectedProjectId` that, applied by number, would have reintroduced the contract
> §12 TDZ crash.
>
> Every hint in this task was re-read off the merge-base tree at
> `/Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel` while this
> file was last repaired, and the six that were wrong were corrected
> (`internalStoryFilter` `:26`→`:22`, `lucide-react.d.ts` `:4-8`→`:6-9`,
> `lucide-react.js` `:27-45`→`:25-45` / `:39-42`→`:41-42`, `archeologyStatus`
> `:418`→`:420`, the dashboard tailwind colour block `:79-119`→`:47-120`,
> `isPro={isPro}` `:267`→`:266`). They are still hints. The anchor is the text.

Read-only. No callbacks, no click handlers, no focusable element — that is the
point of the inversion. The row reports; the operations panel changes.

This task also performs the **single** replacement of the two
`from './components/navigation';` lines in `packages/ui/src/index.ts`
(hint: `:131-132`). Contract §3 gives both of those lines to Task 4 and forbids
every other task from re-editing them, and names the four values that must appear
there at once: `ProjectOperationsPanel`, `PROJECT_OPERATIONS_PANEL_ID`,
`ProjectOperationsSections`, `ProjectRowIndicators`, plus their `*Props` types. A
re-export of a name that does not exist is `TS2305`, so obeying that line means the
two operations-panel modules must exist by the end of this task. They are created
here as **interface pins** — the contract §2 type surface, the exported id, and a
component body of `return null` — and Tasks 6 and 7 implement behaviour into them
test-first. That keeps their TDD honest (their first test fails against a component
that renders nothing) and keeps this task's commit green.

**What this task consumes from the three frozen tasks before it:**

- **Task 2** put `auto_rebuild_enabled?: boolean` and `status_known?: boolean` on
  `ProjectSummary` (`packages/ui/src/types.ts`, appended after the
  `priority_level?: PriorityLevel;` member, hint `:74`) and mapped them in
  `toProjectSummary`. Contract §2 fixes both names; this task reads both.
- **Task 3** gave `StatusBadge` `variant?: 'badge' | 'dot'` and exported
  `STATUS_DOT_BASE` from `packages/ui/src/components/status/StatusBadge.tsx`.
  **Its value changed under contract §5a** and is now
  `'inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0'` —
  10px with a surface-coloured ring, not the 8px string contract §2 quotes. §5a is
  the corrected authority and §2's literal is superseded **for geometry only**.
  Task 3's hand-off #1 is a standing instruction to this task: **import that
  constant, never re-type the geometry** (contract §2), and keep the activity dot's
  active tone at exactly `bg-primary border-primary`. This task therefore never
  writes `w-2.5`, `h-2.5`, `rounded-full`, `ring-1` or `ring-surface` in its own
  source; it writes `cn(STATUS_DOT_BASE, ACTIVITY_TONE[activity])`, and its geometry
  test iterates `STATUS_DOT_BASE.split(' ')` rather than hard-coding tokens, so the
  next change to that string propagates instead of diverging.
- **Task 1** renumbered `ProjectList.tsx` (303 → 314 lines). Every hint below that
  names a line in that file uses Task 1's post-edit ledger, and every one of them is
  additionally anchored on quoted text.

**Files:**
- Create: `packages/ui/src/components/navigation/ProjectRowIndicators.tsx`
- Create: `packages/ui/src/components/navigation/__tests__/ProjectRowIndicators.test.tsx`
- Create: `packages/ui/src/components/navigation/ProjectOperationsPanel.tsx` (interface pin; Task 6 implements)
- Create: `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx` (interface pin; Task 7 implements)
- Create: `packages/ui/src/components/navigation/__tests__/navigationExports.test.ts`
- Create: `packages/ui/scripts/check-indicator-contrast.mjs` (the §5a gate for this
  strip's semantic-token marks; companion to Task 3's `check-dot-contrast.mjs`,
  which gates the palette shades of the build dot)
- Modify: `packages/ui/src/components/navigation/index.ts` (6 lines today; three appended)
- Modify: `packages/ui/src/index.ts` — the two `from './components/navigation';`
  lines, replaced together, once

The `__tests__/` directory under `navigation/` already exists: **Task 1 created
it** for `ProjectList.tokens.test.ts`. `packages/ui/scripts/` already exists too:
**Task 3 created it** for `check-dot-contrast.mjs`. `mkdir -p` either one is a
harmless no-op; neither is needed.

**Nothing is orphaned by this task.** It creates files and appends export names;
it removes no prop, no parameter and no import from any existing file, so
`noUnusedLocals` and `noUnusedParameters` (**`packages/ui/tsconfig.json:15-16`** —
verified; `:20-21` is the `baseUrl`/`paths` block) have nothing new to catch
outside the new files themselves. The only edit to an existing file's *content* is
the two barrel lines, and both keep every name they carry today. `ProjectList.tsx`
is **not** touched — wiring the strip into the row is Task 9.

---

### Contrast: every mark, both themes, computed

Contract §5a is the founder's acceptance test and it is non-negotiable: every mark
clears **WCAG 1.4.11 non-text contrast, 3:1**, against both grounds, and *"a task
that ships a tone without a computed ratio in its notes has not completed."* Light
is the app's default theme (`src/prep/dashboard/src/App.tsx`, anchor
`(localStorage.getItem('prep_ui_mode') as 'light' | 'dark') ?? 'light'`, hint
`:133`), so the light column is the one that decides.

Every number below is **computed output**, not an estimate — re-derive with
`node packages/ui/scripts/check-indicator-contrast.mjs`, which reads the HSL
triplets out of `packages/ui/src/tokens/index.css` so a token reshade fails the
gate instead of silently invalidating this table.

**Which ground each mark is measured against.** `STATUS_DOT_BASE` carries
`ring-1 ring-surface`, so the colour immediately adjacent to *either dot* is
`--surface` no matter what the row underneath is painted — that is what makes the
two-ground test sufficient for them. The four lucide glyphs carry no ring, so they
sit on the bare row ground, which is `--surface` normally, `--surface-raised` when
the row is selected, and `--background` when it is locked (contract §4). All three
are measured.

**Primary grounds — light `--surface: 0 0% 100%` (`#ffffff`) and dark
`--surface: 217 33% 17%` (`#1d283a`):**

| mark | class | light `--surface` | dark `--surface` | worst measurement anywhere | verdict |
|---|---|---|---|---|---|
| activity dot, active | `bg-primary border-primary` | **5.17** | **4.07** | 4.07 (dark, `--surface`) | PASS both |
| activity dot, inactive | `bg-transparent border-text-muted` | **4.70** | **5.78** | 4.70 (light, `--surface`) | PASS both |
| lock glyph | `text-text-muted` | **4.70** | **5.78** | 4.30 (light, raised) | PASS both |
| auto-build glyph | `text-text-muted` | **4.70** | **5.78** | 4.30 (light, raised) | PASS both |
| priority glyph | `fill-primary text-primary` | **5.17** | **4.07** | 3.41 (dark, raised) | PASS both |
| queued glyph | `text-error` | **3.78** | **3.88** | **3.25** (dark, raised) | PASS both |
| group hairline | `bg-text-muted` | **4.70** | **5.78** | 4.30 (light, raised) | PASS both |
| build dot | Task 3's frozen map | 3.19–4.83 | 3.07–4.65 | 3.07 (Task 3's own gate) | PASS both (Task 3) |

The two dots have **two** measurements each, not six: `STATUS_DOT_BASE` carries
`ring-1 ring-surface`, so `--surface` is the only colour they ever touch. The four
ringless glyphs have six each — two themes × three grounds — and their worst
column is taken from the secondary table below. **Nothing on the strip is below
3.25:1 anywhere**, and the queued glyph — the mark the critic named — is
the floor, which is the price of keeping the row's existing red rather than
inventing a new hue for it. Raising it further means moving `--error`, which is a
palette decision outside this task.

**Secondary grounds, for the four ringless glyphs** — light/dark
`--surface-raised` (`#f3f5f6` / `#283548`, the selected row) and `--background`
(`#f9fafb` / `#0f1729`, the locked row after Task 1):

| mark | raised light | raised dark | background light | background dark |
|---|---|---|---|---|
| lock / auto-build glyph | **4.30** | **4.84** | **4.49** | **6.97** |
| priority glyph | **4.73** | **3.41** | **4.95** | **4.91** |
| queued glyph | **3.46** | **3.25** | **3.62** | **4.68** |
| group hairline | **4.30** | **4.84** | **4.49** | **6.97** |

**Four tones that are not on the strip — the three the pass-3a draft shipped, and
the mark as the row ships it today — each measured rather than argued about:**

| rejected tone | light | dark | why it is gone |
|---|---|---|---|
| `text-error opacity-60` (queued glyph) | **2.30 FAIL** | **2.17 FAIL** | §5a names this one explicitly: *"The queued-behind-exclusive glyph carries no `opacity-60`."* The critic measured it as the least visible mark on the row in both themes — and it is the **one signal preserved from the deleted star**, so it is the last mark that can afford to be faint. Deleting the modifier is the whole fix: the same red clears 3.78 / 3.88 on `--surface`, 3.46 / 3.25 on `--surface-raised`, 3.62 / 4.68 on `--background`. |
| *the same mark as the row ships it today* | **1.63 FAIL** | **1.51 FAIL** | Worse than the draft, and worth recording so nobody "restores" it. `ProjectList.tsx` puts `opacity-60` on the star **and** on the `<button>` around it (anchors: `isDeprioritized && isNone ? 'text-destructive opacity-60'` and `isDeprioritized && isNone && 'opacity-60'`), so the red composites twice — 0.6 × 0.6 = 0.36. And the hue never arrives at all in the shipped app: the class is `text-destructive`, which `src/prep/dashboard/tailwind.config.js` maps nowhere (contract §10), so the glyph inherits whatever colour it is sitting in. The signal this task is preserving is, today, a 36%-opacity star of no particular colour. |
| `border-text-subtle` / `text-text-subtle` (inactive dot, lock glyph) | **2.71 FAIL** | 3.16 pass | `--text-subtle` is chosen to contrast with its own theme's *text*, not to work as a mark on the surface. It fails light on every ground (2.71 / 2.48 / 2.60). `--text-muted` is the same grey family one step darker, is mapped in both Tailwind configs, and passes everywhere. |
| `bg-border` (group hairline) | **1.33 FAIL** | **1.46 FAIL** | `--border` is a hairline *between panels*, not a mark. At 1.33:1 on white the rule that exists to stop two dots reading as one control is itself invisible, so it discharged finding 15 on paper only. `bg-text-muted` makes it a rule you can see. |

**What this does not change.** The active dot stays `bg-primary border-primary`
(5.17 / 4.07 — it was already passing) because Task 3's `ACTIVITY_TONES`
non-collision test is written against that exact string and it is the one tone this
task must not move. The inactive tone moves from `border-text-subtle` to
`border-text-muted`; **that turns no frozen test red** — Task 3's guard is a
*negative* assertion (no build-status tone may contain all the tokens of an activity
tone), no status tone contains `bg-transparent`, and the suite stays green either
way. Step 9 proves it. Task 3's hand-off #2 prose ("the activity tones stay exactly
…") is stale for that one string, and §5a, which was written after it and which
demands a computed ratio for every tone, is why.

**The two hue reuses on the strip, and why each is legal.** §5a: *"Two marks that
differ only by fill-vs-outline in the same hue are not distinguishable at this
size — give them different hues or different glyphs."*
- The inactive dot and the auto-build glyph are both `--text-muted`. Different
  glyphs (a 10px outlined circle; a refresh arrow), so they are separable.
- The queued glyph (`--error` red) and the `error` build dot (`bg-red-600`) are the
  one pair that can co-occur on a single row. Different glyphs (a struck-through
  outline circle; a solid rotated square), so they are separable.
- The active dot (blue disc) and the inactive dot (grey outline) differ by hue as
  well as by fill, which is what §5a asks for.

**One pair that is *not* fixed here, and why.** `boost` and `exclusive` are the
same blue star and differ only by a `drop-shadow` glow. Both measure 5.17 / 4.07,
so neither is illegible — but at 12px the glow is a weak second channel. §5a's
clause is about marks that sit *beside each other*, and these two are mutually
exclusive states of one slot that never appear together, so widening the vocabulary
is a design decision to take explicitly rather than smuggle into a refactor. Filed
as **T4-TODO-4**.

---

### Where this departs from the pass-3a draft, and why

| # | The draft had | The contract says | Resolution |
|---|---|---|---|
| 1 | `activityStatus: ActivityStatus` — the row passes its already-resolved value | §2: `isPro: boolean`, **required**; §7: "`ProjectRowIndicators` applies the **same** normalisation via its required `isPro`" | The prop is `isPro`. The component applies `isPro && raw === 'locked' ? 'inactive' : raw` — character-for-character the rule anchored in `ProjectList.tsx` at `const status = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;` (hint `:51`, unmoved by Task 1). |
| 2 | no `collapsed` prop | §2 lists `collapsed?: boolean` | Added, and it does two things: the strip wraps instead of overflowing the `w-16` rail (`Sidebar.tsx`, anchor `collapsed ? 'w-16' : 'transition-[width] duration-0',`, hint `:86`), and the hairline rule between the two dot groups is dropped, because a rule inside a wrapped stack points the wrong way. |
| 3 | activity dot at `w-2.5 h-2.5 border-2`, hand-typed | §2 + Task 3 hand-off #1: import `STATUS_DOT_BASE`; tone `bg-primary border-primary` | Imported, never re-typed — contract §2's rule and CRITICAL fix 2. Under §5a that constant is now 10px with `ring-1 ring-surface`, so the two dots are the same 10px circle and are told apart by hue, by glyph and by the rule between them, never by size. The inactive tone is `bg-transparent border-text-muted`, not `border-text-subtle`: measured, `--text-subtle` is 2.71:1 on the light ground and fails §5a. |
| 4 | `drop-shadow-[0_0_3px_hsl(var(--primary))]` | §4 fixes the row's glow to `drop-shadow-[0_0_4px_hsl(var(--primary))]` | Uses the §4 string, so the strip's exclusive glow and the row's are the same effect. |
| 5 | `title` tooltips, via an SVG `<title>` child on each lucide icon | — | Dropped. Task 3 is frozen with **no** `title` on the status dot and a test that pins its absence, on the grounds that it duplicates the accessible name `aria-label` already supplies. Two adjacent indicators cannot disagree about that. It is also a latent defect: `createLucideIcon` appends `children` into an unkeyed array (`node_modules/lucide-react/dist/cjs/lucide-react.js:41-42`, the `...Array.isArray(children) ? children : [children]` spread), so a `<title>` child emits a React key warning on every render. |
| 6 | barrel replacement carried `ProjectRowIndicators` only | §3: all four values at once, one replacement, nobody re-edits | All four. The two operations-panel modules are created here as interface pins so the line resolves. |
| 7 | "Do **not** run `src/prep/dashboard` `tsc` as part of this task" | §1: the dashboard gate is **exactly 6 `TS2322` errors** in `src/hooks/useEnrichment.ts` | It is run and compared to those six. `src/prep/dashboard/tsconfig.json` aliases `"@prep/ui": ["../../../packages/ui/src/index.ts"]` (hint `:20`), so this task edits a file inside the dashboard's own program; "it fails anyway" is not a reason to skip a gate that has a number. |
| 8 | `<CircleSlash className="w-3 h-3 text-error opacity-60" />` | §5a: "The queued-behind-exclusive glyph carries **no `opacity-60`**" | The modifier is gone. Measured on `--surface`: 2.30 / 2.17 with it (fails both themes), 3.78 / 3.88 without; on the selected row 3.46 / 3.25 and on a locked row 3.62 / 4.68, so it clears 3:1 on every ground it can land on. Nothing else about the glyph changes — same hue, same 12px glyph, same gate. |
| 9 | `bg-border` on the group hairline | §5a: every mark computed, ≥3:1 | `bg-text-muted`. `bg-border` measures 1.33 / 1.46 — the separator that exists to keep two dots from reading as one control could not itself be seen. |
| 10 | the cold state was never stated | §5 gates the build dot on knowledge | Confirmed and pinned by a test: a brand-new, never-visited project renders **exactly one mark**, the blue active dot (5.17 / 4.07). See below. |

### The cold state: what a brand-new project shows

**Verdict, in answer to the critic's third question: yes — one blue dot and
nothing else is the intended cold state, and it is the most legible mark on the
strip.** It is not an empty row and not a placeholder; it is the complete truth
about a project nobody has built yet. Measured, a 10px solid `--primary` disc
with `ring-1 ring-surface` is **5.17:1 light / 4.07:1 dark** — the highest-scoring
mark in the light theme, which is the app's default. On the Free tier the same
cold row can instead come back `locked`, which shows a padlock at **4.70 light /
5.78 dark** (4.30 / 4.84 on a selected row, 4.49 / 6.97 on a locked row's
`--background`). Both cold states clear §5a comfortably; neither is the floor.

A project added a moment ago and never selected renders **one blue dot and nothing
else**, and that is correct:

- `activity_status` comes back `"active"` from the list endpoint
  (`src/prep/services/project_helpers.py`, anchor
  `return "active" if is_project_active(proj) else "inactive"`, and the Free-tier
  `slots.get(project_id, "locked")` below it) → the active dot. **On Free, a new
  project past the slot limit comes back `"locked"` instead**, so its cold state is
  a padlock, not a dot. Both are truthful and both are measured above.
- `auto_rebuild_enabled` is false until someone configures it → no glyph. §6 forbids
  this glyph from claiming anything anyway.
- `priority_level` is `'none'` → no star, by the same rule the row uses today.
- `deprioritized` is false unless some *other* project holds exclusive.
- `status_known` is false, because `projectStatuses` is written only for the
  selected/hydrated project (contract §5) → **no build dot**. This is the §5
  decision working as designed: show nothing rather than a false `'pending'`.

So the cold row reads "active, nothing configured, nothing known" — which is
exactly what is true of it. It is legible (a 10px solid `--primary` disc at 5.17:1
light / 4.07:1 dark, with its own `ring-1 ring-surface` separating it from the row),
it is announced ("Active"), and it cannot be mistaken for anything else on the
strip:

- **not the build dot** — Task 3's `building` tone is a cyan **square** that spins
  (`rounded-[2px] motion-safe:animate-spin`), and its frozen non-collision test
  forbids any build tone from resolving to `bg-primary border-primary`. A blue
  disc is the activity dot and only the activity dot.
- **not the priority star** — same hue, different glyph, and the star renders only
  at `boost`/`exclusive`, which a new project is not.
- **not an error** — nothing red is on a cold row.

The alternative — inventing an "unknown" mark for the cold state — was rejected
because it would put a glyph on every row of a fresh install saying only that the
app has not looked yet, which is noise about the client, not a report about the
project. The one thing it must not become is a `'pending'` build dot: that is a
claim about an index nobody has read (contract §5). The test `announces an active
project, and shows nothing else on a brand-new one` pins the whole of this by
asserting `queryAllByRole('img')` has length **1**.

### Findings dispositions (`findings/task-4.md`, 18 findings)

- **1 and 3 — [CRITICAL] the new components never reach `packages/ui/src/index.ts`.**
  **Adopted, and widened.** Both findings proposed bolting the barrel edit onto
  Task 7. Contract §3 overrides that: the edit happens **here**, once, carrying
  every new navigation symbol, and Step 10's `git add` includes
  `packages/ui/src/index.ts` — which no other task's pathspec reaches. Step 5
  adds a guard that reads the barrel off disk and fails if a name is missing, so
  the defect cannot come back silently in Task 6, 7 or 8.
- **6, 7, 10, 16, 18 — [MEDIUM/LOW] the strip re-derives activity and loses the
  Pro `locked → inactive` coercion.** One defect reported five ways. **Adopted
  once,** in the shape contract §2 pins: required `isPro`, the same expression the
  row already runs. Finding 10's own text offers exactly this as its alternative.
  Findings 16/18 also asked to de-duplicate the padlock: contract §7 settles that
  in the strip's favour — "A locked row shows **one** padlock: the strip's glyph" —
  and assigns the scrim-badge deletion to Task 9. Hand-off #3 below carries it.
- **8, 12, 17 — [MEDIUM] the `selected &&` gate hides truthful build state, and
  prints "Pending" for six seconds after every switch.** One defect reported
  three ways. **Adopted,** in the shape contract §5 pins: there is **no `selected`
  prop at all**; the dot renders iff `project.status_known`, which Task 2 maps as
  `ps !== null || building`. That answers finding 8/12 (a building project stays
  truthful after the user switches away, because `deriveStatus` returns
  `'building'` from its `building` argument before it consults `ps`) and finding
  17 in the same stroke (nothing renders before hydration, so the newly
  introduced "Pending" lie never appears).
- **5 and 11 — [HIGH/MEDIUM] the queued-behind-exclusive signal is deleted with
  no replacement.** **Adopted.** Contract §3 assigns the glyph to this task,
  inside this component, fed by `deprioritized`. Finding 5 item 4's landmine is
  honoured: the label is `Queued behind an exclusive project` and contains no
  occurrence of the word *priority*, so the `queryByRole('img', { name: /priority/i })`
  assertions stay meaningful. The glyph also loses the `opacity-60` the draft
  inherited from the old star (2.30 / 2.17 — the faintest mark on the row, on the
  one signal being preserved); see the contrast section. **Finding 11 item 2 — fire
  the glyph regardless of the row's own level — declined for this plan,** adopting
  finding 5 item 6's reasoning instead: `scheduler.py` does hold every *other*
  project with an active stage, so today's `isNone` gate genuinely under-reports,
  but widening a signal is a design decision to take explicitly, not to smuggle
  into a refactor. This task preserves today's exact gate so the inversion is
  behaviour-neutral, and files the widening as **T4-TODO-2**.
- **4 — [CRITICAL] `config.auto_rebuild.enabled` arms nothing.** **Evidence
  adopted in full; remedy declined,** identically to frozen Task 2's disposition
  of the same finding. Contract §6 pins the source (`config.auto_rebuild.enabled`),
  the symbol (`auto_rebuild_enabled`) and the words: the `aria-label` is
  **`Auto-build configured`** — never "on", "armed", or "watcher running". The
  panel gets no editor for it (§6: "No `onSetAutoBuild`"), so no control ships
  that lies about what it does. The two-switch divergence is **T4-TODO-1**.
- **9 — [MEDIUM] the build dot is colour-alone and its `title` is unreachable.**
  **Already discharged by frozen Task 3,** which gave `statusDotConfig` a
  non-colour axis (disc / square / diamond), eight measured solid fills, and no
  `title`. **Finding 9 item 3 — fold the status label into a row-level
  `aria-label` — declined:** contract §9 forbids `aria-label={project.name}` on the
  row outright, because a container `aria-label` replaces the contents-based name
  computation and silences every indicator this task exists to add.
- **15 — [MEDIUM] two hand-rolled 8px dots side by side read as one control.**
  **Adopted twice over.** Frozen Task 3 exported `STATUS_DOT_BASE` for exactly
  this, moved it to 10px, and added `ring-1 ring-surface` so adjacent marks stay
  separable. This task adds the second half: a `w-px h-3 bg-text-muted` rule
  between the configuration group and the live-status group — **not** the draft's
  `bg-border`, which measures 1.33:1 on white and so discharged the finding on
  paper only.
- **2 — [CRITICAL] `aria-label` on the `role="button"` row silences the strip.**
  Real, and **not this task's file.** Contract §9 settles it (row name becomes a
  real `<button>`; `role="button"` comes off the wrapper; the strip is a
  sibling), and §3 gives `ProjectList.tsx` to Task 9. Hand-off #4 carries the
  structural assertions that catch it, because Testing Library's role queries
  model neither presentational children nor container-`aria-label` precedence and
  will pass green against an accessibility tree containing nothing.
- **13 — [MEDIUM] archeology's resting state is missing from the vocabulary.**
  **Declined as a code step.** `archeologyStatus` reaches `App.tsx` for the
  selected project only (anchor: the `archeologyStatus,` line in `App.tsx`'s
  destructure of the archeology hook, hint `:420`) and is not a field on `ProjectSummary`
  (`packages/ui/src/types.ts`, the `export interface ProjectSummary {` block, hint
  `:63-75`), so there is nothing per-row to render. **T4-TODO-3.**
- **14 — [MEDIUM] the new stories ship to the public Storybook bundle with
  internal JSDoc.** **Half adopted here, half handed on.** The half this task
  owns: the prop descriptions below carry no backend `file:line` and no
  design-review history, because Storybook renders prop JSDoc in the Controls
  panel even with autodocs off. The reasoning lives in this plan and in
  non-JSDoc `//` comments inside the function body, which nothing renders. The
  other half — `internalStoryFilter` in `.storybook/main.ts` (anchor:
  `const internalStoryFilter =`, hint `:22`) and a
  `STORYBOOK_PUBLIC=true` build — is Task 12's, which contract §3 makes the sole
  owner of every story file. Hand-off #7.

### TODO rows this task files rather than fixes

| id | row |
|---|---|
| **T4-TODO-1** | `config.auto_rebuild.enabled` and the `prep_index_auto_rebuild` localStorage flag are two switches for one behaviour, and only the second starts a watcher (`useTraceSystem.ts:136` → `useProjectManager.ts:381`). The two settings surfaces that write the first (`settings/v2/pages/TraceIndexing.tsx:52-63`, `packages/ui/src/components/project/ProjectSettingsPanel.tsx:427-433`) arm nothing. Contract §6 records it; reconciling them is a product decision. |
| **T4-TODO-2** | The queued-behind-exclusive gate under-reports. `scheduler.py` stamps `reason="exclusive"` holds on every *other* project with an active stage, not only `priority_level: 'none'` ones, so a boosted project is held too and shows an unqualified star. Decide explicitly whether the glyph widens to all non-holders. |
| **T4-TODO-3** | Archeology's resting state (finding 13) is absent from the indicator vocabulary because no per-project field carries it — `archeologyStatus` is selected-project-only. Add the field, or record the deferral by name. |
| **T4-TODO-4** | `boost` and `exclusive` are the same blue star and differ only by a `drop-shadow` glow. Both clear 3:1 (5.17 / 4.07), so this is not a contrast failure, and the two states never appear side by side — but at 12px the glow is a weak way to answer "which one is this row?". The fix is a second glyph for one of them, which is a vocabulary decision, not a refactor. |
| **T4-TODO-6** | Frozen Task 3's `StatusBadge.test.tsx` carries `const ACTIVITY_TONES = ['bg-primary border-primary', 'bg-transparent border-text-subtle'];` — the second string is the tone §5a rejected at 2.71:1 and this task replaced with `border-text-muted`. The guard stays green and stays *sound* (it is a negative assertion, and no build-status tone contains `bg-transparent`), but its second entry now describes a tone nothing renders. Task 3 is frozen and contract §3 gives that file to Task 3, so **this task does not edit it**; whoever next opens `StatusBadge.test.tsx` should swap the string. |
| **T4-TODO-5** | On a locked row, `ProjectList.tsx` wraps the row's left group in `opacity-40` (anchor: `cn("flex items-center gap-1.5 min-w-0", isLocked && "opacity-40")`). Any mark composited at 0.4 collapses: `--text-muted` → 1.69 / 2.09, `--primary` → 1.81 / 1.74, `--error` → 1.72 / 1.59, all far below 3:1. The strip escapes this only because it lands in the row's *right-hand* group (hand-off #8), so the row-level dimming of locked content is a pre-existing §5a failure that this plan does not fix and must not extend. |

---

- [ ] **Step 0: Start clean and write down the baselines you are working from**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output** — Tasks 1, 2 and 3 are committed and nothing else is in
flight.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

**Write down the two numbers this prints.** Every expectation below is stated as
a delta against them, never as an absolute. For orientation only: contract §1's
merge-base reading is 23 files / 311 tests, frozen Task 1 added +1 file / +14
tests and frozen Task 3 added +1 file / +19 tests, and frozen Task 2 added no
`packages/ui` test at all (its suite is the dashboard workspace's). If the reading
is not 2 files and 33 tests above contract §1, stop — something earlier did not
land as frozen.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1: `exit=0`, no output.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c "error TS"
```

Expected — contract §1: `6`. All six are `TS2322` in `src/hooks/useEnrichment.ts`
at 110, 111, 285, 286, 657 and 658.

**Then read the one string this task must not re-type** (CRITICAL fix 2 /
contract §2):

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && grep -n "export const STATUS_DOT_BASE" -A 2 src/components/status/StatusBadge.tsx
```

Expected — Task 3's post-§5a value:

```
export const STATUS_DOT_BASE =
  'inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0';
```

If that string differs, the tables in this task are stale — stop and re-measure
rather than hard-coding anything from it into `ProjectRowIndicators.tsx`.

Finally, confirm the two activity tones still merge cleanly onto it — this is what
Step 3's tone assertions are written against, and it is checked rather than assumed:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && node -e "
const {twMerge}=require('tailwind-merge');
const B='inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0';
for (const t of ['bg-primary border-primary','bg-transparent border-text-muted'])
  console.log(JSON.stringify(twMerge(B+' '+t)));
"
```

Expected — every base token survives in both, because `border` (a width) and
`border-primary` / `border-text-muted` (a colour) are different merge groups:

```
"inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0 bg-primary border-primary"
"inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0 bg-transparent border-text-muted"
```

---

- [ ] **Step 1: Write the failing test for `ProjectRowIndicators`**

Create `packages/ui/src/components/navigation/__tests__/ProjectRowIndicators.test.tsx`:

```tsx
/**
 * Task 4 guard — the row's read-only indicator strip.
 *
 * vitest.config.ts sets `globals: false`, so describe/it/expect/afterEach are
 * imported explicitly. vitest.setup.ts pulls in
 * `@testing-library/jest-dom/vitest`, so `toBeInTheDocument` is available. The
 * include glob matches this `__tests__/` sibling, so no config change is needed.
 *
 * Four contract clauses are pinned here and nowhere else:
 *   §7  a stale `locked` is Inactive on Pro and Locked on Free — the strip runs
 *       the SAME rule as the row, never a second one.
 *   §5  the build dot is gated on `status_known`, i.e. on knowledge, never on
 *       selection. There is no `selected` prop to gate on.
 *   §6  auto-build is *configured* intent. Not "on", not "armed", not a running
 *       watcher.
 *   §5a every mark is a measured tone with no `opacity-*` modifier anywhere. The
 *       ratios live in the plan and in scripts/check-indicator-contrast.mjs; what
 *       is pinned here is the class strings those ratios were computed from, so a
 *       tone cannot drift away from its measurement unnoticed.
 *
 * Read classes off an SVG with getAttribute('class'), never `.className` — on an
 * SVGElement that is an SVGAnimatedString, and a string assertion against it
 * passes silently against nonsense.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { ProjectRowIndicators } from '../ProjectRowIndicators';
import { STATUS_DOT_BASE } from '../../status/StatusBadge';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

/**
 * The component's own source, for the two structural pins at the bottom of this
 * file. Pattern: `trace/__tests__/statsSafeState.test.ts` (anchor, `:20-27`:
 * `readFileSync(resolve(__dirname, '..', 'GraphEnrichmentPipeline.tsx'), 'utf-8')`).
 * `__dirname` here is …/src/components/navigation/__tests__.
 */
const SRC = readFileSync(
  resolve(__dirname, '..', 'ProjectRowIndicators.tsx'),
  'utf-8',
);

/**
 * SRC with comments removed. Both structural pins below run against THIS, not
 * against SRC: the component's prose deliberately names `opacity-60` as the
 * thing contract §5a forbids, and an assertion that made that sentence
 * unwritable would be a worse outcome than the defect it guards.
 */
const CODE = SRC.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');

const project = (over: Partial<ProjectSummary> = {}): ProjectSummary => ({
  id: 'p1',
  name: 'Demo',
  path: '/tmp/demo',
  mode: 'standalone',
  status: 'pending',
  activity_status: 'active',
  priority_level: 'none',
  auto_rebuild_enabled: false,
  status_known: false,
  ...over,
});

const classOf = (el: Element) => el.getAttribute('class') ?? '';

describe('ProjectRowIndicators — activity, under the row\'s own rule', () => {
  it('announces an active project, and shows nothing else on a brand-new one', () => {
    // The cold state: added a moment ago, never selected. activity_status comes
    // back "active", nothing is configured, and status_known is false, so the
    // whole strip is one blue dot. That is the §5 decision working — show
    // nothing rather than a false 'pending'.
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    expect(screen.getByRole('img', { name: 'Active' })).toBeInTheDocument();
    expect(screen.queryAllByRole('img')).toHaveLength(1);
  });

  it('announces an inactive project', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: 'inactive' })} isPro={false} />,
    );
    expect(screen.getByRole('img', { name: 'Inactive' })).toBeInTheDocument();
  });

  it('announces a locked project on the Free tier', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: 'locked' })} isPro={false} />,
    );
    const lock = screen.getByRole('img', { name: 'Locked' });
    expect(lock).toBeInTheDocument();
    // §5a: --text-subtle is 2.71:1 on the light ground. --text-muted is 4.70.
    expect(classOf(lock)).toContain('text-text-muted');
    expect(classOf(lock)).not.toContain('text-text-subtle');
  });

  it('shows Inactive, not Locked, for a stale locked project on Pro', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: 'locked' })} isPro />,
    );
    expect(screen.getByRole('img', { name: 'Inactive' })).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: 'Locked' })).toBeNull();
  });

  it('treats a missing activity_status as active', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: undefined })} isPro={false} />,
    );
    expect(screen.getByRole('img', { name: 'Active' })).toBeInTheDocument();
  });
});

describe('ProjectRowIndicators — configuration', () => {
  it('hides the auto-build glyph when auto-build is not configured', () => {
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    expect(screen.queryByRole('img', { name: /auto-build/i })).toBeNull();
  });

  it('announces auto-build as configured, never as armed or running', () => {
    render(
      <ProjectRowIndicators project={project({ auto_rebuild_enabled: true })} isPro={false} />,
    );
    // Contract §6: config.auto_rebuild.enabled is persisted intent. The watcher
    // starts from a different flag entirely, so this label may not claim it.
    const glyph = screen.getByRole('img', { name: 'Auto-build configured' });
    expect(glyph).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: /armed|running|watching/i })).toBeNull();
    expect(classOf(glyph)).toContain('text-text-muted'); // 4.70 / 5.78
  });

  it('shows no priority glyph at level none', () => {
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    expect(screen.queryByRole('img', { name: /priority/i })).toBeNull();
  });

  it('announces a boosted project', () => {
    render(
      <ProjectRowIndicators project={project({ priority_level: 'boost' })} isPro={false} />,
    );
    const star = screen.getByRole('img', { name: 'Boosted priority' });
    expect(star).toBeInTheDocument();
    expect(classOf(star)).toContain('fill-primary'); // 5.17 / 4.07
  });

  it('announces an exclusive project distinctly from a boosted one', () => {
    render(
      <ProjectRowIndicators project={project({ priority_level: 'exclusive' })} isPro={false} />,
    );
    const star = screen.getByRole('img', { name: 'Exclusive priority' });
    expect(star).toBeInTheDocument();
    // Contract §4's corrected glow: --color-primary does not exist.
    expect(classOf(star)).toContain('drop-shadow-[0_0_4px_hsl(var(--primary))]');
  });

  it('falls back to the legacy is_starred flag when priority_level is absent', () => {
    render(
      <ProjectRowIndicators
        project={project({ priority_level: undefined, is_starred: true })}
        isPro={false}
      />,
    );
    expect(screen.getByRole('img', { name: 'Boosted priority' })).toBeInTheDocument();
  });
});

describe('ProjectRowIndicators — queued behind an exclusive holder', () => {
  it('flags a project queued behind the holder, at full strength', () => {
    render(<ProjectRowIndicators project={project()} isPro={false} deprioritized />);
    const glyph = screen.getByRole('img', { name: 'Queued behind an exclusive project' });
    expect(glyph).toBeInTheDocument();
    // Contract §5a names this mark: no opacity-60. With it, --error measures
    // 2.30 light / 2.17 dark; without it, 3.78 / 3.88. It is also the one
    // signal preserved from the deleted star, so it cannot be the faintest
    // thing on the row.
    expect(classOf(glyph)).toContain('text-error');
    expect(classOf(glyph)).not.toMatch(/opacity-/);
  });

  it('flags nothing when no project holds exclusive', () => {
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    expect(screen.queryByRole('img', { name: /queued/i })).toBeNull();
  });

  it('keeps the queued label clear of the word "priority"', () => {
    // The row's old tooltip was 'Queued — another project has exclusive
    // priority'. Reinstating that string here would make every /priority/i
    // assertion above ambiguous.
    render(<ProjectRowIndicators project={project()} isPro={false} deprioritized />);
    expect(screen.queryByRole('img', { name: /priority/i })).toBeNull();
  });

  it('leaves a project that holds its own priority level unflagged', () => {
    render(
      <ProjectRowIndicators
        project={project({ priority_level: 'boost' })}
        isPro={false}
        deprioritized
      />,
    );
    expect(screen.queryByRole('img', { name: /queued/i })).toBeNull();
    expect(screen.getByRole('img', { name: 'Boosted priority' })).toBeInTheDocument();
  });
});

describe('ProjectRowIndicators — build status', () => {
  it('hides build status while the status is unknown', () => {
    render(
      <ProjectRowIndicators
        project={project({ status: 'fresh', status_known: false })}
        isPro={false}
      />,
    );
    expect(screen.queryByRole('img', { name: 'Fresh' })).toBeNull();
    expect(screen.queryByRole('img', { name: 'Pending' })).toBeNull();
  });

  it('shows build status on any row whose status is known', () => {
    render(
      <ProjectRowIndicators
        project={project({ status: 'fresh', status_known: true })}
        isPro={false}
      />,
    );
    expect(screen.getByRole('img', { name: 'Fresh' })).toBeInTheDocument();
  });

  it('shows a building project with no notion of selection anywhere', () => {
    render(
      <ProjectRowIndicators
        project={project({ status: 'building', status_known: true })}
        isPro={false}
      />,
    );
    expect(screen.getByRole('img', { name: 'Building' })).toBeInTheDocument();
  });

  it('separates the two dots with a visible rule that is not announced', () => {
    const { container } = render(
      <ProjectRowIndicators
        project={project({ status: 'fresh', status_known: true })}
        isPro={false}
      />,
    );
    const rule = container.querySelector('[aria-hidden="true"]');
    expect(rule).not.toBeNull();
    // §5a: bg-border measures 1.33:1 on the light ground — a separator nobody
    // can see does not separate anything. bg-text-muted is 4.70.
    expect(classOf(rule as Element)).toContain('bg-text-muted');
    // Exactly two: the activity dot and the build dot. The rule is not one.
    expect(screen.queryAllByRole('img')).toHaveLength(2);
  });
});

describe('ProjectRowIndicators — collapsed rail', () => {
  it('wraps and drops the separating rule when collapsed', () => {
    const { container } = render(
      <ProjectRowIndicators
        project={project({ status: 'fresh', status_known: true })}
        isPro={false}
        collapsed
      />,
    );
    const strip = container.firstElementChild as HTMLElement;
    expect(strip.className.split(/\s+/)).toContain('flex-wrap');
    expect(container.querySelector('[aria-hidden="true"]')).toBeNull();
  });

  it('does not wrap when expanded', () => {
    const { container } = render(
      <ProjectRowIndicators project={project()} isPro={false} />,
    );
    const strip = container.firstElementChild as HTMLElement;
    expect(strip.className.split(/\s+/)).not.toContain('flex-wrap');
  });

  it('announces every indicator it announces when expanded', () => {
    render(
      <ProjectRowIndicators
        project={project({
          auto_rebuild_enabled: true,
          priority_level: 'boost',
          status: 'fresh',
          status_known: true,
        })}
        isPro={false}
        collapsed
      />,
    );
    for (const name of ['Active', 'Auto-build configured', 'Boosted priority', 'Fresh']) {
      expect(screen.getByRole('img', { name })).toBeInTheDocument();
    }
  });
});

describe('ProjectRowIndicators — contract', () => {
  it('renders no interactive element, and no mark at reduced opacity', () => {
    const { container } = render(
      <ProjectRowIndicators
        project={project({
          auto_rebuild_enabled: true,
          priority_level: 'exclusive',
          status: 'building',
          status_known: true,
        })}
        isPro={false}
        deprioritized
      />,
    );
    expect(screen.queryAllByRole('button')).toHaveLength(0);
    expect(screen.queryAllByRole('switch')).toHaveLength(0);
    expect(screen.queryAllByRole('link')).toHaveLength(0);
    // Contract §5a, the durable guard: an opacity modifier composites a mark
    // toward its ground and destroys the measured ratio. This renders every
    // mark the strip has at once, so one sweep covers all of them.
    for (const el of Array.from(container.querySelectorAll('*'))) {
      expect(classOf(el), `${el.tagName} carries an opacity modifier`).not.toMatch(
        /(?:^|\s|:)opacity-/,
      );
    }
  });

  it('paints the activity dot with the shared geometry and its pinned tone', () => {
    // Contract §2 / Task 3 hand-off #1: this dot sits beside StatusBadge's, so
    // it reuses STATUS_DOT_BASE and keeps the active tone Task 3's
    // non-collision test asserts no build-status tone may resolve to. The loop
    // over the constant is deliberate — hard-coding the tokens here would be
    // the geometry re-typed in a second place, which is what §2 forbids.
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    const dot = screen.getByRole('img', { name: 'Active' });
    const classes = classOf(dot).split(/\s+/);
    for (const token of STATUS_DOT_BASE.split(' ')) {
      expect(classes).toContain(token);
    }
    expect(classes).toContain('bg-primary');   // 5.17 light / 4.07 dark
    expect(classes).toContain('border-primary');
  });

  it('paints the inactive dot with the other measured tone', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: 'inactive' })} isPro={false} />,
    );
    const classes = classOf(screen.getByRole('img', { name: 'Inactive' })).split(/\s+/);
    expect(classes).toContain('bg-transparent');
    // §5a: border-text-subtle is 2.71:1 on white and fails. --text-muted is 4.70.
    expect(classes).toContain('border-text-muted');
    expect(classes).not.toContain('border-text-subtle');
  });

  it('imports the dot geometry instead of re-typing it', () => {
    // Contract §2, as a structural pin rather than a rendered one: the test
    // above passes just as happily against a hand-typed copy of the same
    // tokens, and a copy is exactly the defect — Task 3 has already moved this
    // string once (8px -> 10px + ring), and a second copy would have silently
    // desynced the two neighbouring dots that day.
    expect(CODE).toMatch(
      /import \{[^}]*\bSTATUS_DOT_BASE\b[^}]*\} from '\.\.\/status\/StatusBadge';/,
    );
    for (const token of ['w-2.5', 'h-2.5', 'rounded-full', 'ring-1', 'ring-surface']) {
      expect(CODE, `${token} is re-typed; compose STATUS_DOT_BASE instead`).not.toContain(
        token,
      );
    }
  });

  it('carries no opacity modifier in its own source', () => {
    // The render sweep above only sees the marks one fixture happens to
    // produce. This sees every class string in the file, including a branch a
    // future edit adds and nothing renders yet.
    expect(CODE).not.toMatch(/opacity-\d/);
  });
});
```

Three notes for the executor, so none of them is rediscovered:

- The fixture sets `auto_rebuild_enabled` and `status_known` directly. Both are
  optional fields Task 2 added to `ProjectSummary`; if Task 2 has not landed this
  file will not typecheck, which is the correct ordering signal.
- Classes are read with `getAttribute('class')` everywhere, because most of these
  indicators are lucide `<svg>` elements. Do **not** read `.className` off an
  `SVGElement` — it is an `SVGAnimatedString`, not a string, and `toContain`
  against it passes silently. `.className` is used only on the strip's own
  `<div>` in the collapsed tests, where it is a real string.
- The last two tests read the component's **source**, not its output, and that is
  deliberate: a hand-typed copy of `STATUS_DOT_BASE`'s tokens renders identically
  to the imported constant, and an `opacity-*` on a branch no fixture exercises
  renders nothing at all — both defects are invisible to a render assertion.
  `__dirname` resolves under vitest here; the in-repo precedent is
  `src/components/trace/__tests__/statsSafeState.test.ts` (anchor:
  `readFileSync(resolve(__dirname, '..', 'GraphEnrichmentPipeline.tsx'), 'utf-8')`,
  hint `:24-27`). Both assertions run against `CODE` — the source with comments
  stripped — because the component's own comments name `opacity-60` as the thing
  §5a forbids, and a guard that made that sentence unwritable would cost more
  than it protects.

---

- [ ] **Step 2: Run it and watch it fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectRowIndicators.test.tsx 2>&1 | tail -8
```

Expected: a **collection** failure, not assertion failures — the module under
test does not exist yet, so no individual test runs:

```
 FAIL  src/components/navigation/__tests__/ProjectRowIndicators.test.tsx [ src/components/navigation/__tests__/ProjectRowIndicators.test.tsx ]
Error: Failed to resolve import "../ProjectRowIndicators" from "src/components/navigation/__tests__/ProjectRowIndicators.test.tsx". Does the file exist?

 Test Files  1 failed (1)
      Tests  no tests
```

---

- [ ] **Step 3: Implement `ProjectRowIndicators`, and check in the contrast gate**

Create `packages/ui/src/components/navigation/ProjectRowIndicators.tsx`:

```tsx
import { CircleSlash, Lock, RefreshCw, Star } from 'lucide-react';
import type { ActivityStatus, PriorityLevel, ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { StatusBadge, STATUS_DOT_BASE } from '../status/StatusBadge';

export interface ProjectRowIndicatorsProps {
  /** The row's project. Nothing here mutates it. */
  project: ProjectSummary;
  /**
   * The account tier. Paid tiers have no locked state, so a project still
   * reported as locked is shown as inactive — the same rule the row applies to
   * its own styling and click behaviour. Required, so every call site is
   * checked rather than defaulted.
   */
  isPro: boolean;
  /** True when a different project currently holds exclusive priority. */
  deprioritized?: boolean;
  /** True in the collapsed sidebar rail, where the strip wraps instead of overflowing. */
  collapsed?: boolean;
  className?: string;
}

const ACTIVITY_LABEL: Record<ActivityStatus, string> = {
  active: 'Active',
  inactive: 'Inactive',
  locked: 'Locked',
};

// Contract §5a: every mark clears 3:1 against both --surface grounds, computed,
// never estimated. Re-derive with
// `node packages/ui/scripts/check-indicator-contrast.mjs`.
//
//   bg-primary        5.17 light / 4.07 dark
//   border-text-muted 4.70 light / 5.78 dark
//
// The active tone is also pinned from the other side: StatusBadge's `dot`
// variant sits immediately beside this dot and its test asserts that no
// build-status tone resolves to it. --text-subtle was the draft's inactive
// tone and measures 2.71 on the light ground, which is the app's default
// theme, so it is out; --text-muted is the same grey one step darker and is
// mapped in both tailwind configs.
const ACTIVITY_TONE: Record<Exclude<ActivityStatus, 'locked'>, string> = {
  active: 'bg-primary border-primary',
  inactive: 'bg-transparent border-text-muted',
};

const PRIORITY_LABEL: Record<Exclude<PriorityLevel, 'none'>, string> = {
  boost: 'Boosted priority',
  exclusive: 'Exclusive priority',
};

// Contract §6. `config.auto_rebuild.enabled` is persisted intent; the live
// watcher starts from the separate `prep_index_auto_rebuild` flag
// (useTraceSystem.ts -> useProjectManager.ts). This glyph may report that
// auto-build is configured and nothing more.
const AUTO_BUILD_LABEL = 'Auto-build configured';

// Must not contain the word "priority": the tests assert the absence of a
// /priority/i indicator on rows whose own level is none, and the row's old
// tooltip ('Queued — another project has exclusive priority') would collide.
const QUEUED_LABEL = 'Queued behind an exclusive project';

/**
 * The passive half of the project row: what is true about a project, with no
 * way to change any of it. It takes no callbacks and renders no focusable
 * element. Every control the row used to carry now lives in the operations
 * panel.
 *
 * The strip reads left to right as *how this project is configured* — activity,
 * auto-build, priority, whether something else is holding it back — then a
 * hairline, then *what it is doing right now*.
 */
export function ProjectRowIndicators({
  project,
  isPro,
  deprioritized = false,
  collapsed = false,
  className,
}: ProjectRowIndicatorsProps) {
  // The same coercion the row applies, not a second rule: a project archived on
  // Free keeps activity_status 'locked' after an upgrade, and the row already
  // draws it un-scrimmed and selectable. The strip must agree with the row it
  // sits in. Anchor in ProjectList.tsx:
  //   const status = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;
  const rawActivity = project.activity_status ?? 'active';
  const activity: ActivityStatus =
    isPro && rawActivity === 'locked' ? 'inactive' : rawActivity;

  // Mirrors the row's own fallback exactly, so removing the star button in
  // Task 9 loses no row that only carries the legacy flag. Anchor:
  //   project.priority_level ?? (project.is_starred ? 'boost' : 'none')
  const priority: PriorityLevel =
    project.priority_level ?? (project.is_starred ? 'boost' : 'none');

  const autoBuild = project.auto_rebuild_enabled ?? false;

  // Contract §5: knowledge, not selection. projectStatuses is a never-cleared
  // per-id accumulator and buildingProjects is a live per-id set, so a status
  // that is known is truthful for any row, selected or not.
  const statusKnown = project.status_known ?? false;

  // Today's exact gate, preserved so the inversion is behaviour-neutral. The
  // scheduler actually holds every other project with an active stage, not only
  // the 'none' ones; widening this is a recorded decision, not a refactor.
  const queued = deprioritized && priority === 'none';

  return (
    <div
      className={cn(
        'flex items-center shrink-0',
        // The collapsed rail is w-16 (Sidebar.tsx); five 12px glyphs in a row
        // do not fit, so they wrap two-up instead of overflowing.
        collapsed ? 'flex-wrap justify-center gap-1' : 'gap-1.5',
        className,
      )}
    >
      {activity === 'locked' ? (
        <Lock
          role="img"
          aria-label={ACTIVITY_LABEL.locked}
          // text-muted, not text-subtle: 4.70 vs 2.71 on the light ground.
          className="w-3 h-3 text-text-muted shrink-0"
        />
      ) : (
        <span
          role="img"
          aria-label={ACTIVITY_LABEL[activity]}
          className={cn(STATUS_DOT_BASE, ACTIVITY_TONE[activity])}
        />
      )}

      {autoBuild && (
        <RefreshCw
          role="img"
          aria-label={AUTO_BUILD_LABEL}
          className="w-3 h-3 text-text-muted shrink-0"
        />
      )}

      {priority !== 'none' && (
        <Star
          role="img"
          aria-label={PRIORITY_LABEL[priority]}
          className={cn(
            'w-3 h-3 fill-primary text-primary shrink-0',
            // Contract §4's corrected form. --color-primary does not exist;
            // --primary holds a bare HSL triplet and must be wrapped at use.
            priority === 'exclusive' && 'drop-shadow-[0_0_4px_hsl(var(--primary))]',
          )}
        />
      )}

      {queued && (
        // Contract §5a names this mark: no opacity-60. The old row painted it
        // at .6 inside a button also at .6 — 1.63 light / 1.51 dark, the
        // faintest thing on the row by a wide margin — and this is the one
        // signal being preserved from the deleted star. Full strength measures
        // 3.78 / 3.88 on --surface and never drops below 3.25 on any ground.
        <CircleSlash
          role="img"
          aria-label={QUEUED_LABEL}
          className="w-3 h-3 text-error shrink-0"
        />
      )}

      {statusKnown && (
        <>
          {/* Two 10px circles that mean different things must not read as one
              control. bg-border is 1.33:1 on white — a rule nobody can see
              separates nothing — so the hairline is bg-text-muted at 4.70. In
              the wrapped rail a horizontal rule points the wrong way, so it is
              dropped rather than rotated. */}
          {!collapsed && (
            <span aria-hidden="true" className="inline-block w-px h-3 bg-text-muted shrink-0" />
          )}
          <StatusBadge status={project.status} variant="dot" />
        </>
      )}
    </div>
  );
}
```

Why each line is what it is — verified against the tree, not assumed:

- **The geometry is imported, never re-typed** (contract §2, CRITICAL fix 2).
  `STATUS_DOT_BASE` is the only source of `w-2.5 h-2.5 rounded-full border ring-1
  ring-surface shrink-0`; those tokens appear nowhere in this file, and the test
  iterates the constant rather than listing them. Task 3 moved the string once
  already (8px → 10px + ring) under §5a; a second copy here would have silently
  desynced the two dots the first time that happened.
- **`role` and `aria-label` reach the `<svg>`.** `createLucideIcon` spreads
  `...rest` onto the element *after* `defaultAttributes`
  (`node_modules/lucide-react/dist/cjs/lucide-react.js:25-45` — the props destructure at `:27`, `defaultAttributes` at `:32`, `...rest` at `:38`), and `LucideProps`
  extends `Partial<SVGProps<SVGSVGElement>>`
  (`node_modules/lucide-react/dist/lucide-react.d.ts:6-9`, via `ComponentAttributes`), so both typecheck and
  render. `defaultAttributes` sets no `aria-hidden`, so nothing has to be undone.
- **No `title` anywhere.** Frozen Task 3 dropped it from the status dot — a
  non-focusable element's tooltip is mouse-only and duplicates the accessible
  name — and two indicators one pixel apart cannot disagree about that. It is
  also a latent bug on the icons: `children` are appended into an unkeyed array
  (`lucide-react.js:41-42`), so a `<title>` child warns on every render.
- **`text-error`, never `text-destructive`** (contract §10).
  `src/prep/dashboard/tailwind.config.js` maps no `destructive` (its colour block
  block opens at `:47` and its last entry is `info`, hint `:47-120`; `error` is
  `:112-115`), and its content globs compile
  `../../../packages/ui/src/**`, so `text-destructive` is dead in the product even
  though Storybook renders it. `error` is mapped in both configs. `--destructive`
  is declared as `var(--error)` (`tokens/index.css`, anchor
  `--destructive: var(--error);`, hint `:200`), so the colour is identical.
- **`text-text-muted`, `bg-text-muted`, `border-text-muted`, `fill-primary`** are
  all mapped in both configs — both files carry the same
  `text: { DEFAULT, muted, subtle }` block (dashboard hint `:95-99`, ui hint
  `:131-135`), and Tailwind's `fill` scale defaults to `theme('colors')`.
  `fill-primary` is already in use in `ProjectList.tsx` today.
- **No `selected` prop, and no `activityStatus` prop.** Contract §2 lists the
  five props this interface has. `noUnusedParameters` is on
  (`packages/ui/tsconfig.json:16`), so an unused destructured prop kept "for
  later" is a hard build failure, not dead weight.
- **`cn` is `twMerge(clsx(…))`** (`src/lib/utils.ts`, anchor
  `return twMerge(clsx(inputs));`, hint `:9`). On the activity dot,
  `STATUS_DOT_BASE`'s `border` (a width) and the tone's `border-primary` /
  `border-text-muted` (a colour) are different merge groups, so both survive —
  the Step 0 command prints the exact merged strings the tests read.

Then create `packages/ui/scripts/check-indicator-contrast.mjs` — the §5a gate,
checked in so the numbers in this plan stay re-derivable rather than becoming
folklore. It is outside `src`, so `tsconfig.json`'s `"include": ["src"]` never
typechecks it and `vitest.config.ts`'s include glob never runs it:

```js
/**
 * WCAG 1.4.11 (non-text contrast, 3:1) gate for the project row's indicator strip.
 *
 *   node packages/ui/scripts/check-indicator-contrast.mjs
 *
 * Companion to check-dot-contrast.mjs, which gates StatusBadge's `dot` tone map.
 * That one measures raw Tailwind palette shades; this one measures the SEMANTIC
 * tokens ProjectRowIndicators paints with, read straight out of
 * src/tokens/index.css, so a token reshade fails here instead of silently
 * invalidating the table in the plan.
 *
 * Light is the app's default theme (src/prep/dashboard/src/App.tsx —
 * `(localStorage.getItem('prep_ui_mode') as 'light' | 'dark') ?? 'light'`), so
 * every mark is measured against BOTH themes. Grounds:
 *   - `--surface`        every dot: STATUS_DOT_BASE carries `ring-1 ring-surface`,
 *                        so the colour adjacent to a dot is --surface whatever the
 *                        row underneath is doing.
 *   - `--surface-raised` the selected row's ground; the lucide glyphs have no ring
 *   - `--background`     the locked row's ground after Task 1 (contract §4)
 *
 * Exits 1 on any mark below 3:1.
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const CSS = readFileSync(resolve(HERE, '../src/tokens/index.css'), 'utf-8');

const DARK_AT = CSS.indexOf('[data-theme="dark"] {');
if (DARK_AT < 0) throw new Error('no [data-theme="dark"] block in tokens/index.css');

/** Last light declaration wins (the file layers several :root blocks); first dark one. */
function token(name) {
  const re = new RegExp(`--${name}:\\s*(\\d+(?:\\.\\d+)?)\\s+(\\d+(?:\\.\\d+)?)%\\s+(\\d+(?:\\.\\d+)?)%`, 'g');
  const grab = (text, last) => {
    let m, hit = null;
    while ((m = re.exec(text)) !== null) { hit = m; if (!last) break; }
    re.lastIndex = 0;
    return hit;
  };
  const l = grab(CSS.slice(0, DARK_AT), true);
  const d = grab(CSS.slice(DARK_AT), false);
  if (!l || !d) throw new Error(`--${name} is not a bare HSL triplet in both themes`);
  return { light: hsl(+l[1], +l[2], +l[3]), dark: hsl(+d[1], +d[2], +d[3]) };
}

function hsl(h, s, l) {
  s /= 100; l /= 100;
  const k = (n) => (n + h / 30) % 12;
  const a = s * Math.min(l, 1 - l);
  const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
  return [f(0), f(8), f(4)].map((v) => Math.round(v * 255));
}
const srgb = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
const lum = ([r, g, b]) => 0.2126 * srgb(r) + 0.7152 * srgb(g) + 0.0722 * srgb(b);
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const hex = (c) => '#' + c.map((v) => v.toString(16).padStart(2, '0')).join('');
/** An `opacity-*` modifier or an alpha fill composites the mark toward its ground. */
const over = (c, g, a) => c.map((v, i) => Math.round(a * v + (1 - a) * g[i]));

const GROUNDS = ['surface', 'surface-raised', 'background'].map((n) => [n, token(n)]);

// Every mark the strip paints. `ring` marks carry ring-1 ring-surface, so they are
// measured on --surface only; the lucide glyphs sit on the bare row ground.
const MARKS = [
  { mark: 'activity dot / active',   token: 'primary',     ring: true },
  { mark: 'activity dot / inactive', token: 'text-muted',  ring: true },
  { mark: 'lock glyph',              token: 'text-muted' },
  { mark: 'auto-build glyph',        token: 'text-muted' },
  { mark: 'priority glyph',          token: 'primary' },
  { mark: 'queued glyph',            token: 'error' },
  { mark: 'group hairline',          token: 'text-muted' },
];

// Tones this task measured and rejected, plus the two composites the row applies
// today. Recorded so every rejection stays checkable rather than becoming a claim
// in a plan document nobody can re-run.
const REJECTED = [
  { mark: 'inactive dot / lock: border-text-subtle', token: 'text-subtle', alpha: 1 },
  { mark: 'queued glyph: text-error opacity-60',     token: 'error',       alpha: 0.6 },
  { mark: 'hairline: bg-border',                     token: 'border',      alpha: 1 },
  // What ProjectList.tsx ships TODAY: opacity-60 on the <button> AND opacity-60
  // on the <Star> inside it, so the red is composited twice (0.6 * 0.6 = 0.36).
  { mark: 'queued star as shipped (.6 x .6)',        token: 'error',       alpha: 0.36 },
  // T4-TODO-5: the row's LEFT group is wrapped in opacity-40 on a locked row, and
  // every tone on this strip collapses there. This is why hand-off #8 puts the
  // strip in the RIGHT-hand group.
  { mark: 'locked opacity-40: --text-muted',         token: 'text-muted',  alpha: 0.4 },
  { mark: 'locked opacity-40: --primary',            token: 'primary',     alpha: 0.4 },
  { mark: 'locked opacity-40: --error',              token: 'error',       alpha: 0.4 },
];

const f2 = (n) => n.toFixed(2);
let failed = 0;

for (const [gname, ground] of GROUNDS) {
  console.log(`\nground --${gname}: light ${hex(ground.light)}  dark ${hex(ground.dark)}`);
  for (const m of MARKS) {
    if (m.ring && gname !== 'surface') continue;
    const c = token(m.token);
    const rl = ratio(c.light, ground.light);
    const rd = ratio(c.dark, ground.dark);
    const bad = rl < 3 || rd < 3;
    if (bad) failed++;
    console.log(
      `  ${m.mark.padEnd(26)} --${m.token.padEnd(12)} light ${f2(rl)}  dark ${f2(rd)}  ${bad ? 'FAIL' : 'ok'}`,
    );
  }
}

console.log('\nrejected tones (must stay below 3:1 on --surface, or this table is stale):');
for (const r of REJECTED) {
  const c = token(r.token);
  const g = token('surface');
  const rl = ratio(over(c.light, g.light, r.alpha), g.light);
  const rd = ratio(over(c.dark, g.dark, r.alpha), g.dark);
  console.log(`  ${r.mark.padEnd(40)} light ${f2(rl)}  dark ${f2(rd)}`);
}

console.log(
  failed === 0
    ? '\nall marks clear WCAG 1.4.11 (3:1) in both themes'
    : `\n${failed} mark/ground combination(s) below 3:1`,
);
process.exit(failed === 0 ? 0 : 1);
```

Run it now, before the tests:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && node scripts/check-indicator-contrast.mjs; echo "exit=$?"
```

Expected — `exit=0`, and these exact numbers (they are the table above):

```
ground --surface: light #ffffff  dark #1d283a
  activity dot / active      --primary      light 5.17  dark 4.07  ok
  activity dot / inactive    --text-muted   light 4.70  dark 5.78  ok
  lock glyph                 --text-muted   light 4.70  dark 5.78  ok
  auto-build glyph           --text-muted   light 4.70  dark 5.78  ok
  priority glyph             --primary      light 5.17  dark 4.07  ok
  queued glyph               --error        light 3.78  dark 3.88  ok
  group hairline             --text-muted   light 4.70  dark 5.78  ok

ground --surface-raised: light #f3f5f6  dark #283548
  lock glyph                 --text-muted   light 4.30  dark 4.84  ok
  auto-build glyph           --text-muted   light 4.30  dark 4.84  ok
  priority glyph             --primary      light 4.73  dark 3.41  ok
  queued glyph               --error        light 3.46  dark 3.25  ok
  group hairline             --text-muted   light 4.30  dark 4.84  ok

ground --background: light #f9fafb  dark #0f1729
  lock glyph                 --text-muted   light 4.49  dark 6.97  ok
  auto-build glyph           --text-muted   light 4.49  dark 6.97  ok
  priority glyph             --primary      light 4.95  dark 4.91  ok
  queued glyph               --error        light 3.62  dark 4.68  ok
  group hairline             --text-muted   light 4.49  dark 6.97  ok

rejected tones (must stay below 3:1 on --surface, or this table is stale):
  inactive dot / lock: border-text-subtle  light 2.71  dark 3.16
  queued glyph: text-error opacity-60      light 2.30  dark 2.17
  hairline: bg-border                      light 1.33  dark 1.46
  queued star as shipped (.6 x .6)         light 1.63  dark 1.51
  locked opacity-40: --text-muted          light 1.69  dark 2.09
  locked opacity-40: --primary             light 1.81  dark 1.74
  locked opacity-40: --error               light 1.72  dark 1.59

all marks clear WCAG 1.4.11 (3:1) in both themes
```

That block is the script's literal stdout, reproduced against
`packages/ui/src/tokens/index.css` as it stands on the merge-base — where
`--primary` is `221 83% 53%` / `217 91% 60%`, `--text-muted` `215 16% 47%` /
`215 20% 65%`, `--error` `0 84% 60%` / `0 75% 60%`, and the three grounds are
`--surface` `0 0% 100%` / `217 33% 17%`, `--surface-raised` `210 15% 96%` /
`215 28% 22%`, `--background` `210 20% 98%` / `222 47% 11%`. Tasks 1, 2 and 3
touch none of those declarations, so if your run prints different numbers,
something reshaded a token and the table above is the thing that is wrong.

If any line reads `FAIL`, a token moved under the plan: re-measure and change the
tone, never the threshold. The four `text-subtle` / `border` / `opacity` rows at
the bottom are the *rejected* set and must stay **below** 3:1 — if one of them
rises above it, this task's reasoning for replacing it has expired and the
replacement should be reconsidered rather than kept out of habit.

---

- [ ] **Step 4: Run it and watch it pass**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectRowIndicators.test.tsx 2>&1 | tail -3
```

Expected — **+27 tests in this file**, all green:

```
 Test Files  1 passed (1)
      Tests  27 passed (27)
```

---

- [ ] **Step 5: Write the failing test for the export surface**

This is the guard for the two CRITICAL findings that would otherwise surface as a
broken Task 8: the navigation line in `packages/ui/src/index.ts` is an **explicit
named re-export list**, not `export * from './components/navigation'` — the only
wildcards in that file are `./components/settings` and `./api`. A component
missing from those two lines is invisible to `@prep/ui`, which
`src/prep/dashboard/tsconfig.json` aliases straight to
`packages/ui/src/index.ts`.

Create `packages/ui/src/components/navigation/__tests__/navigationExports.test.ts`:

```ts
/**
 * Task 4 guard — the navigation export surface (contract §3).
 *
 * The two `from './components/navigation';` lines in packages/ui/src/index.ts are
 * one replacement owned by this task and re-edited by nobody, so every symbol
 * Tasks 6, 7 and 8 need has to be named there now. Two halves:
 *
 *   1. A real import through the navigation sub-barrel, which proves the modules
 *      resolve and the values exist at runtime.
 *   2. A source read of the root barrel, which proves those same names reach
 *      `@prep/ui`. It is a source read rather than an import because importing
 *      `src/index.ts` pulls the entire package — @xyflow, @tremor,
 *      react-grid-layout, react-syntax-highlighter — into a test that is asking
 *      a question about two lines of text. It is also matched on text, not on
 *      line number, so it survives any drift above it.
 *
 * vitest.config.ts sets `globals: false`, so describe/it/expect are imported.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import * as navigation from '../index';

/** `__dirname` here is …/src/components/navigation/__tests__. */
const ROOT_BARREL = readFileSync(
  resolve(__dirname, '..', '..', '..', 'index.ts'),
  'utf-8',
);

/** `^export {` does not match `export type {`, so the two lines stay separate. */
function exportedNames(pattern: RegExp): string[] {
  const body = pattern.exec(ROOT_BARREL)?.[1];
  if (body === undefined) return [];
  return body.split(',').map((n) => n.trim()).filter(Boolean);
}

const VALUE_EXPORTS = exportedNames(
  /^export \{([^}]*)\} from '\.\/components\/navigation';$/m,
);
const TYPE_EXPORTS = exportedNames(
  /^export type \{([^}]*)\} from '\.\/components\/navigation';$/m,
);

describe('navigation sub-barrel', () => {
  it('resolves ProjectRowIndicators', () => {
    expect(typeof navigation.ProjectRowIndicators).toBe('function');
  });

  it('resolves both operations-panel components', () => {
    expect(typeof navigation.ProjectOperationsPanel).toBe('function');
    expect(typeof navigation.ProjectOperationsSections).toBe('function');
  });

  it('pins the panel element id contract §2 names', () => {
    expect(navigation.PROJECT_OPERATIONS_PANEL_ID).toBe('project-operations-panel');
  });
});

describe('root package barrel (src/index.ts)', () => {
  it('names every new navigation value on one export line', () => {
    for (const name of [
      'Sidebar',
      'ProjectList',
      'ProjectTabs',
      'AppShell',
      'SidebarAIGateway',
      'SidebarPipelineQueue',
      'ProjectRowIndicators',
      'ProjectOperationsPanel',
      'PROJECT_OPERATIONS_PANEL_ID',
      'ProjectOperationsSections',
    ]) {
      expect(VALUE_EXPORTS).toContain(name);
    }
  });

  it('names every new navigation type on one export line', () => {
    for (const name of [
      'ProjectListProps',
      'ProjectRowIndicatorsProps',
      'ProjectOperationsPanelProps',
      'ProjectOperationsSectionsProps',
    ]) {
      expect(TYPE_EXPORTS).toContain(name);
    }
  });

  it('does not re-export PriorityLevel from the navigation line', () => {
    // It already leaves src/index.ts from the types block near the top. A
    // second export of the same name is a duplicate-identifier compile error.
    expect(VALUE_EXPORTS).not.toContain('PriorityLevel');
    expect(TYPE_EXPORTS).not.toContain('PriorityLevel');
  });
});
```

---

- [ ] **Step 6: Run it and watch it fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/navigationExports.test.ts 2>&1 | tail -5
```

Expected — this file **does** collect (`../index` exists), so the failures are
assertions, **5 of 6 red**:

```
 Test Files  1 failed (1)
      Tests  5 failed | 1 passed (6)
```

The one that passes today is `does not re-export PriorityLevel from the
navigation line` — vacuously, since neither list contains it. The other five fail
because the sub-barrel exports none of the three new symbols and the root barrel
still carries only the six names it shipped with.

Do not run `tsc` between this step and Step 7: `navigation.ProjectRowIndicators`
on a namespace import of a module that does not export it is `TS2339`, so the
typecheck is legitimately red until Step 7 lands. Vitest does not typecheck, which
is why the red here is five clean assertion failures rather than a build error.

---

- [ ] **Step 7: Create the two interface pins and replace both barrel lines**

Create `packages/ui/src/components/navigation/ProjectOperationsPanel.tsx`:

```tsx
import type { ReactNode } from 'react';
import type { ProjectSummary } from '../../types';

/**
 * The `id` on the panel's `<aside>`. Exported so tests and deep links can
 * address it. It is deliberately not used as an `aria-controls` target: the
 * panel unmounts when closed, so the IDREF would dangle for the whole closed
 * state and fail an accessibility audit. The trigger carries `aria-expanded`
 * and nothing else.
 */
export const PROJECT_OPERATIONS_PANEL_ID = 'project-operations-panel';

export interface ProjectOperationsPanelProps {
  /** Whether the panel is open. When false it renders nothing at all. */
  open: boolean;
  /** The project whose operations the panel holds. */
  project: ProjectSummary;
  /** Called when the user dismisses the panel. */
  onClose(): void;
  className?: string;
  /** The panel's contents. The shell declares only what it reads. */
  children?: ReactNode;
}

/**
 * ProjectOperationsPanel — the shell.
 *
 * INTERFACE PIN. Contract §3 makes Task 4 the single editor of the two
 * navigation lines in packages/ui/src/index.ts and requires every new
 * navigation symbol to be named there in one replacement, so this module has to
 * exist by the end of Task 4 for that line to resolve. Its behaviour — the
 * open/closed treatment, the Escape effect (contract §8), focus movement,
 * w-[22rem], z-[45] — is Task 6's, written test-first against this stub.
 * Rendering nothing is what makes Task 6's first test go red for the right
 * reason.
 */
export function ProjectOperationsPanel(_props: ProjectOperationsPanelProps) {
  return null;
}
```

Create `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx`:

```tsx
import type { PriorityLevel, ProjectSummary } from '../../types';

export interface ProjectOperationsSectionsProps {
  /** The project these controls act on. */
  project: ProjectSummary;
  /** The account tier. Free and paid tiers offer different lifecycle controls. */
  isPro: boolean;
  onSetActive(active: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  /** Rendered only on the Free tier; on paid tiers archiving is a one-way trip. */
  onArchive(): void;
  onUnarchive(): void;
  /** `purge` is true on the Free tier, matching what the row does today. */
  onDelete(purge: boolean): void;
  onLaunchArcheologyPreflight?(): void;
}

/**
 * ProjectOperationsSections — the controls the row gives up.
 *
 * INTERFACE PIN, for the same reason as the shell beside it: contract §3
 * requires this name to appear in Task 4's single replacement of the navigation
 * lines in packages/ui/src/index.ts, so the module must exist. The sections
 * themselves are Task 7's, written test-first against this stub.
 *
 * Note what is absent and stays absent: there is no auto-build callback.
 * Auto-build is reported here, never edited — the backend refuses that key for
 * reverse-engineer projects, and a second unguarded editor would produce a 400
 * this panel could not explain.
 */
export function ProjectOperationsSections(_props: ProjectOperationsSectionsProps) {
  return null;
}
```

`noUnusedParameters` exempts identifiers that begin with `_`, which is why both
stubs take `_props` whole rather than destructuring.

Append three lines to `packages/ui/src/components/navigation/index.ts` (6 lines
today, 9 after) — anchor on the last line it carries,
`export { SidebarPipelineQueue, type SidebarPipelineQueueProps, type QueueItem } from './SidebarPipelineQueue';`,
and add below it:

```ts
export { ProjectRowIndicators, type ProjectRowIndicatorsProps } from './ProjectRowIndicators';
export { ProjectOperationsPanel, PROJECT_OPERATIONS_PANEL_ID, type ProjectOperationsPanelProps } from './ProjectOperationsPanel';
export { ProjectOperationsSections, type ProjectOperationsSectionsProps } from './ProjectOperationsPanel.sections';
```

Then replace the two navigation lines in `packages/ui/src/index.ts` — **both
lines, together, once.** They are the hint `:131-132`, but **find them by the
text below, not by the number.** Anchor (they sit directly under the
`// Components - Navigation` comment, and they are the only two lines in the file
ending in `from './components/navigation';`):

```ts
export { Sidebar, ProjectList, ProjectTabs, AppShell, SidebarAIGateway, SidebarPipelineQueue } from './components/navigation';
export type { SidebarProps, ProjectListProps, ProjectTabsProps, ProjectTab, AppShellProps, SidebarAIGatewayProps, SidebarPipelineQueueProps, QueueItem } from './components/navigation';
```

Replace with:

```ts
export { Sidebar, ProjectList, ProjectTabs, AppShell, SidebarAIGateway, SidebarPipelineQueue, ProjectRowIndicators, ProjectOperationsPanel, PROJECT_OPERATIONS_PANEL_ID, ProjectOperationsSections } from './components/navigation';
export type { SidebarProps, ProjectListProps, ProjectTabsProps, ProjectTab, AppShellProps, SidebarAIGatewayProps, SidebarPipelineQueueProps, QueueItem, ProjectRowIndicatorsProps, ProjectOperationsPanelProps, ProjectOperationsSectionsProps } from './components/navigation';
```

Both lines keep the `// Components - Navigation` comment above them. Do **not**
add `PriorityLevel` here — it already leaves this file from the types block near
the top (hint `:17`), and a second export of the same name is a
duplicate-identifier error. Do not touch `packages/ui/src/components/index.ts`,
which is a separate, older barrel exporting four navigation components by direct
path and is not what `@prep/ui` resolves to.

**This is the only edit to these two lines in the whole plan.** Tasks 6, 7, 8, 9,
10, 11 and 12 must not re-edit them (contract §3), and none of them needs to: the
names are all here already.

---

- [ ] **Step 8: Run it and watch it pass**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/navigationExports.test.ts 2>&1 | tail -3
```

Expected — **+6 tests in this file**, all green:

```
 Test Files  1 passed (1)
      Tests  6 passed (6)
```

---

- [ ] **Step 9: Verify against the Step 0 baselines**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected: exactly **+2 test files and +33 tests** over the reading you wrote down
in Step 0, and **zero failures**.
`src/components/navigation/__tests__/ProjectRowIndicators.test.tsx (27 tests)`
and `src/components/navigation/__tests__/navigationExports.test.ts (6 tests)`
both appear in the file list. Any other movement is a regression this task
caused — in particular, frozen Task 3's `StatusBadge.test.tsx` must still report
**19 passing**. This task is its first real consumer, and two of its assertions
are now load-bearing in a way they were not before:

- the `ACTIVITY_TONES` non-collision test. This task changed the *inactive*
  activity tone from `bg-transparent border-text-subtle` to
  `bg-transparent border-text-muted` because the former measures 2.71:1 on the
  light ground. That test is a negative assertion — no build-status tone may
  contain every token of an activity tone — and no status tone contains
  `bg-transparent`, so it stays green under either string. **If it is red, the
  change was applied to the wrong file.** Do **not** "fix" Task 3's
  `ACTIVITY_TONES` array to match: that file is frozen and belongs to Task 3
  under contract §3, and editing it here would put two tasks in one file for a
  cosmetic reason. The staleness is filed as **T4-TODO-6**.
- the geometry export test, which pins the exact `STATUS_DOT_BASE` string this
  task imports rather than re-types.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1, unchanged: `exit=0`, no output. This is the gate that
catches the three things vitest cannot:

1. A `noUnusedLocals` / `noUnusedParameters` orphan
   (`packages/ui/tsconfig.json:15-16`) — the two stubs take `_props` for exactly
   this reason.
2. A name in the barrel that the sub-barrel does not export → `TS2305`. The
   source-read guard in Step 5 proves the *text* is right; only `tsc` proves it
   *resolves*.
3. A narrowing mistake in `ACTIVITY_TONE[activity]` or `PRIORITY_LABEL[priority]`.
   Both maps are keyed on `Exclude<…>` unions on purpose: the `activity === 'locked'`
   ternary and the `priority !== 'none'` guard are what narrow the index, so
   deleting either branch is a type error rather than a runtime `undefined`
   className.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep "error TS" | sort
```

Expected — contract §1's baseline, **exactly six lines, unchanged**:

```
src/hooks/useEnrichment.ts(110,...): error TS2322: ...
src/hooks/useEnrichment.ts(111,...): error TS2322: ...
src/hooks/useEnrichment.ts(285,...): error TS2322: ...
src/hooks/useEnrichment.ts(286,...): error TS2322: ...
src/hooks/useEnrichment.ts(657,...): error TS2322: ...
src/hooks/useEnrichment.ts(658,...): error TS2322: ...
```

This is worth running even though no file under `src/prep/dashboard` is touched:
the `"@prep/ui": ["../../../packages/ui/src/index.ts"]` alias puts that file
inside the dashboard's program, and the barrel this task rewrites is that exact
file. A seventh line, or any error outside `useEnrichment.ts`, means a new export
does not resolve.

Finally, re-run the §5a gate so the commit carries a green one:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && node scripts/check-indicator-contrast.mjs > /dev/null; echo "exit=$?"
```

Expected: `exit=0`.

---

- [ ] **Step 10: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/components/navigation/ProjectRowIndicators.tsx \
        packages/ui/src/components/navigation/ProjectOperationsPanel.tsx \
        packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx \
        packages/ui/src/components/navigation/__tests__/ProjectRowIndicators.test.tsx \
        packages/ui/src/components/navigation/__tests__/navigationExports.test.ts \
        packages/ui/src/components/navigation/index.ts \
        packages/ui/src/index.ts \
        packages/ui/scripts/check-indicator-contrast.mjs
git commit -m "feat(ui): ProjectRowIndicators, the passive half of the project row

Activity, auto-build and priority read from fields the list endpoint already
returns for every project. The strip takes no callbacks and renders no focusable
element; every control the row is about to lose reappears in the operations
panel instead.

Activity runs the row's own rule rather than a second one. A project archived on
Free keeps activity_status 'locked' after an upgrade, and the row shows it as
inactive; passing isPro in means the strip cannot end up announcing 'Locked'
three inches from a row drawn un-scrimmed and selectable.

Build status is gated on status_known, not on selection. projectStatuses is a
never-cleared per-id accumulator and buildingProjects is a live per-id set, so a
project that is building stays truthful after the user switches away - which is
the one signal the directive actually asked the row to keep. Gating on selection
would have hidden it, and would also have printed 'Pending' on the selected row
for the ~6s hydration retry window after every switch. A brand-new project that
has never been selected therefore shows exactly one mark, its activity dot, and
nothing that pretends to know about an index nobody has looked at.

The auto-build glyph says 'configured', never 'armed': auto_rebuild.enabled is
persisted intent and starts no watcher on its own.

The queued-behind-exclusive signal the row carried as a red outline star is kept
under its existing gate, as a non-interactive glyph, with a label that omits the
word 'priority' so it cannot be confused with the row's own level.

Every mark is measured, both themes, against the ground it actually sits on, and
scripts/check-indicator-contrast.mjs re-derives the numbers from tokens/index.css
so a reshade fails a gate instead of a review. Three tones from the draft did not
survive that: the queued glyph's opacity-60 (2.30 light / 2.17 dark - the
faintest mark on the row, on the one signal being preserved), --text-subtle on
the inactive dot and the padlock (2.71 light), and --border on the group hairline
(1.33 light, a separator nobody could see). They are now text-error at full
strength (3.78 / 3.88) and --text-muted (4.70 / 5.78). The active dot keeps
bg-primary border-primary at 5.17 / 4.07, which is also the tone StatusBadge's
map is forbidden to collide with.

The activity dot imports STATUS_DOT_BASE from StatusBadge rather than re-typing
the geometry, so the two dots cannot drift apart the next time that string moves.

Also replaces the two navigation lines in packages/ui/src/index.ts once, with
every new navigation symbol at once. That file is an explicit named re-export
list, not a wildcard, so a component missing from those two lines is invisible to
@prep/ui and to the dashboard's tsconfig alias. ProjectOperationsPanel and
ProjectOperationsSections land here as interface pins - the declared props, the
panel id, an empty render - so the barrel line resolves now and the panel tasks
implement behaviour into files that already have the right signatures.

+27 tests in ProjectRowIndicators.test.tsx: the Pro/Free lock rule in both
directions, the cold state of a brand-new project, the configured-not-armed
wording, the priority vocabulary including the legacy is_starred fallback, the
queued gate, status gated on knowledge, the collapsed rail, and the contract
pins - no interactive element, no opacity modifier on any mark, the measured
tone strings, and the imported geometry. Two of them read the component's own
source rather than its output, because a hand-typed copy of STATUS_DOT_BASE and
an opacity modifier on a branch no fixture exercises both render green.
+6 tests in navigationExports.test.ts: the sub-barrel resolves all three new
symbols, the panel id is the string the contract names, and the root barrel's two
navigation lines carry every new value and type without duplicating PriorityLevel."
```

---

### Hand-offs this task creates

Each of these is a compile error or a red test if the later task ignores it.
**Numbering is load-bearing** — Tasks 6, 9, 10 and 12 cite these by number; #8 and
#9 are new and cited by nobody yet.

1. **Task 9 — the call site.** `ProjectRowIndicatorsProps` has **no `selected`**
   and **no `activityStatus`**; it requires `isPro`. Render it as a **sibling of
   the row's name control**, in the right-hand group:
   ```tsx
   <ProjectRowIndicators
     project={project}
     isPro={isPro}
     deprioritized={deprioritized}
   />
   ```
   `isPro` is already a `ProjectListItemProps` field (anchor: `isPro: boolean;`
   inside `export interface ProjectListItemProps {`, hint `:31`) and is already
   threaded into `<ProjectListItem … isPro={isPro}` (hint `:266`); do not remove
   it in the unused-prop sweep.
2. **Task 9 — keep the exclusive plumbing.** The queued glyph is fed from the
   derivation the row already computes. `ProjectListProps.exclusiveProjectId`
   (anchor: `exclusiveProjectId?: string | null;` on **`ProjectListProps`**, hint
   `:21`) stays; the per-row derivation, anchored on
   `isDeprioritized={!!exclusiveProjectId && exclusiveProjectId !== project.id}`
   (hint `:275` pre-Task-1, **`:286`** post-Task-1), stays; and the
   `exclusiveProjectId` memo in `App.tsx` plus the pass into `<ProjectList>` stay.
   Rename the item-level prop `isDeprioritized` → `deprioritized` (contract §2
   spells the attribute name), and delete only `onToggleStar`, `onCyclePriority`
   and the star `<button>` — the block opening
   `{(onCyclePriority || onToggleStar) && (() => {` (hint `:145-193` pre-Task-1,
   **`:156-204`** post-Task-1).
3. **Task 9 — one padlock, not two.** A locked row would otherwise render the
   scrim's inner `<Lock>` badge *and* this strip's lock glyph. Contract §7 keeps
   the strip's and drops the scrim's inner badge. Anchor on the three lines
   ```tsx
   <div className="bg-surface p-1.5 rounded-full shadow-sm border border-border text-text-muted">
     <Lock className="w-4 h-4" />
   </div>
   ```
   (hint `:138-140` pre-Task-1, **`:149-151`** post-Task-1; note Task 1's ledger
   lists the enclosing overlay `<div>` as moving `:137`→`:148` while also listing
   "padlock badge `:138`" as unmoved — those cannot both be true, which is exactly
   why this hand-off is anchored on the text). Keep the scrim `<div>` itself: Task
   1 already stripped its fill and left it as the padlock's positioning host, and
   it is `z-0` beneath `relative z-10` content.
4. **Tasks 9 and 10 — the structural accessibility guard.** Contract §9: the row
   stops being a `<div role="button" tabIndex={0} onKeyDown>` containing buttons;
   its name becomes a real `<button>`; **never** `aria-label={project.name}` on
   the wrapper. Testing Library models neither presentational children nor
   container-`aria-label` precedence, so `getByRole('img', { name })` will pass
   green against an accessibility tree that contains nothing. The assertions that
   actually catch it are structural and belong in Task 9's row test:
   ```tsx
   expect(screen.getByRole('img', { name: 'Active' }).closest('[role="button"]')).toBeNull();
   expect(document.querySelector('[role="button"][aria-label]')).toBeNull();
   ```
5. **Task 10 — the collapsed rail.** Pass `collapsed` through so the strip wraps
   rather than overflowing the `w-16` sidebar (`Sidebar.tsx`, anchor
   `collapsed ? 'w-16' : 'transition-[width] duration-0',`). Contract §9 also
   requires the collapsed row to keep an abbreviated visible label plus
   `title={project.name}`; the strip supplies no identity of its own. Note the
   hairline it drops when collapsed is now `bg-text-muted`, not `bg-border`.
6. **Tasks 6 and 7 — the two modules already exist.** Their **Files:** blocks say
   *Modify*, not *Create*. Both currently declare the contract §2 props and
   `return null`. Task 6 implements the shell inside
   `ProjectOperationsPanel.tsx` (the `if (!open) return null` guard, the `<aside
   id={PROJECT_OPERATIONS_PANEL_ID}>` with
   `aria-label={`Operations for ${project.name}`}`, `w-[22rem] max-w-full`,
   `z-[45]`, and contract §8's Escape effect verbatim); Task 7 implements the
   sections inside `ProjectOperationsPanel.sections.tsx`. Neither may add,
   rename or remove a prop on those interfaces, and **neither touches
   `packages/ui/src/index.ts`** — every symbol they need is exported already, and
   `navigationExports.test.ts` will go red if either list is edited.
7. **Task 12 — Storybook.** `ProjectRowIndicators.stories.tsx` must either be
   added to `internalStoryFilter` in `packages/ui/.storybook/main.ts` (anchor:
   `const internalStoryFilter =`, hint `:22`, the regex body on `:23`)
   or be clean for publication, and that task's verification must also run
   `STORYBOOK_PUBLIC=true npx storybook build`. This component's prop JSDoc is
   already written to be publishable — no source paths, no review history — so
   the remaining risk is the stories' own mock data. Story names to use:
   `AutoBuildConfigured` (**not** `AutoBuildArmed` — contract §6),
   `LockedOnFree`, `LockedNormalisedOnPro` (`activity_status: 'locked'` with
   `isPro`), `QueuedBehindExclusive`, `BuildingUnselected`, `StatusUnknown`, and
   `CollapsedRail`.
8. **Task 9 — where the strip goes decides whether any of these ratios hold.**
   Put it in the row's **right-hand group** (anchor: the
   `<div className="flex items-center gap-1">` that today holds the `Toggle` and
   the delete `<button>`), never inside the left group, which is wrapped in
   `cn("flex items-center gap-1.5 min-w-0", isLocked && "opacity-40")`. A locked
   row would composite the whole strip at 0.4, and every measured tone collapses
   there: `--text-muted` 1.69 / 2.09, `--primary` 1.81 / 1.74, `--error` 1.72 /
   1.59. The padlock is the mark a locked row most needs to be able to read. See
   **T4-TODO-5** for the pre-existing half of this that the plan does not fix.
9. **Task 12 — review both themes, light first.** Contract §5a's acceptance test
   is legibility in **both** themes and light is the default. The stories must be
   flipped in Storybook's Mode switcher, and at least one of them must place the
   strip on `bg-surface-raised` (the selected row) as well as `bg-surface`, which
   is where the secondary-ground column of this task's table applies. The numbers
   to hold it to are in the contrast section above; `node
   packages/ui/scripts/check-indicator-contrast.mjs` prints them.

---

## Task 5: An `overlay` slot on `AppShell`, anchored to the content region

`AppShell` is a **public component of an independently consumable library**, so the
slot has to be correct for consumers that pass `tabs` — not merely for the one
consumer that does not.

Today the main-area div is `flex-1 flex flex-col min-w-0 relative bg-background`
(`AppShell.tsx:35`) and its **first** child is the tab strip
(`<div className="flex-shrink-0">{tabs}</div>`, `:37-39`), followed by `<main>`
(`:42-44`). An absolutely positioned child with `inset-y-0` resolves against that
div's padding box — i.e. from the **top of the tab strip**. Contract §8 gives the
panel `absolute inset-y-0 left-0 z-[45]` and states the rule this task has to make
true: the overlay "must **not** cover `AppShell`'s `tabs` slot — position it below
the tabs row, not at `top: 0` of the main area." Parenting `{overlay}` directly to
the main area would violate that, silently occluding the left 352px of any
consumer's tab strip. `AppShell.stories.tsx:45-52` and `:95-101` already pass a
real `ProjectTabs` into that slot, so the broken composition would be live in the
library's own spec home.

The dashboard would never have shown it. `src/prep/dashboard/src/App.tsx:1213`
renders `<AppShell sidebar={…}>` with **no `tabs` prop**, and so does
`packages/ui/src/stories/dashboard/FullDashboard.stories.tsx:1417`. "Run the app
and look at it" cannot catch this defect; only a structural test can.

**The fix:** wrap `<main>` and `{overlay}` in their own `relative` content-region
div. The overlay then anchors to the content area — below the tab strip — and
`inset-y-0` means what contract §8 assumes it means.

**Blast radius of the extra positioning context.** The outer main-area div keeps
its `relative` (removing it is out of scope; unrelated descendants may resolve
against it). Any absolutely positioned descendant of `<main>` now resolves against
the content region instead of the main area — and those two boxes are *identical*
whenever `tabs` is absent, which is the case for both real compositions
(`App.tsx:1213`, `FullDashboard.stories.tsx:1417`). No shipped surface changes
behaviour.

**What this task consumes from the four frozen tasks before it:** nothing but the
directory. Task 1 created
`packages/ui/src/components/navigation/__tests__/` (for `ProjectList.tokens.test.ts`)
and Task 4 added two more files to it, so `mkdir` is unnecessary. This task reads no
symbol from Tasks 1-4 and writes none that they own.

**What this task does NOT do, by contract.** Contract §3 gives **every Storybook
story file to Task 12** and says in terms: "Tasks 3 and 5 add **no** stories." Audit
finding 2 asked Task 5 to add a `WithOverlay` story to
`packages/ui/src/stories/navigation/AppShell.stories.tsx` — the spec home for the
component whose whole modification is a new slot. That story is still needed (with
`tags: ['autodocs']` at `:12`, autodocs will list `overlay` in the ArgTypes table
with no example of where it sits relative to `tabs`, which is the one thing about it
that is easy to get wrong), but it is Task 12's to write. See the hand-off below.

**Hand-off to Task 12.** Add a `WithOverlay` story to
`packages/ui/src/stories/navigation/AppShell.stories.tsx` — appended after
`CollapsedSidebar`, which ends the file at `:109`. It must pass **both** `tabs` and
`overlay`, with the overlay carrying Task 6's exact positioning classes
(`absolute inset-y-0 left-0 z-[45] w-[22rem] max-w-full`), so the story *is* the
spec for the slot's vertical extent. Every identifier it needs is already imported
or defined at the top of that file — `AppShell` (`:2`), `Sidebar` (`:3`),
`ProjectList` (`:4`), `ProjectTabs` (`:5`), `mockProjects` (`:21`), `mockTabs`
(`:27`) — so it adds no imports and orphans none. The plan's File Structure table
row for `packages/ui/src/stories/navigation/*.stories.tsx` should read
"**Create + Modify**" rather than "Create", naming `AppShell.stories.tsx` as the
modified file.

**Hand-off to Task 6.** The panel's `absolute inset-y-0 left-0 z-[45] w-[22rem]
max-w-full` (contract §8) is correct **only** because of the content-region wrapper
this task adds. Do not move `{overlay}` back up a level, and do not change
`inset-y-0` to compensate for a tab strip that is no longer in the way.

**Files:**
- Modify: `packages/ui/src/components/navigation/AppShell.tsx`
- Create: `packages/ui/src/components/navigation/__tests__/AppShell.test.tsx`

No barrel edit. `packages/ui/src/components/navigation/index.ts:4` already
re-exports `AppShellProps`, and after Task 4's single replacement of
`packages/ui/src/index.ts:131-132` the root barrel re-exports it too — the new prop
reaches consumers with no export change. Contract §3 forbids this task from touching
either barrel, and it does not need to.

No story file. Contract §3, above.

- [ ] **Step 0: Record the baseline before touching anything**

```bash
cd packages/ui
npx vitest run 2>&1 | tail -4
npx tsc --noEmit -p tsconfig.json; echo "tsc exit=$?"
```

Write both results down. Contract §1's merge-base baseline is **23 files, 311 tests,
0 failures** and **`tsc` exit 0, clean**. Tasks 1, 3 and 4 have already landed test
files ahead of you, so your recorded numbers will be **higher than 311** — that is
expected and correct. The gate for this task is *your Step 0 recording plus this
task's delta*, never a literal total.

`tsconfig.json` has `noUnusedLocals` and `noUnusedParameters` on (`:16-17`), so a
stray import or an unused destructured parameter is a hard build failure. This task
adds one prop and uses it; it removes nothing and orphans nothing. Confirm that with
the `tsc` run in Step 5 rather than assuming it.

- [ ] **Step 1: Write the failing test**

`packages/ui/vitest.config.ts:14` sets `globals: false`, so `describe`/`it`/`expect`
must be imported explicitly and `cleanup` must be called by hand —
`@testing-library/react` only auto-registers `afterEach` when a global one exists.
The house pattern is `afterEach(cleanup)` at the top of the file
(`src/components/archeology/__tests__/SubsystemBlueprintsPanel.test.tsx:8-13`).

Create `packages/ui/src/components/navigation/__tests__/AppShell.test.tsx`:

```tsx
/**
 * AppShell overlay-slot tests.
 *
 * The structural tests are the point. happy-dom does no layout, so we cannot
 * assert pixels — but the defect this slot could have shipped is purely
 * structural: an `inset-y-0` overlay parented to the main-area div resolves
 * from the top of the TAB STRIP and occludes it (contract §8: the overlay must
 * not cover AppShell's tabs slot). So we assert the containing block instead —
 * the overlay's nearest positioned ancestor must not contain the tabs — and we
 * assert the overlay is a sibling of <main>, because inside <main> it would
 * scroll away with the canvas.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { AppShell } from '../AppShell';

afterEach(cleanup);

function renderShell(withTabs = false) {
  render(
    <AppShell
      sidebar={<nav data-testid="side">side</nav>}
      tabs={withTabs ? <div data-testid="tabs">tabs</div> : undefined}
      overlay={<div data-testid="ov">panel</div>}
    >
      <p>content</p>
    </AppShell>,
  );
}

describe('AppShell overlay slot', () => {
  it('renders the overlay when given one', () => {
    renderShell();
    expect(screen.getByTestId('ov')).toBeTruthy();
  });

  it('places the overlay inside the main area, not the sidebar', () => {
    renderShell();
    expect(screen.getByTestId('side').contains(screen.getByTestId('ov'))).toBe(false);
  });

  it('renders no overlay node when none is given', () => {
    render(<AppShell sidebar={<nav>side</nav>}><p>content</p></AppShell>);
    expect(screen.queryByTestId('ov')).toBeNull();
    expect(screen.getByRole('main').parentElement!.children.length).toBe(1);
  });

  it('is a sibling of <main>, not a child of it', () => {
    renderShell();
    const main = screen.getByRole('main');
    const overlay = screen.getByTestId('ov');
    expect(main.contains(overlay)).toBe(false);
    expect(overlay.parentElement).toBe(main.parentElement);
  });

  it('anchors to a positioning context that excludes the tabs strip', () => {
    renderShell(true);
    const overlay = screen.getByTestId('ov');
    let anchor: HTMLElement | null = overlay.parentElement;
    while (anchor && !anchor.classList.contains('relative')) anchor = anchor.parentElement;
    expect(anchor).not.toBeNull();
    expect(anchor!.contains(screen.getByTestId('tabs'))).toBe(false);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/AppShell.test.tsx
```

Expected: FAIL — `Test Files 1 failed (1)` · `Tests 5 failed (5)`, with exactly these
five reasons:

```
   × AppShell overlay slot > renders the overlay when given one
     → Unable to find an element by: [data-testid="ov"]
   × AppShell overlay slot > places the overlay inside the main area, not the sidebar
     → Unable to find an element by: [data-testid="ov"]
   × AppShell overlay slot > renders no overlay node when none is given
     → expected 2 to be 1 // Object.is equality
   × AppShell overlay slot > is a sibling of <main>, not a child of it
     → Unable to find an element by: [data-testid="ov"]
   × AppShell overlay slot > anchors to a positioning context that excludes the tabs strip
     → Unable to find an element by: [data-testid="ov"]
```

Four fail because `overlay` is not a prop on `AppShellProps`, so nothing renders it.
The third fails differently and deliberately: today `<main>`'s parent is the
main-area div, whose two element children are the tab wrapper and `<main>` — hence
`expected 2 to be 1`. That one assertion is what proves the content-region wrapper
exists after Step 3, not merely that a prop was added.

(`vitest` transpiles without typechecking, so the `overlay=` prop in the test does
not stop this run at a type error. `tsc` in Step 5 is where the type surface is
checked.)

- [ ] **Step 3: Add the slot and the content-region wrapper**

Replace the whole of `packages/ui/src/components/navigation/AppShell.tsx` with:

```tsx
import type { ReactNode } from 'react';
import { cn } from '../../lib/utils';

export interface AppShellProps {
  sidebar: ReactNode;
  tabs?: ReactNode;
  children: ReactNode;
  /**
   * Rendered as a sibling of `<main>` inside the **content region** — the box
   * below the tab strip, which is `relative` for exactly this purpose.
   *
   * An overlay positioned `absolute inset-y-0 left-0` therefore spans the
   * content area only: it starts at the sidebar's right edge at any sidebar
   * width (the sidebar is user-resizable 240-480px with its width in React
   * state, so no CSS offset can track it), and it stops short of the tab strip,
   * which stays visible and clickable.
   *
   * It is a sibling of `<main>`, not a child, so it does not scroll with the
   * canvas.
   */
  overlay?: ReactNode;
  className?: string;
}

/**
 * AppShell - Main application layout container
 *
 * Provides structure for:
 * - Sidebar (project list)
 * - Project tabs (top)
 * - Main content area
 * - Overlay (optional, anchored to the content area)
 *
 * Layout: [Sidebar] | [Tabs / (Content + Overlay)]
 */
export function AppShell({
  sidebar,
  tabs,
  children,
  overlay,
  className,
}: AppShellProps) {
  return (
    <div className={cn('flex h-screen bg-background text-text overflow-hidden', className)}>
      {/* Sidebar */}
      <div className="flex-shrink-0">
        {sidebar}
      </div>

      {/* Main area */}
      <div className="flex-1 flex flex-col min-w-0 relative bg-background">
        {/* Project tabs */}
        <div className="flex-shrink-0">
          {tabs}
        </div>

        {/*
          Content region. `relative` here — not on the main area above — is the
          positioning context for `overlay`, so an `inset-y-0` overlay spans the
          content only and never occludes the tab strip.
        */}
        <div className="flex-1 flex flex-col min-h-0 relative">
          {/* Content */}
          <main className="flex-1 overflow-auto p-6 scroll-smooth">
            {children}
          </main>

          {overlay}
        </div>
      </div>
    </div>
  );
}
```

Four things to notice, because each is deliberate:

1. **`<main>`'s className is byte-identical to before.** The wrapper is
   `flex flex-col`, so `flex-1` on `<main>` resolves against the wrapper exactly the
   way it used to resolve against the main area. Children that rely on `h-full`
   (`FullDashboard.stories.tsx:1449`, `<div className="h-full bg-background p-6
   overflow-auto">`) keep working, because they resolve against `<main>`, whose box
   is unchanged.
2. **`min-h-0` on the wrapper is required.** `<main>` escapes its own automatic
   minimum size because `overflow-auto` zeroes `min-height: auto`; the new wrapper
   has visible overflow and does not, so without `min-h-0` it would refuse to shrink
   below content height and `<main>`'s scrolling would stop working.
3. **The outer main-area div keeps its `relative`.** Removing it is out of scope and
   unrelated descendants may resolve against it.
4. **The JSDoc names the region.** Audit finding 1 objected that the prop's original
   doc ("Rendered inside the main area") read as if occluding the tabs were intended.
   The new text says which region it covers.

The sidebar claim in the JSDoc is verified: `Sidebar.tsx:35-36` defaults
`minWidth = 240` / `maxWidth = 480`, `:39-43` holds the width in `useState` (seeded
from `localStorage`), and `:127` is the drag handle. A static CSS `left` offset
cannot track that; anchoring to the content region's left edge can.

- [ ] **Step 4: Run test to verify it passes**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/AppShell.test.tsx
```

Expected: PASS — `Test Files 1 passed (1)` · `Tests 5 passed (5)`.

- [ ] **Step 5: Verify both gates against the Step 0 recording**

```bash
cd packages/ui
npx tsc --noEmit -p tsconfig.json; echo "tsc exit=$?"
npx vitest run 2>&1 | tail -4
cd ../../src/prep/dashboard
npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c "error TS"
```

Expected:

- **`tsc exit=0`** in `packages/ui` — identical to contract §1's baseline and to your
  Step 0 recording. Anything else is a regression introduced here; the likely cause
  is `noUnusedLocals`/`noUnusedParameters` on something added to the test file.
- **Test files = Step 0 + 1; tests = Step 0 + 5; failures 0.** State it as that
  delta, not as a literal — Tasks 1, 3 and 4 each added files ahead of you, so the
  absolute is whatever Step 0 said plus this task's `+1 file / +5 tests`. (On the
  untouched merge-base, contract §1's 23/311 becomes 24/316 — verified 2026-09-10 —
  but that is the *merge-base* arithmetic, not your gate.)
- **`6`** from the dashboard grep — contract §1's dashboard baseline, exactly six
  `TS2322` errors in `src/hooks/useEnrichment.ts` at 110, 111, 285, 286, 657, 658.
  This check is not ceremonial: `src/prep/dashboard/tsconfig.json:20-21` maps
  `"@prep/ui": ["../../../packages/ui/src/index.ts"]`, so the dashboard typechecks
  `packages/ui` **source**, and an `AppShellProps` change reaches it. Adding an
  optional prop cannot break `App.tsx:1213`; confirm rather than assume.

- [ ] **Step 6: Commit**

```bash
git add packages/ui/src/components/navigation/AppShell.tsx \
        packages/ui/src/components/navigation/__tests__/AppShell.test.tsx
git commit -m "feat(ui): AppShell overlay slot anchored to the content region

The overlay is a sibling of <main> inside a new relative content-region div,
not a child of the main area. An absolutely positioned overlay therefore starts
at the sidebar's right edge at any sidebar width -- the sidebar is resizable
240-480px and its width lives in React state -- and spans the content only,
leaving the tab strip visible and clickable.

Parenting it to the main area instead would let an inset-y-0 panel occlude the
left 352px of any consumer's tabs. The dashboard passes no tabs, so nothing in
the running app would have shown it; AppShell is a library component and both
of its story compositions with tabs would have been wrong.

Five structural tests pin the containing block: the overlay's nearest
positioned ancestor must not contain the tabs, and the overlay must be a
sibling of <main> rather than a child that scrolls with the canvas."
```

---

---

## Task 6: `ProjectOperationsPanel` shell

The shell only: the open/closed treatment, dismissal, Escape **precedence**,
focus in *and* focus back out, layering, width, and the stable id the panel is
addressed by. No controls — those are Task 7, and they arrive through
`children`.

**This task modifies a file that already exists.** Frozen Task 4 created
`packages/ui/src/components/navigation/ProjectOperationsPanel.tsx` as an
*interface pin*: contract §2's props, the exported id, and a body of
`return null`, so that Task 4's single replacement of
`packages/ui/src/index.ts:131-132` resolved. Task 4's hand-off #6 is explicit
that this task implements behaviour **into** that file and **may not add, rename
or remove a prop on the interface**, and that it **does not touch either
barrel** — every symbol is exported already, and Task 4's
`navigationExports.test.ts` goes red if the export lists are edited.

### Where this departs from the pass-3a draft of this task

| # | The draft had | The authority | Resolution |
|---|---|---|---|
| 1 | `aria-label={\`Project operations: ${project.name}\`}` | Contract §9: "Panel landmark: `aria-label={\`Operations for ${project.name}\`}`" | The contract's string, verbatim. The draft's wording came from audit finding 6, which the contract supersedes. The *reason* survives intact — the landmark names the project whose destructive controls it holds — only the words are pinned. |
| 2 | **Create** both files | Task 4 (frozen) created `ProjectOperationsPanel.tsx` | **Modify** the component, **create** only the test. The `__tests__/` directory also already exists (Task 1 created it; Tasks 4 and 5 added to it). No `mkdir`. |
| 3 | A fixture with `auto_rebuild_enabled: true`, and Task 2 named a hard prerequisite | The shell reads `project.name` and `project.path` and nothing else | The fixture uses only fields that exist on `ProjectSummary` before Task 2. This task now has **no dependency on Task 2 at all** — one fewer way for a sequencing mistake to look like a code defect. Task 2 is still frozen ahead of it; it simply is not load-bearing here. |
| 4 | "confirm Task 5 landed the overlay inside a `relative` wrapper … if it did not, fix Task 5 first" | Task 5 is **frozen and landed** with exactly that wrapper | Restated as a fact, not a conditional. Step 0 verifies it with a grep rather than asking the executor to re-litigate a frozen task. |
| 5 | Cross-task instructions written as if Tasks 7/8/11 were still unwritten | Contract §2 and §3 | Reduced to the two hand-offs this task genuinely creates. Contract §2 already forbids the five callbacks on this interface, so there is nothing for this task to negotiate. |

### D-5, amended: Escape is consumed by the topmost surface only

D-5 (plan `:94-99`) lists the dismissal triggers — the `×`, Escape, re-clicking
the trigger — and stops there. That is not a contract: it does not say what
happens when two surfaces both want the keystroke, and in this app they
routinely do. Contract §8 closes it, and this is the amendment the plan's
Decisions section should carry:

> **Escape is consumed by the topmost surface only.** While any dialog is on
> screen the panel ignores Escape entirely and lets that dialog have it. When
> the panel *does* act, it stops the event immediately, so a single press never
> closes a second surface behind it.

Every surface that can sit over this panel identifies itself with a dialog role,
so one query is a complete test — all four verified in the tree:

| Surface | Role | File:line |
|---|---|---|
| Archeology pre-flight (Task 11 launches it from inside this panel) | `role="dialog"` | `packages/ui/src/components/archeology/ArcheologyPreflightModal.tsx:121` |
| `ConfirmDialog` — Task 7's delete and archive confirmations (contract §8) | `role="alertdialog"` | `packages/ui/src/components/primitives/ConfirmDialog.tsx:85` |
| Settings overlay | `role="dialog"` | `src/prep/dashboard/src/components/settings/v2/SettingsOverlay.tsx:60` |
| `ModularDashboard` details drawer | `role="dialog"` | `packages/ui/src/components/layout/ModularDashboard.tsx:318` |

The panel renders `role="complementary"`, so it can never match its own guard.

**Why a DOM query rather than listener order or a suppression prop.** The panel
is already open when a modal mounts, so the panel's `document` listener is
registered *first* and runs *first*. Upgrading a modal's `stopPropagation()` to
`stopImmediatePropagation()` therefore cannot save the panel — a same-node
listener that has already run is not retroactively suppressed. A query evaluated
at event time is order-independent. A boolean `escapeSuppressed` prop would also
work, but it has to be threaded from `App.tsx` for every overlay anyone ever
launches, and it is wrong-by-default for the two overlays the panel did *not*
launch (the settings overlay, the details drawer). One query covers all four
rows with no wiring, which is why contract §8 pins it.

**Why `stopImmediatePropagation` on the way out.** `ConfirmDialog.tsx:55-57`
records the hazard in its own comment: a `window`-level Escape listener firing
on the same keystroke closes the parent surface too. `SettingsOverlay.tsx:43`
and `ModularDashboard.tsx:166` are both `window` listeners, and events dispatched
on `document` bubble to `window` — measured in this environment, not assumed
(see Step 1's note). `stopImmediatePropagation()` implies `stopPropagation()`,
so it covers the `window` listeners *and* any later same-node sibling, and it is
only ever reached once the guard has established that the panel is the topmost
surface.

**Why the listener is registered from a ref.** `App.tsx` will pass an inline
arrow (`onClose={() => setOpsProjectId(null)}`), so deps of `[open, onClose]`
would tear the listener down and re-register it on every render. Nothing in this
design depends on listener order — that is the whole point of the query — but a
listener that silently re-registers itself is exactly the kind of thing a later
change starts depending on. Contract §8 pins the final form: stable `onCloseRef`,
deps `[open]`.

### Findings disposition (`findings/task-6.md`, 13 findings)

| # | Finding | Disposition |
|---|---|---|
| 1, 7, 11, 13 *(focus)* | Focus is never returned to the trigger | **Fixed** — one defect reported four times. Capture-and-restore effect with an `isConnected` guard on the opener and an "activeElement is still `<body>`" guard on the restore, plus three tests driven by a stateful harness that actually flips `open`. Contract §9 requires exactly this. |
| 2, 3, 10 *(Escape stack)* | The panel's Escape listener has no stack discipline | **Fixed** by the dialog-role guard plus `stopImmediatePropagation()`, in contract §8's exact form, and by the D-5 amendment above. Finding 3's `escapeSuppressed` prop is **declined** — contract §2 fixes the prop list and §8 fixes the mechanism; see the rationale above. Finding 2's modal-side hardening is **declined as inert**: its own ordering note concedes the panel registers first. Finding 2's "Escape while typing the delete confirmation discards the panel" is **fixed structurally**: contract §8 requires `ConfirmDialog`, which renders `role="alertdialog"`, so the guard already covers it and no `onEscape` veto or lifted `confirming` state is needed. |
| 4 *(props)* | Five required callbacks the shell never reads | **Fixed by contract §2**, which declares the shell's props as `open / project / onClose / className / children` and puts the five on `ProjectOperationsSectionsProps` alone. Frozen Task 4 already pinned that interface; this task inherits it unchanged. The finding's larger ask — delete the sections file and merge the two components — is **declined**: contract §2 and §3 both name `ProjectOperationsPanel.sections.tsx` as a separate module with its own props, and Task 4 has already shipped and exported it. |
| 5 *(width)* | `w-[22rem]` clipped in a narrow main area | **Fixed** with `max-w-full` (contract §8) and a class assertion. The finding's instruction *not* to add `min-w-0`/`flex-1` to the header text column is honoured — it is `<div className="min-w-0">` with `truncate` on both lines, which already behaves at reduced width. The narrow-window by-hand check belongs to Final verification; recorded as a hand-off. |
| 6 *(landmark name)* | A fixed `aria-label` never names the project | **Adopted in substance, overridden in wording** by contract §9: the string is `Operations for ${project.name}`. This is safe where contract §9 forbids `aria-label` on the row: that prohibition is about `role="button"`, whose accessible name comes *from content*, so a label there silences every descendant indicator. A landmark's name never comes from content, so labelling it suppresses nothing. The heading gets no `id` and the aside no `aria-labelledby` — labelling the landmark *by* the heading would drop the word "Operations" from the rotor entry and leave a bare project name. |
| 8 *(overlay covers tabs)* | `inset-y-0` resolves against the tabs strip | **Already discharged by frozen Task 5**, which wrapped `<main>` and `{overlay}` in their own `relative` content-region div and pinned it with a structural test. Step 0 below verifies the wrapper is present rather than assuming it. No class on this panel could have changed its containing block. |
| 9 *(Storybook)* | Internal JSDoc renders in the public Controls panel | **Fixed for this task's half**: every JSDoc block in this file is free of `file:line` citations and design-review history, so it is safe in the bundle `build-storybook:public` publishes. The reasoning lives in this plan and in non-JSDoc `//` comments inside the function body, which Storybook does not render. Task 12 owns the other half. |
| 12 *(dangling `aria-controls`)* | The IDREF points at nothing while closed | **Fixed by contract §8**, which drops `aria-controls` from the trigger altogether — `aria-expanded` alone carries the state, and it is valid on its own. `PROJECT_OPERATIONS_PANEL_ID` is still exported and still set as the `<aside id>` for tests and deep links, so `if (!open) return null` stays and the closed panel mounts no children. The finding's alternative — keep the `<aside>` mounted and `hidden` — is **declined** for the reason the finding itself gives: it would mount `ProjectOperationsSections` and its state while the panel is shut. |

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectOperationsPanel.tsx` (created by Task 4 as an interface pin)
- Create: `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`

No barrel edit, in either direction. Contract §3 gives
`packages/ui/src/index.ts:131-132` to Task 4 and forbids every other task from
re-editing it; `packages/ui/src/components/navigation/index.ts` already carries
`ProjectOperationsPanel`, `PROJECT_OPERATIONS_PANEL_ID` and
`ProjectOperationsPanelProps` from Task 4's Step 7.

No story file. Contract §3: every Storybook story belongs to Task 12.

**Nothing is orphaned by this task.** It removes no prop, no parameter and no
import from any file, and it adds no prop: the interface it compiles against is
byte-for-byte the one Task 4 froze. `noUnusedLocals` and `noUnusedParameters` are
both on (`packages/ui/tsconfig.json:15-16`), so the one way this task can trip
them is the stub's `_props` parameter — which is *replaced* by a destructuring
list here, not left beside one. Every import added below is used.

---

- [ ] **Step 0: Record the baselines and confirm the two frozen facts this task stands on**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output** — Tasks 1 through 5 are committed and nothing else is in
flight.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

**Write down the two numbers this prints.** Every expectation below is a delta
against your recording, never an absolute. For orientation only: contract §1's
merge-base reading is **23 files / 311 tests / 0 failures**, and the frozen tasks
ahead of you add `+1 file / +14 tests` (Task 1), `+1 file / +17 tests` (Task 3),
`+2 files / +31 tests` (Task 4) and `+1 file / +5 tests` (Task 5); Task 2's tests
live in the dashboard workspace and move nothing here.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "tsc exit=$?"
```

Expected — contract §1: `tsc exit=0`, no output.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c "error TS"
```

Expected — contract §1: `6`.

Now confirm the two frozen facts this task is built on, so a sequencing mistake
surfaces here rather than as a mystery failure in Step 4:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && grep -n "return null" packages/ui/src/components/navigation/ProjectOperationsPanel.tsx
```

Expected: **one line** — Task 4's `return null;` stub body. If the file does not
exist, Task 4 has not landed and this task cannot start.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && grep -n "min-h-0 relative\|{overlay}" packages/ui/src/components/navigation/AppShell.tsx
```

Expected: **two lines** — the content-region wrapper
(`flex-1 flex flex-col min-h-0 relative`) and `{overlay}` inside it, both landed
by frozen Task 5. That wrapper is what makes this panel's `inset-y-0` mean "the
content area" rather than "the content area *and* the tab strip" (contract §8).
Do not compensate for a tab strip that is no longer in the way, and do not move
`{overlay}` back up a level.

---

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`:

```tsx
/**
 * Task 6 guard — the operations panel shell.
 *
 * vitest.config.ts sets `globals: false`, so describe/it/expect/vi/afterEach are
 * imported explicitly and `cleanup` is called by hand — @testing-library/react
 * only auto-registers an afterEach when a global one exists. vitest.setup.ts
 * pulls in `@testing-library/jest-dom/vitest`, so `toBeInTheDocument` is
 * available. The include glob matches this `__tests__/` sibling.
 *
 * Three contract clauses are pinned here and nowhere else:
 *   §8  Escape is consumed by the topmost surface only, and the panel stops the
 *       keystroke it consumes.
 *   §9  focus moves to the heading on open and returns to the opener on close;
 *       the landmark is named `Operations for <project>`.
 *   §8  z-[45], w-[22rem] + max-w-full, and a stable exported id with no
 *       aria-controls anywhere.
 */
import { useState, type ComponentProps } from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import {
  ProjectOperationsPanel,
  PROJECT_OPERATIONS_PANEL_ID,
} from '../ProjectOperationsPanel';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

const project: ProjectSummary = {
  id: 'p1',
  name: 'Demo',
  path: '/tmp/demo',
  mode: 'standalone',
  status: 'fresh',
  activity_status: 'active',
  priority_level: 'none',
};

function setup(over: Partial<ComponentProps<typeof ProjectOperationsPanel>> = {}) {
  const onClose = vi.fn();
  render(<ProjectOperationsPanel open project={project} onClose={onClose} {...over} />);
  return { onClose };
}

/** Stand in for a modal the panel launched, or one launched over it. */
function withRole(role: 'dialog' | 'alertdialog', run: () => void) {
  const el = document.createElement('div');
  el.setAttribute('role', role);
  document.body.appendChild(el);
  try {
    run();
  } finally {
    el.remove();
  }
}

/**
 * A trigger, an unrelated control, and the panel — enough to watch focus move
 * across a real open -> close transition. `unmountTrigger` reproduces the one
 * case the restore must not chase: the row that owns the trigger going away in
 * the same commit that opens the panel.
 */
function Harness({ unmountTrigger = false }: { unmountTrigger?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      {!(unmountTrigger && open) && (
        <button data-testid="trigger" onClick={() => setOpen(true)}>
          ops
        </button>
      )}
      <button data-testid="elsewhere">elsewhere</button>
      <ProjectOperationsPanel open={open} project={project} onClose={() => setOpen(false)} />
    </>
  );
}

describe('ProjectOperationsPanel shell', () => {
  it('renders nothing when closed', () => {
    setup({ open: false });
    expect(screen.queryByRole('complementary')).toBeNull();
  });

  it('is a non-modal landmark named for the project whose controls it holds', () => {
    setup();
    const region = screen.getByRole('complementary', { name: 'Operations for Demo' });
    expect(region.tagName).toBe('ASIDE');
    expect(region.getAttribute('aria-modal')).toBeNull();
  });

  it('carries the exported panel id', () => {
    setup();
    expect(screen.getByRole('complementary').id).toBe(PROJECT_OPERATIONS_PANEL_ID);
    expect(PROJECT_OPERATIONS_PANEL_ID).toBe('project-operations-panel');
  });

  it('names the project in a heading and shows its path', () => {
    setup();
    expect(screen.getByRole('heading', { name: 'Demo' })).toBeInTheDocument();
    expect(screen.getByText('/tmp/demo')).toBeInTheDocument();
  });

  it('renders a locked project — the shell makes no tier assumption', () => {
    setup({ project: { ...project, activity_status: 'locked' } });
    expect(screen.getByRole('complementary', { name: 'Operations for Demo' })).toBeInTheDocument();
  });

  it('renders children in a body that scrolls independently of the header', () => {
    setup({ children: <p data-testid="sections">sections</p> });
    const body = screen.getByTestId('sections').parentElement!;
    expect(body.className).toContain('overflow-y-auto');
    expect(body.contains(screen.getByRole('heading', { name: 'Demo' }))).toBe(false);
  });

  it('closes on the close button', () => {
    const { onClose } = setup();
    fireEvent.click(screen.getByRole('button', { name: 'Close project operations' }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('does NOT close when the canvas behind it is clicked', () => {
    const { onClose } = setup();
    fireEvent.mouseDown(document.body);
    fireEvent.click(document.body);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('layers above the z-40 catchers and below the z-50 band', () => {
    setup();
    expect(screen.getByRole('complementary').className.split(/\s+/)).toContain('z-[45]');
  });

  it('cannot overflow a main area narrower than its own width', () => {
    setup();
    const classes = screen.getByRole('complementary').className.split(/\s+/);
    expect(classes).toContain('w-[22rem]');
    expect(classes).toContain('max-w-full');
  });
});

describe('ProjectOperationsPanel Escape precedence', () => {
  it('closes on Escape when it is the topmost surface', () => {
    const { onClose } = setup();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('ignores every other key', () => {
    const { onClose } = setup();
    fireEvent.keyDown(document, { key: 'Enter' });
    fireEvent.keyDown(document, { key: 'Esc' });
    expect(onClose).not.toHaveBeenCalled();
  });

  it('yields Escape to an open dialog above it', () => {
    const { onClose } = setup();
    withRole('dialog', () => {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onClose).not.toHaveBeenCalled();
    });
  });

  it('yields Escape to an open alertdialog above it', () => {
    const { onClose } = setup();
    withRole('alertdialog', () => {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onClose).not.toHaveBeenCalled();
    });
  });

  it('closes on the next Escape once the dialog above it has gone', () => {
    const { onClose } = setup();
    withRole('dialog', () => {
      fireEvent.keyDown(document, { key: 'Escape' });
    });
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('stops the keystroke it consumes reaching any other listener', () => {
    const laterOnDocument = vi.fn();
    const onWindow = vi.fn();
    const { onClose } = setup();
    // Registered AFTER the panel's, on the same node: only
    // stopImmediatePropagation suppresses this one. The window listener stands
    // in for SettingsOverlay and ModularDashboard, which both listen there.
    document.addEventListener('keydown', laterOnDocument);
    window.addEventListener('keydown', onWindow);
    try {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onClose).toHaveBeenCalledTimes(1);
      expect(laterOnDocument).not.toHaveBeenCalled();
      expect(onWindow).not.toHaveBeenCalled();
    } finally {
      document.removeEventListener('keydown', laterOnDocument);
      window.removeEventListener('keydown', onWindow);
    }
  });

  it('lets Escape through untouched while closed', () => {
    const onWindow = vi.fn();
    const { onClose } = setup({ open: false });
    window.addEventListener('keydown', onWindow);
    try {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onClose).not.toHaveBeenCalled();
      expect(onWindow).toHaveBeenCalledTimes(1);
    } finally {
      window.removeEventListener('keydown', onWindow);
    }
  });
});

describe('ProjectOperationsPanel focus', () => {
  it('moves focus to the heading on open and back to the opener on close', () => {
    render(<Harness />);
    const trigger = screen.getByTestId('trigger');
    trigger.focus();
    fireEvent.click(trigger);
    expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Demo' }));
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(document.activeElement).toBe(trigger);
  });

  it('does not steal focus back when the user has already moved it elsewhere', () => {
    render(<Harness />);
    const trigger = screen.getByTestId('trigger');
    trigger.focus();
    fireEvent.click(trigger);
    const elsewhere = screen.getByTestId('elsewhere');
    elsewhere.focus();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(document.activeElement).toBe(elsewhere);
  });

  it('does not chase an opener that unmounted with its row', () => {
    render(<Harness unmountTrigger />);
    const trigger = screen.getByTestId('trigger');
    trigger.focus();
    fireEvent.click(trigger);
    expect(screen.queryByTestId('trigger')).toBeNull();
    expect(() => fireEvent.keyDown(document, { key: 'Escape' })).not.toThrow();
    expect(document.activeElement).toBe(document.body);
  });
});
```

Five things in that file are load-bearing and easy to "tidy" into a failure.
Each was measured in this repo's own `happy-dom` 20.10.6 / RTL 14.3 / vitest
3.2.4 environment on 2026-09-10, not assumed:

- **`trigger.focus()` before `fireEvent.click(trigger)`.** `fireEvent.click`
  does **not** move focus (measured), and `@testing-library/user-event` is not a
  devDependency of this package. Without the explicit `.focus()` the effect
  captures `<body>` as the opener and the assertion fails for the wrong reason.
- **The `Harness`, not `setup()`.** `setup()` renders with `open` fixed, so it
  can never exercise the `true → false` transition the restore runs on.
- **`fireEvent.keyDown(document, …)` really does reach `window`** in happy-dom
  (measured), which is what makes the `onWindow` assertions meaningful rather
  than vacuous — and what makes the "lets Escape through untouched while closed"
  test a real proof that no listener is registered.
- **`stopImmediatePropagation` suppresses both a later same-node listener and
  the `window` listener** in happy-dom (measured). `stopPropagation` alone would
  leave `laterOnDocument` firing, so that assertion is what pins the contract §8
  wording rather than a weaker equivalent.
- **`globals: false`** — `describe`/`it`/`expect`/`vi`/`afterEach` are imported
  explicitly. They are not ambient.

---

- [ ] **Step 2: Run it and watch it fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx 2>&1 | tail -6
```

Expected — the file **collects** (Task 4's module exists and exports both
symbols), so these are assertion failures, **12 red of 20**:

```
⎯⎯⎯⎯⎯⎯ Failed Tests 12 ⎯⎯⎯⎯⎯⎯⎯
 Test Files  1 failed (1)
      Tests  12 failed | 8 passed (20)
```

The eight that pass do so **vacuously** against a component that renders
nothing, and that is expected: *renders nothing when closed*, *does NOT close
when the canvas behind it is clicked*, *ignores every other key*, the two
*yields Escape to an open (alert)dialog* tests, *lets Escape through untouched
while closed*, *does not steal focus back…*, and *does not chase an opener…*.
They become real in Step 4. If you see a **collection** error
(`Failed to resolve import "../ProjectOperationsPanel"`) instead, Task 4 has not
landed — go back to Step 0.

---

- [ ] **Step 3: Implement the shell**

Replace the whole of `packages/ui/src/components/navigation/ProjectOperationsPanel.tsx`
with the following. The exported constant, the props interface and both of their
JSDoc blocks are **Task 4's, carried forward byte-for-byte** — contract §2 pins
the type surface and Task 4's hand-off #6 forbids changing it. Everything below
`export interface` is new.

```tsx
import { useEffect, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';
import type { ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';

/**
 * The `id` on the panel's `<aside>`. Exported so tests and deep links can
 * address it. It is deliberately not used as an `aria-controls` target: the
 * panel unmounts when closed, so the IDREF would dangle for the whole closed
 * state and fail an accessibility audit. The trigger carries `aria-expanded`
 * and nothing else.
 */
export const PROJECT_OPERATIONS_PANEL_ID = 'project-operations-panel';

export interface ProjectOperationsPanelProps {
  /** Whether the panel is open. When false it renders nothing at all. */
  open: boolean;
  /** The project whose operations the panel holds. */
  project: ProjectSummary;
  /** Called when the user dismisses the panel. */
  onClose(): void;
  className?: string;
  /** The panel's contents. The shell declares only what it reads. */
  children?: ReactNode;
}

/**
 * ProjectOperationsPanel — the per-project operations surface at the left edge
 * of the canvas, beside the sidebar.
 *
 * It is a non-modal `complementary` landmark: no `aria-modal`, no focus trap,
 * and no outside-click dismissal, because it reports live state and the canvas
 * behind it has to stay usable while a run is watched. It closes on its own
 * close button, on Escape, and on the trigger that opened it.
 *
 * Escape is handled by the topmost surface only. While any dialog is on screen
 * the panel ignores the keystroke and lets that dialog consume it; otherwise the
 * panel closes and stops the event, so one press never closes a second surface
 * behind it.
 *
 * Focus moves to the heading when the panel opens and returns to whatever opened
 * it when the panel closes, unless that element has gone away or the user has
 * already moved focus somewhere else.
 *
 * It positions itself with `absolute inset-y-0 left-0` inside AppShell's content
 * region, so it starts at the sidebar's right edge at any sidebar width and
 * leaves the tab strip alone.
 */
export function ProjectOperationsPanel({
  open,
  project,
  onClose,
  className,
  children,
}: ProjectOperationsPanelProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  // The Escape listener is registered once per open, from a ref, so an inline
  // `onClose` arrow from App.tsx cannot silently tear it down and re-register it
  // on every render.
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      // Escape belongs to the topmost surface. Every modal that can sit over
      // this panel is a dialog or an alertdialog; this panel is a complementary
      // landmark, so it can never match itself. Evaluated at event time, so it
      // does not depend on which listener registered first — and the panel is
      // always open before any modal it launches, so it always registers first.
      if (document.querySelector('[role="dialog"],[role="alertdialog"]')) return;
      // Implies stopPropagation, so this also stops the window-level Escape
      // listeners that would otherwise close a second surface on the same press.
      e.stopImmediatePropagation();
      onCloseRef.current();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    openerRef.current = document.activeElement as HTMLElement | null;
    headingRef.current?.focus();
    return () => {
      const opener = openerRef.current;
      openerRef.current = null;
      // The opener can be gone: closing the panel because its project changed
      // unmounts the row that owned the trigger in the same commit.
      if (!opener || !opener.isConnected) return;
      // Passive-effect cleanup runs after the <aside> has already been removed,
      // so on the ordinary close path focus has fallen to <body> and restoring
      // it is right. If something else already owns focus, leave it alone.
      const active = document.activeElement;
      if (active === null || active === document.body || !active.isConnected) {
        opener.focus();
      }
    };
  }, [open]);

  if (!open) return null;

  return (
    <aside
      id={PROJECT_OPERATIONS_PANEL_ID}
      role="complementary"
      aria-label={`Operations for ${project.name}`}
      className={cn(
        'absolute inset-y-0 left-0 z-[45] w-[22rem] max-w-full flex flex-col',
        'bg-surface border-r border-border shadow-xl',
        className,
      )}
    >
      <div className="flex items-start justify-between gap-2 p-4 border-b border-border">
        <div className="min-w-0">
          <h2
            ref={headingRef}
            tabIndex={-1}
            className="font-semibold text-sm text-text truncate outline-none"
          >
            {project.name}
          </h2>
          <p
            className="text-xs text-text-muted font-mono truncate mt-0.5"
            title={project.path}
          >
            {project.path}
          </p>
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={onClose}
          aria-label="Close project operations"
          className="shrink-0 text-text-muted hover:bg-surface-raised hover:text-text"
        >
          <X className="w-4 h-4" />
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto">{children}</div>
    </aside>
  );
}
```

Why each non-obvious line is what it is — verified against the tree, not assumed:

- **`aria-label={\`Operations for ${project.name}\`}`** — contract §9's exact
  string. `complementary` is a landmark, so this is what appears in a screen
  reader's landmark rotor, and the region holds an irreversible delete. See the
  finding-6 row above for why an `aria-label` is correct on a landmark and
  forbidden on the row.
- **`document.querySelector('[role="dialog"],[role="alertdialog"]')`** — the
  precedence rule, in contract §8's form. The four surfaces it covers are
  tabulated in the D-5 amendment above, each with a verified `file:line`.
- **`e.stopImmediatePropagation()`, not `stopPropagation()`** — contract §8. It
  implies `stopPropagation`, so it covers the `window` listeners *and* any later
  same-node sibling. It is only reached once the guard has established that the
  panel is the topmost surface.
- **`onCloseRef` with deps `[open]`** — contract §8's "stable `onCloseRef`".
- **`!opener.isConnected` → give up** — load-bearing, not padding. Closing the
  panel because the user selected a different project unmounts the row that owned
  the trigger in the same commit; focusing a detached node is a silent no-op and
  the guard says so on purpose.
- **`active === document.body || !active.isConnected`** — the second half covers
  a DOM implementation that leaves `activeElement` pointing at the removed
  heading instead of resetting it. This environment resets to `<body>` (measured),
  and the extra clause costs nothing and makes the restore correct either way.
- **`w-[22rem] max-w-full`** — contract §8. `AppShell`'s root is
  `overflow-hidden` and the main area is `min-w-0`, so the main area can shrink
  below this panel's 352px. At an 800px window with the sidebar dragged to its
  480px maximum (`Sidebar.tsx:36` defaults `maxWidth = 480`) the main area is
  320px and the panel would overflow by 32px — clipped, taking its `border-r`
  with it, so the panel visually merges into the canvas. `max-width: 100%` on an
  absolutely positioned element resolves against its containing block, so the
  panel yields instead.
- **`z-[45]`** — contract §11: above the z-40 outside-click catchers, below the
  z-50 dropdown/sticky band and below every banner, toast, settings overlay and
  modal above it, all of which are meant to sit over the panel.
- **`bg-surface`, `border-border`, `text-text`, `text-text-muted`,
  `hover:bg-surface-raised`** — all in contract §10's safe set, so they compile
  in `src/prep/dashboard/tailwind.config.js` as well as in Storybook.
- **`hover:bg-surface-raised hover:text-text` on the close button** —
  `Button`'s `ghost` variant is `hover:bg-accent hover:text-accent-foreground`
  (`Button.tsx:16`), and contract §10 records that the dashboard's Tailwind config
  maps no `accent`, so ghost's hover compiles to nothing in the shipped app.
  `cn` is `twMerge(clsx(…))`, so these two override the variant's pair rather
  than stacking with them. Do **not** repair `Button` here — TODO row below.
- **No `aria-controls` anywhere, and `if (!open) return null` stays** —
  contract §8. The exported id is for tests and deep links.
- **No `onSetActive` / `onSetPriority` / `onArchive` / `onUnarchive` /
  `onDelete` / `onLaunchArcheologyPreflight` on this interface** — contract §2
  puts all of them on `ProjectOperationsSectionsProps`, and Task 4 already froze
  both interfaces. The shell declares only what it reads.

---

- [ ] **Step 4: Run it and watch it pass**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx 2>&1 | tail -3
```

Expected — **+20 tests in this file**, all green:

```
 Test Files  1 passed (1)
      Tests  20 passed (20)
```

---

- [ ] **Step 5: Verify all three gates against the Step 0 recording**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected: exactly **+1 test file and +20 tests** over your Step 0 recording, with
**0 failures**, and
`src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx (20 tests)`
in the file list. Nothing else may move: this task modifies one component that
had no consumers before it — Task 4's `navigationExports.test.ts` imports it as a
namespace and asserts `typeof … === 'function'`, which an implemented component
satisfies exactly as the stub did. (On the untouched merge-base this file alone
gives 24 files / 331 tests — verified 2026-09-10 — but that is merge-base
arithmetic, not your gate.)

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "tsc exit=$?"
```

Expected — contract §1, unchanged: `tsc exit=0`, no output. This is the gate that
catches what vitest cannot:

1. A `noUnusedLocals` / `noUnusedParameters` orphan
   (`packages/ui/tsconfig.json:15-16`). The specific hazard here is the stub's
   `_props`: it must be **replaced** by the destructuring list, not left beside
   it. Every import in the file above is used — `useEffect`, `useRef`,
   `ReactNode`, `X`, `ProjectSummary`, `cn`, `Button` — so removing any one of
   them, or keeping one the rewrite no longer needs, fails the build.
2. A prop added, renamed or dropped on `ProjectOperationsPanelProps`, which would
   break Task 4's barrel re-export of the type.
3. `headingRef` typed as `HTMLHeadingElement` — `<h2 ref={headingRef}>` is what
   makes `.focus()` resolve; a mistyped ref is a compile error, not a runtime
   no-op.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep "error TS" | sort
```

Expected — contract §1's baseline, **exactly these six lines, unchanged**:

```
src/hooks/useEnrichment.ts(110,5): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(111,5): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(285,9): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(286,9): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(657,7): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(658,7): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
```

Worth running even though no file under `src/prep/dashboard` is touched:
`src/prep/dashboard/tsconfig.json:20-21` maps
`"@prep/ui": ["../../../packages/ui/src/index.ts"]`, so the dashboard typechecks
`packages/ui` **source**, and this file is inside that program. A seventh line, or
any error outside `useEnrichment.ts`, means this task broke something downstream.

---

- [ ] **Step 6: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/components/navigation/ProjectOperationsPanel.tsx \
        packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
git commit -m "feat(ui): implement the ProjectOperationsPanel shell

Fills in the interface pin with the shell's whole job: the open/closed
treatment, dismissal, Escape precedence, focus in and focus back out, layering
and width. The props are untouched - the panel declares only what it reads, and
every operation callback lives on the sections component instead.

A non-modal complementary landmark at z-[45]: above the z-40 outside-click
catchers, below the z-50 dropdown band and below every banner, toast, overlay
and modal above that. A canvas click does not dismiss it, because the panel
reports live state and the canvas has to stay usable while a run is watched.

Escape is consumed by the topmost surface only. The panel ignores the keystroke
while any [role=dialog] or [role=alertdialog] is on screen, and stops it
immediately when it does act, so one press never closes two surfaces. The guard
is a DOM query rather than listener order or a suppression prop: the panel is
open before any modal it launches, so it always registers its listener first and
no propagation change on the modal side could save it - and a query costs
nothing for the two overlays the panel did not launch, the settings overlay and
the details drawer.

Focus moves to the heading on open and returns to whatever opened the panel on
close, guarded twice: it will not focus a trigger that unmounted with its row
when the panel's project changed, and it will not take focus back from somewhere
the user has already moved it.

The landmark is named for the project, so the rotor entry says whose delete this
is. max-w-full keeps the panel inside a main area narrower than its own 22rem -
at an 800px window with the sidebar at its 480px maximum it would otherwise
overflow by 32px and lose its right border to the shell's overflow-hidden.

+20 tests: the landmark and its name, the exported id, the locked-project case,
the scrolling body, both dismissal paths, the refusal to dismiss on a canvas
click, z-[45] and max-w-full, Escape yielding to a dialog and to an alertdialog
and taking the next press once they have gone, the stop covering both a later
same-node listener and window, no listener at all while closed, and the three
focus paths."
```

---

### Hand-offs this task creates

Each is a compile error, a red test, or a defect the later task cannot see from
its own file.

1. **Task 7 — compose through `children`, and confirm with `ConfirmDialog`.**
   The shell takes no operation callbacks (contract §2), so the composition is
   `<ProjectOperationsPanel open project onClose>{<ProjectOperationsSections … />}</ProjectOperationsPanel>` —
   passing `onSetActive` and friends to the panel is a TS2322 on an excess JSX
   attribute, not a warning. And contract §8's requirement that delete and
   archive both go through `ConfirmDialog` is what gives this task's Escape guard
   its second half: `ConfirmDialog` renders `role="alertdialog"`
   (`ConfirmDialog.tsx:85`), so Escape over a typed-confirm gate cancels the
   dialog and leaves the panel and the typed text alone. A hand-rolled inline
   confirmation has no role to detect, and Escape would discard a half-typed
   project name along with the whole panel.
2. **Task 8 — the panel's id is already on the `<aside>`, and there is no
   `aria-controls` to add.** Contract §8 drops the IDREF entirely; the trigger
   carries `aria-expanded` alone. Import `PROJECT_OPERATIONS_PANEL_ID` from
   `@prep/ui` if a test needs to address the panel; do not re-add the attribute,
   and do not reach into this file to set the id.
3. **Task 8 — `onClose` may be an inline arrow.** The panel holds it in a ref, so
   `onClose={() => setOpsProjectId(null)}` is fine and does not churn the Escape
   listener. Per contract §8 the panel binds to `opsProjectId`, never
   `selectedProjectId`.
4. **Task 11 — no `escapeSuppressed` prop is needed or wanted.**
   `ArcheologyPreflightModal` renders `role="dialog"`
   (`ArcheologyPreflightModal.tsx:121`), which this panel's guard already
   honours.
5. **Final verification — two by-hand checks this task's unit tests cannot
   make.** (a) *With the pre-flight modal open, Escape closes only the modal; the
   panel is still there behind it, and a second Escape closes the panel.*
   (b) *At a window ≤ 900px wide with the sidebar dragged to its 480px maximum,
   the panel's right border is still visible and its content is not cut off.*
   happy-dom performs no layout, so (b) is only ever a class assertion here.
6. **Task 12 — this file is safe for the public Storybook bundle; the stories
   may not be.** Every JSDoc block above is free of `file:line` citations and
   design-review history, because Storybook renders component JSDoc in the docs
   page and prop JSDoc in the Controls panel even with autodocs off. The
   remaining risk is a story's own mock data, so Task 12's verification must run
   `STORYBOOK_PUBLIC=true npx storybook build` in addition to the private build,
   and decide whether `ProjectOperationsPanel` belongs in `internalStoryFilter`
   in `packages/ui/.storybook/main.ts`.

### TODO rows this task files rather than fixes

| id | row |
|---|---|
| **T6-TODO-1** | `Button`'s `ghost`, `outline`, `secondary` and `destructive` variants are partly unstyled in the shipped dashboard: contract §10 records that `src/prep/dashboard/tailwind.config.js` maps no `accent`, `input`, `secondary` or `destructive` colour, while Storybook's config does. This panel works around it on one button with `hover:bg-surface-raised hover:text-text`. Repairing `Button` is a design-system change with app-wide blast radius. |
| **T6-TODO-2** | `ConfirmDialog`'s confirm button defaults to `variant="destructive"` (`ConfirmDialog.tsx:45`), so it is unstyled in the dashboard for the same reason — and Task 7 is about to make it the confirmation surface for both archive and delete. Contract §10 explicitly defers this: it is a shared primitive with consumers outside this plan. |
| **T6-TODO-3** | D-5 in the plan's Decisions section still reads as a list of dismissal triggers. It should carry the precedence rule stated above — Escape goes to the topmost surface, and a surface that consumes it stops it — because that is now a cross-component contract, not a detail of one panel. |

---

## Task 7: Panel content — the controls the row gives up

The row's overloaded glyphs become named controls, and this is where the row's
**tier semantics** are carried over rather than flattened. They are not
decoration: they are the difference between a Pro delete that leaves a built
index on disk and one that destroys it.

**This task modifies a file that already exists.** Frozen Task 4 created
`packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx` as
an *interface pin* — contract §2's props and a body of `return null` — so that
Task 4's single replacement of `packages/ui/src/index.ts:131-132` resolved. This
task fills in the body. It **may not add, rename or remove a member of
`ProjectOperationsSectionsProps`**, and it touches **neither barrel**: contract
§3 gives `packages/ui/src/index.ts:131-132` to Task 4 alone, and Task 4's
`navigationExports.test.ts` goes red if either export list is edited.

Six things this task settles, each verified against the tree on 2026-09-10:

1. **Delete purges only on Free.** `ProjectList.tsx:116` is `onDelete?.(!isPro)`
   and `:121` labels the button `Delete {isPro ? "" : "& Purge"}`. Contract §7
   pins it: `purge === !isPro`, never always-purge. The server forces
   `purge=True` below Monthly anyway (`api/routers/projects/crud.py:676-682`) and
   otherwise honours the client flag straight into `shutil.rmtree`
   (`core/project_registry.py:376-388`), so a hardcoded `onDelete(true)` would
   silently start destroying Pro indexes.
2. **Active is guarded by tier and by lock.** `ProjectList.tsx:57` is
   `(!isPro && isToggleChecked) || isLocked` — contract §7's rule verbatim —
   computed on the **normalised** status from `ProjectList.tsx:48-51`, so a stale
   `locked` on Pro reads as `inactive` and does not wrongly dead-lock the
   control.
3. **Archive stays Free-only; Unarchive is new and is offered on both tiers.**
   `ProjectList.tsx:96` gates archive on `!isPro && onArchive && !isLocked`
   precisely because Pro has no way back: `is_project_archived()` is checked
   *before* the tier branch (`services/project_helpers.py:249-250`), so a project
   archived at any point reports `locked` on every tier, while
   `ProjectList.tsx:51` coerces that to `inactive` for Pro and the only existing
   `onUnarchive` call site (`ProjectList.tsx:59-67`) is gated `isLocked && !isPro`.
   Contract §7 requires the panel to offer Unarchive; this is the only in-app way
   back for a project already sitting in that state.
4. **Auto-build is a read-only report** (contract §6). `config.auto_rebuild.enabled`
   is persisted intent; the live watcher starts from a separate localStorage flag
   (`useTraceSystem.ts:136` → `useProjectManager.ts:381`). The panel reports the
   saved preference and names its editor — Settings → Trace & Indexing → "Live
   Updates" (`settings/v2/pages/TraceIndexing.tsx:192`, and
   `ProjectSettingsPanel.tsx:427` in Storybook). There is **no** `onSetAutoBuild`
   on the interface and no checkbox here. A second unguarded editor would 400 on
   a reverse-engineering project — `crud.py:376-382` raises
   `AUTO_REBUILD_NOT_ALLOWED` for exactly that write — and the panel could not
   explain the failure. The two-switch divergence is a real product bug and gets
   a TODO row, not a fix.
5. **Both confirmations are `ConfirmDialog`** (contract §8), not a hand-rolled
   `<div>`. `packages/ui/src/components/primitives/ConfirmDialog.tsx` already has
   `role="alertdialog" aria-modal aria-labelledby aria-describedby` (`:85-88`), a
   `children` slot documented "e.g. typed-confirm input" (`:28`), a
   `confirmDisabled` prop documented "while a typed-confirm gate is unmet"
   (`:30`), and a portal at `z-[9999]` (`:75`, `:129`). Delete carries the typed
   gate; archive is confirmed without one.
6. **Every description is associated programmatically** (contract §9). The
   `Checkbox` primitive takes an explicit `aria-label`, which *wins* the name
   computation and drops adjacent text entirely — so the Active description and
   the Exclusive warning are wired with `aria-describedby` or they are simply
   unreachable.

### Where this departs from the pass-3a draft of this task

| # | The draft had | The authority | Resolution |
|---|---|---|---|
| 1 | A Step 3b rewriting the panel's Escape `keydown` handler to add a `[role="alertdialog"]` guard | Contract §3: "The panel's Escape keydown effect — **sole owner Task 6**. Tasks 7 and 11 must not rewrite it." | **Deleted.** Task 6 shipped contract §8's final form, whose guard is `document.querySelector('[role="dialog"],[role="alertdialog"]')` — strictly wider than the draft's. Nothing to add. This task only *tests* the composition. |
| 2 | A Step 5 appending to `navigation/index.ts` **and** replacing `packages/ui/src/index.ts:131-132` | Contract §3: both lines are Task 4's, "one replacement", and everyone else "must not re-edit" | **Deleted.** Task 4 already exports `ProjectOperationsSections` and `ProjectOperationsSectionsProps` from both barrels. Re-editing would fail Task 4's `navigationExports.test.ts`. |
| 3 | Step 3a adding `'aria-describedby'?: string` to `CheckboxProps` to avoid a TS2322 | Measured: TypeScript **does not** excess-property-check a JSX attribute whose name is not a valid identifier | **Declined, with evidence.** Probed in this tree: `<Checkbox … aria-describedby="x" bogusProp="y" />` reports TS2322 for `bogusProp` **only**; `tsc -p packages/ui/tsconfig.json` exits 0 with the `aria-describedby` alone, and the attribute reaches the `<button role="checkbox">` through `{...rest}` (asserted in this task's tests). The shared primitive is left untouched. |
| 4 | **Create** the sections file | Task 4 (frozen) created it as an interface pin | **Modify.** The `ProjectOperationsSectionsProps` block is carried forward byte-for-byte; only the imports, the helpers and the component body are new. |
| 5 | Tests spread into two describes, and a note that Task 6's `setup(over)` is typed `Record<string, unknown>` | Frozen Task 6 types it `Partial<ComponentProps<typeof ProjectOperationsPanel>>` | Four describes matching the panel's four regions, and the panel-integration test passes `children` — which *is* on `ProjectOperationsPanelProps` (contract §2), so it typechecks as a declared prop, not as an unchecked spread. |
| 6 | `text-error border-error/40` described as a departure from D-7 needing defence | Contract §10 settles it | Kept, cited as contract §10 rather than re-argued. Re-verified by compiling this file's classes through `src/prep/dashboard/tailwind.config.js`. |

### Findings disposition (`findings/task-7.md`, 28 findings)

| # | Finding | Disposition |
|---|---|---|
| 1, 3 | New components never reach `packages/ui/src/index.ts` | **Fixed, by Task 4** (contract §3). Verified here only as a precondition in Step 0. |
| 2, 9, 14, 17, 19, 20 | Panel's delete always purges | **Fixed** — one defect reported six times. `onDelete(!isPro)`, a tier-branched trigger label, and a tier-branched confirmation description, all pinned by contract §7. Two tests, one per tier, assert the flag *and* that the Pro copy does not claim a purge. |
| 4, 7 | `cn` imported and never called → TS6133 | **Fixed structurally**: `cn` is called twice in the file below (the disabled label, the auto-build dot), and Step 5 runs `tsc` so the task cannot go green on a package that does not compile. |
| 5 | D-1 is wrong: `auto_rebuild.enabled` arms nothing | **Adopted in substance, overridden in remedy by contract §6.** The field is *persisted intent*; the panel reports it and does not edit it, and no copy anywhere calls it armed. The finding's remedy — re-point the field at `auto_config.fastSync` — is **declined**: it would silently change what Task 2's frozen `auto_rebuild_enabled` means and put this plan in the business of reconciling watcher lifecycle. TODO row instead. |
| 6, 8, 10, 15, 16, 25 | Panel's Active checkbox drops the Free-tier and locked guards | **Fixed** — one defect reported six times. `disabled={(!isPro && status === 'active') || status === 'locked'}` on the normalised status, with the reason both announced (in the described span) and shown (`title` on the wrapper). Four tests: Pro toggles, Free cannot deactivate, archived cannot be activated, stale `locked` on Pro behaves as `inactive`. |
| 11, 24 | Archive is offered to Pro, where it is a one-way trip | **Fixed** to contract §7: Archive renders only when `!isPro`, Unarchive renders whenever the raw status is `locked`, on either tier. Finding 24's second half — archive becomes one click and unconfirmed — is **fixed** by contract §8: archive goes through `ConfirmDialog` too, without a typed gate, and carries the trade-off sentence the row's deleted copy held. |
| 12, 21 | `destructive` compiles to nothing in the shipped dashboard | **Fixed** by contract §10: every destructive affordance here is `error`. The finding's preferred remedy — add `destructive` to the dashboard Tailwind config — is **out of this task's scope**; contract §10 files it. |
| 13 | Hand-rolled typed-delete confirmation is silent and steals no focus | **Fixed** via `ConfirmDialog` (contract §8), plus an explicit focus move into the typed input and a test that asserts it. The finding's Escape half is **already discharged by frozen Task 6**; tested here from the composition side. |
| 18 | Collapse the panel and the sections into one component | **Declined.** Contract §2 and §3 name both modules with their own props, and Task 4 has already shipped and exported both. TODO row. |
| 22 | A third editor for `config.auto_rebuild` with different persistence semantics | **Fixed by not editing the field at all** (contract §6). |
| 23 | Every control description is for sighted users only | **Fixed**: `aria-describedby` on the Active checkbox and on each priority radio, with `aria-label` kept so the accessible *name* stays the bare label. Item 1 of its remedy (widen `CheckboxProps`) is **declined on measurement** — see departure #3. |
| 26 | Auto-build write is refused for reverse-engineering projects | **Fixed by removing the control** (contract §6). No `pipeline_mode` needs to reach `ProjectSummary`. |
| 27 | Native `accent-*` radio instead of a design-system primitive | **Declined for this task.** The stated evidence does not hold: `accent-primary` is Tailwind's `accentColor` utility over the theme palette and compiles to `accent-color: hsl(var(--primary))` under **both** configs — verified by running the dashboard config over this file's classes. Native radios also carry roving tab order and arrow-key selection for free. The three genuine defects in that block — a document-global `name`, a redundant `role="radio"` on a native input, and unreachable hints — are all fixed below. A `Radio` primitive is a TODO row. |
| 28 | Static ids break Storybook's autodocs page | **Fixed** with `useId()`, and pinned by a test that renders two instances and asserts distinct ids. The finding's instruction to leave `PROJECT_OPERATIONS_PANEL_ID` alone is honoured — it is Task 4's constant and contract §8 keeps it static. |

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx` (created by Task 4 as an interface pin)
- Modify: `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx` (created by Task 6; four describes appended)

No barrel edit, in either direction (contract §3). No story file (contract §3:
every Storybook story belongs to Task 12). No change to `Checkbox.tsx`,
`ConfirmDialog.tsx`, `Button.tsx` or `ProjectOperationsPanel.tsx`.

**Nothing is orphaned by this task.** It removes no prop, no parameter and no
import from any file. `noUnusedLocals` and `noUnusedParameters` are both on
(`packages/ui/tsconfig.json:15-16`), so the one way it can trip them is the
stub's `_props` parameter — which is **replaced** by the destructuring list
below, not left beside one. `onLaunchArcheologyPreflight` is deliberately *not*
destructured: it is optional on the interface, Task 11 owns the section that
consumes it, and destructuring it here without a consumer is exactly the
unused-local that fails the build.

---

- [ ] **Step 0: Record the baselines and confirm the frozen facts this task stands on**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output** — Tasks 1 through 6 are committed and nothing else is in
flight.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

**Write down the two numbers this prints.** Every expectation below is a delta
against your recording, never an absolute. For orientation only: contract §1's
merge-base reading is **23 files / 311 tests / 0 failures**, and the frozen tasks
ahead of you add `+1 file / +14 tests` (Task 1), `+1 file / +17 tests` (Task 3),
`+2 files / +31 tests` (Task 4), `+1 file / +5 tests` (Task 5) and
`+1 file / +20 tests` (Task 6); Task 2's tests live in the dashboard workspace
and move nothing here.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "tsc exit=$?"
```

Expected — contract §1: `tsc exit=0`, no output.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c "error TS"
```

Expected — contract §1: `6`.

Now confirm the three frozen facts this task is built on, so a sequencing mistake
surfaces here rather than as a mystery failure in Step 4:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && grep -n "return null" packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx
```

Expected: **one line** — Task 4's `return null;` stub body. If the file does not
exist, Task 4 has not landed and this task cannot start.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && grep -n 'role="dialog"' packages/ui/src/components/navigation/ProjectOperationsPanel.tsx
```

Expected: **one line** — Task 6's Escape guard,
`if (document.querySelector('[role="dialog"],[role="alertdialog"]')) return;`.
`ConfirmDialog` renders `role="alertdialog"` (`ConfirmDialog.tsx:85`), so the
guard already covers both confirmations added below. **Do not edit that effect**
— contract §3 gives it to Task 6.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && grep -n "auto_rebuild_enabled" packages/ui/src/types.ts
```

Expected: **one line** — Task 2's `auto_rebuild_enabled?: boolean;` on
`ProjectSummary` (at `:75`, just after `priority_level`). The auto-build report
below reads it.

---

- [ ] **Step 1: Write the failing tests**

Two edits to
`packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`.

**(a)** Add one import, immediately after Task 6's
`import type { ProjectSummary } from '../../../types';` line:

```tsx
import {
  ProjectOperationsSections,
  type ProjectOperationsSectionsProps,
} from '../ProjectOperationsPanel.sections';
```

Nothing else needs importing: `describe`, `it`, `expect`, `vi`, `afterEach`,
`render`, `screen`, `fireEvent`, `cleanup` and `ProjectSummary` are all already
imported by Task 6, and `globals: false` (`packages/ui/vitest.config.ts:14`)
means they must be.

**(b)** Add these helpers immediately after Task 6's `Harness` component and
before its first `describe`, then append the four describe blocks at the end of
the file:

```tsx
/**
 * Every control in this panel is tier-sensitive, so the tier is explicit in
 * every render. `isPro: true` is the default only because it is the
 * unrestricted case; the Free-tier guards get their own cases.
 *
 * The helper is typed by the real props interface so a wrong prop name is a
 * compile error — vitest transpiles with esbuild and never typechecks, so an
 * untyped fixture factory would let one ship.
 */
function sectionProps(
  over: Partial<ProjectOperationsSectionsProps> = {},
): ProjectOperationsSectionsProps {
  return {
    project,
    isPro: true,
    onSetActive: vi.fn(),
    onSetPriority: vi.fn(),
    onArchive: vi.fn(),
    onUnarchive: vi.fn(),
    onDelete: vi.fn(),
    ...over,
  };
}

function renderSections(over: Partial<ProjectOperationsSectionsProps> = {}) {
  render(<ProjectOperationsSections {...sectionProps(over)} />);
}

const activeBox = () => screen.getByRole('checkbox', { name: 'Active' }) as HTMLButtonElement;

/**
 * Resolve what a control actually *describes*, rather than what happens to sit
 * next to it. `Checkbox` takes an explicit `aria-label`, and an aria-label wins
 * the name computation outright — so adjacent prose is unreachable unless it is
 * wired with `aria-describedby`. A `getByText` assertion would pass over that.
 */
const describedText = (el: Element) =>
  document.getElementById(el.getAttribute('aria-describedby') ?? '')?.textContent ?? '';
```

```tsx
describe('ProjectOperationsSections — background tasks', () => {
  it('toggles Active on Pro', () => {
    const onSetActive = vi.fn();
    renderSections({ isPro: true, onSetActive });
    fireEvent.click(activeBox());
    expect(onSetActive).toHaveBeenCalledWith(false);
  });

  it('will not let Free tier deactivate its only active project', () => {
    const onSetActive = vi.fn();
    renderSections({ isPro: false, onSetActive });
    expect(activeBox().disabled).toBe(true);
    fireEvent.click(activeBox());
    expect(onSetActive).not.toHaveBeenCalled();
    expect(describedText(activeBox())).toMatch(/cannot deactivate active project on free tier/i);
  });

  it('will not let an archived project be activated', () => {
    const onSetActive = vi.fn();
    renderSections({
      isPro: false,
      onSetActive,
      project: { ...project, activity_status: 'locked' },
    });
    expect(activeBox().disabled).toBe(true);
    fireEvent.click(activeBox());
    expect(onSetActive).not.toHaveBeenCalled();
    expect(describedText(activeBox())).toMatch(/unarchive it first/i);
  });

  it('treats a stale locked status as inactive on Pro, exactly as the row does', () => {
    const onSetActive = vi.fn();
    renderSections({
      isPro: true,
      onSetActive,
      project: { ...project, activity_status: 'locked' },
    });
    expect(activeBox().disabled).toBe(false);
    expect(activeBox().getAttribute('aria-checked')).toBe('false');
    fireEvent.click(activeBox());
    expect(onSetActive).toHaveBeenCalledWith(true);
  });

  it('describes the Active control programmatically, not merely beside it', () => {
    renderSections();
    expect(describedText(activeBox())).toMatch(/run builds and keep this project's index in sync/i);
  });

  it('reports auto-build read-only and names the switch that owns it', () => {
    renderSections({ project: { ...project, auto_rebuild_enabled: true } });
    expect(screen.queryByRole('checkbox', { name: /auto-build/i })).toBeNull();
    expect(screen.getByText(/auto-build is configured for this project/i)).toBeTruthy();
    expect(screen.getByText(/live updates/i)).toBeTruthy();
  });
});

describe('ProjectOperationsSections — scheduler priority', () => {
  it('offers the three levels by name, not one overloaded star', () => {
    renderSections();
    expect(screen.getByRole('radio', { name: 'Standard' })).toBeTruthy();
    expect(screen.getByRole('radio', { name: 'Boost' })).toBeTruthy();
    expect(screen.getByRole('radio', { name: 'Exclusive' })).toBeTruthy();
    expect(screen.getByRole('radiogroup', { name: 'Scheduler priority' })).toBeTruthy();
  });

  it("marks the project's current level", () => {
    renderSections({ project: { ...project, priority_level: 'boost' } });
    expect((screen.getByRole('radio', { name: 'Boost' }) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByRole('radio', { name: 'Standard' }) as HTMLInputElement).checked).toBe(
      false,
    );
  });

  it('calls onSetPriority with the level chosen', () => {
    const onSetPriority = vi.fn();
    renderSections({ onSetPriority, project: { ...project, priority_level: 'boost' } });
    fireEvent.click(screen.getByRole('radio', { name: 'Exclusive' }));
    expect(onSetPriority).toHaveBeenCalledWith('exclusive');
  });

  it('associates the exclusive warning with the control, not just the page', () => {
    renderSections();
    expect(describedText(screen.getByRole('radio', { name: 'Exclusive' }))).toMatch(
      /other projects/i,
    );
  });
});

describe('ProjectOperationsSections — lifecycle', () => {
  it('purges on Free, behind a typed confirmation', () => {
    const onDelete = vi.fn();
    renderSections({ isPro: false, onDelete });
    fireEvent.click(screen.getByRole('button', { name: /^Delete & purge index/ }));
    expect(screen.getByRole('alertdialog')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Delete' }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(onDelete).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText(/type the project name/i), { target: { value: 'Demo' } });
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(onDelete).toHaveBeenCalledWith(true);
  });

  it('does not purge on Pro, and does not claim to', () => {
    const onDelete = vi.fn();
    renderSections({ isPro: true, onDelete });
    fireEvent.click(screen.getByRole('button', { name: /^Delete project/ }));
    const dialog = screen.getByRole('alertdialog');
    expect(dialog.textContent).toMatch(/index files stay on disk/i);
    expect(dialog.textContent).not.toMatch(/purge/i);
    fireEvent.change(screen.getByLabelText(/type the project name/i), { target: { value: 'Demo' } });
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(onDelete).toHaveBeenCalledWith(false);
  });

  it('moves focus into the typed-confirm input', () => {
    renderSections({ isPro: true });
    fireEvent.click(screen.getByRole('button', { name: /^Delete project/ }));
    expect(document.activeElement).toBe(screen.getByLabelText(/type the project name/i));
  });

  it('confirms archive before calling onArchive, and explains the trade-off', () => {
    const onArchive = vi.fn();
    renderSections({
      isPro: false,
      onArchive,
      project: { ...project, activity_status: 'inactive' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Archive project' }));
    expect(onArchive).not.toHaveBeenCalled();
    expect(screen.getByRole('alertdialog').textContent).toMatch(/index stays on disk/i);
    fireEvent.click(screen.getByRole('button', { name: 'Archive' }));
    expect(onArchive).toHaveBeenCalledTimes(1);
  });

  it('does not offer Archive on Pro, where nothing brings the project back', () => {
    renderSections({ isPro: true, project: { ...project, activity_status: 'inactive' } });
    expect(screen.queryByRole('button', { name: 'Archive project' })).toBeNull();
  });

  it('offers Unarchive for an archived project on either tier', () => {
    const onUnarchive = vi.fn();
    renderSections({ isPro: true, onUnarchive, project: { ...project, activity_status: 'locked' } });
    expect(screen.queryByRole('button', { name: 'Archive project' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Unarchive project' }));
    expect(onUnarchive).toHaveBeenCalledTimes(1);
  });
});

describe('ProjectOperationsSections — inside the panel', () => {
  it('Escape at the confirm step closes the dialog, not the whole panel', () => {
    const { onClose } = setup({
      children: <ProjectOperationsSections {...sectionProps({ isPro: true })} />,
    });
    fireEvent.click(screen.getByRole('button', { name: /^Delete project/ }));
    expect(screen.getByRole('alertdialog')).toBeTruthy();

    // The panel's listener is registered first and yields, because a dialog is
    // on screen; ConfirmDialog's own listener cancels itself.
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(onClose).not.toHaveBeenCalled();

    // With the dialog gone the panel is topmost again and takes the next press.
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('scopes its control ids so two instances cannot cross-wire', () => {
    render(
      <>
        <ProjectOperationsSections {...sectionProps()} />
        <ProjectOperationsSections {...sectionProps()} />
      </>,
    );
    const ids = screen.getAllByRole('checkbox', { name: 'Active' }).map((el) => el.id);
    expect(ids).toHaveLength(2);
    expect(new Set(ids).size).toBe(2);
    expect(ids.every(Boolean)).toBe(true);
  });
});
```

Five things in that block are load-bearing and easy to "tidy" into a failure.
Each was measured in this repo's own happy-dom 20.10.6 / RTL 14.3 / vitest 3.2.4
environment on 2026-09-10, not assumed:

- **`describedText`, not `getByText`.** `Checkbox` renders a bare
  `<button role="checkbox">` with the `aria-label` it is given, and an
  `aria-label` wins the accessible-name computation. A `getByText` assertion on
  the description would pass against markup a screen reader never reaches. This
  helper fails unless the wiring exists.
- **`getByLabelText(/type the project name/i)` resolves across the portal and
  across a `useId` id.** `ConfirmDialog` portals to `document.body`
  (`ConfirmDialog.tsx:129`), which `screen` still queries, and React 18.3.1's
  `useId` produces ids containing colons (`:r2:-delete-name`, measured). RTL
  resolves the label through `HTMLInputElement.labels`, not a CSS selector, so
  the colons are harmless — but a hand-written `document.querySelector('#'+id)`
  in a later edit would throw.
- **The first `fireEvent.click` on the disabled confirm button, before typing.**
  `ConfirmDialog.tsx:121` passes `disabled={confirmDisabled}`; the assertion that
  `onDelete` was *not* called is what pins the gate, rather than just asserting
  the attribute.
- **`fireEvent.click` on a native radio fires React's `onChange`** (measured), so
  no `user-event` dependency is needed — `@testing-library/user-event` is not a
  devDependency of this package.
- **Two full `ProjectOperationsSections` in one render for the id test.**
  `useId` is per-instance; a single render could not detect a static id.

---

- [ ] **Step 2: Run them and watch them fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx 2>&1 | tail -6
```

Expected — the file **collects** (Task 4's module exists and exports both
symbols), so these are assertion failures, **17 red of the 18 added**:

```
⎯⎯⎯⎯⎯⎯ Failed Tests 17 ⎯⎯⎯⎯⎯⎯⎯
 Test Files  1 failed (1)
      Tests  17 failed | 21 passed (38)
```

The 21 green are Task 6's 20 shell tests plus one of this task's that passes
**vacuously** against a component that renders nothing — *does not offer Archive
on Pro*, which asserts an absence. It becomes real in Step 4. If you see a
**collection** error (`Failed to resolve import
"../ProjectOperationsPanel.sections"`) instead, Task 4 has not landed — go back
to Step 0.

---

- [ ] **Step 3: Implement the sections**

Replace the whole of
`packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx` with
the following. **The `ProjectOperationsSectionsProps` block and its per-member
JSDoc are Task 4's, carried forward byte-for-byte** — contract §2 pins the type
surface and Task 4's hand-off forbids changing it. Everything else is new.

```tsx
import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import type { ActivityStatus, PriorityLevel, ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';
import { Checkbox } from '../primitives/Checkbox';
import { ConfirmDialog } from '../primitives/ConfirmDialog';

export interface ProjectOperationsSectionsProps {
  /** The project these controls act on. */
  project: ProjectSummary;
  /** The account tier. Free and paid tiers offer different lifecycle controls. */
  isPro: boolean;
  onSetActive(active: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  /** Rendered only on the Free tier; on paid tiers archiving is a one-way trip. */
  onArchive(): void;
  onUnarchive(): void;
  /** `purge` is true on the Free tier, matching what the row does today. */
  onDelete(purge: boolean): void;
  onLaunchArcheologyPreflight?(): void;
}

const PRIORITIES: Array<{ level: PriorityLevel; label: string; hint: string }> = [
  { level: 'none', label: 'Standard', hint: 'Fair-share scheduling.' },
  { level: 'boost', label: 'Boost', hint: 'Extra worker threads for this project.' },
  {
    level: 'exclusive',
    label: 'Exclusive',
    hint: 'Soft-holds other projects. Affects other projects, not just this one.',
  },
];

function Section({
  id,
  title,
  children,
}: {
  /** Set it when something inside needs `aria-labelledby` on this heading. */
  id?: string;
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="p-4 border-b border-border">
      <h3
        id={id}
        className="text-[11px] font-semibold uppercase tracking-wide text-text-subtle mb-3"
      >
        {title}
      </h3>
      {children}
    </section>
  );
}

/**
 * A labelled, described checkbox row.
 *
 * The design-system `Checkbox` is a bare button with an explicit `aria-label`
 * and no label or description props of its own, so the text lives here. An
 * `aria-label` wins the accessible-name computation outright, which means
 * adjacent prose is unreachable unless it is wired up — hence `aria-describedby`
 * rather than mere proximity.
 *
 * When the control is disabled the reason goes in the same described element,
 * so assistive tech gets it, and on the wrapper's `title`, so pointer users get
 * it. A panel that exists to explain itself can do better than a dead checkbox
 * with no stated reason.
 */
function ControlRow({
  id,
  label,
  description,
  checked,
  disabled = false,
  disabledReason,
  onCheckedChange,
}: {
  id: string;
  label: string;
  description: string;
  checked: boolean;
  disabled?: boolean;
  disabledReason?: string;
  onCheckedChange: (v: boolean) => void;
}) {
  const descriptionId = `${id}-desc`;
  const reason = disabled ? disabledReason : undefined;
  return (
    <div className="flex items-start gap-2.5" title={reason}>
      <Checkbox
        id={id}
        size="sm"
        checked={checked}
        disabled={disabled}
        onCheckedChange={onCheckedChange}
        aria-label={label}
        aria-describedby={descriptionId}
        className="mt-0.5"
      />
      <label
        htmlFor={id}
        className={cn('min-w-0', disabled ? 'cursor-not-allowed opacity-60' : 'cursor-pointer')}
      >
        <span className="block text-sm text-text">{label}</span>
        <span id={descriptionId} className="block text-xs text-text-muted">
          {description}
          {reason ? ` ${reason}` : ''}
        </span>
      </label>
    </div>
  );
}

/**
 * ProjectOperationsSections — the controls the project row gives up.
 *
 * Each one has an explicit name here instead of the row's overloaded glyphs: the
 * star becomes three named priority levels, and the bare toggle becomes a
 * labelled checkbox that says what it does.
 *
 * The tier rules are carried over from the row rather than reinvented. Delete
 * purges only on the Free tier; Active is dead while the Free tier's project is
 * the active one, and while any project is archived; Archive is offered only on
 * the Free tier, because on paid tiers nothing else brings the project back;
 * and a stale archived status on a paid tier is read as merely inactive, the
 * same normalisation the row performs.
 *
 * Auto-build is reported, never edited. The saved preference is shown with the
 * name of the switch that owns it, because nothing here starts or stops a
 * watcher.
 *
 * Control ids are derived from `useId()` so that several instances in one
 * document — a Storybook docs page, or a future split view — cannot cross-wire
 * their labels.
 */
export function ProjectOperationsSections({
  project,
  isPro,
  onSetActive,
  onSetPriority,
  onArchive,
  onUnarchive,
  onDelete,
}: ProjectOperationsSectionsProps) {
  const uid = useId();
  const [confirming, setConfirming] = useState<'archive' | 'delete' | null>(null);
  const [typed, setTyped] = useState('');
  const nameInputRef = useRef<HTMLInputElement>(null);

  // ConfirmDialog gives the dialog its role and description; it does not move
  // focus into an arbitrary child, so the typed gate is focused here.
  useEffect(() => {
    if (confirming === 'delete') nameInputRef.current?.focus();
  }, [confirming]);

  // ProjectList.tsx:48-51 — on Pro there are no locked projects, only
  // active/inactive; a stale `locked` from a race is forced to `inactive`.
  const rawStatus: ActivityStatus = project.activity_status ?? 'active';
  const status: ActivityStatus = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;

  // Archived-ness reads the RAW value on purpose. The normalisation above is a
  // display convention for the activity control; is_project_archived() is
  // checked before the tier branch server-side
  // (services/project_helpers.py:249-250), so a Pro project reporting `locked`
  // really is archived and must keep a reachable way back.
  const archived = rawStatus === 'locked';

  // ProjectList.tsx:57, computed on the normalised status.
  const activeDisabled = (!isPro && status === 'active') || status === 'locked';
  const activeReason =
    status === 'locked'
      ? 'This project is archived — unarchive it first.'
      : 'Cannot deactivate active project on Free tier; activate another project to swap.';

  const priority = project.priority_level ?? 'none';
  const autoBuild = project.auto_rebuild_enabled ?? false;
  const priorityHeadingId = `${uid}-priority`;

  const closeConfirm = () => {
    setConfirming(null);
    setTyped('');
  };

  return (
    <>
      <Section title="Background tasks">
        <div className="flex flex-col gap-3">
          <ControlRow
            id={`${uid}-active`}
            label="Active"
            description="Run builds and keep this project's index in sync."
            checked={status === 'active'}
            disabled={activeDisabled}
            disabledReason={activeReason}
            onCheckedChange={onSetActive}
          />

          {/*
            Read-only on purpose. config.auto_rebuild.enabled is persisted
            intent: nothing in src/prep starts a watcher from it, and the
            dashboard arms watchers from the global prep_index_auto_rebuild flag
            instead (useTraceSystem.ts:136 -> useProjectManager.ts:381). A
            per-project checkbox writing this key would change nothing the user
            can see, and on a reverse-engineering project the PUT is rejected
            outright (crud.py:376-382, AUTO_REBUILD_NOT_ALLOWED).
          */}
          <div className="flex items-start gap-2.5">
            <span
              aria-hidden="true"
              className={cn(
                'mt-1.5 w-2 h-2 rounded-full shrink-0',
                autoBuild ? 'bg-success' : 'bg-text-subtle',
              )}
            />
            <div className="min-w-0">
              <span className="block text-sm text-text">Auto-build on file change</span>
              <span className="block text-xs text-text-muted">
                {autoBuild
                  ? 'Auto-build is configured for this project.'
                  : 'Auto-build is not configured for this project.'}{' '}
                Change it in Settings &rarr; Trace &amp; Indexing &rarr; Live Updates.
              </span>
            </div>
          </div>
        </div>
      </Section>

      <Section id={priorityHeadingId} title="Scheduler priority">
        <div role="radiogroup" aria-labelledby={priorityHeadingId} className="flex flex-col gap-2">
          {PRIORITIES.map(({ level, label, hint }) => {
            const hintId = `${uid}-priority-${level}-desc`;
            return (
              <label key={level} className="flex items-start gap-2 cursor-pointer">
                <input
                  type="radio"
                  name={`${uid}-priority-group`}
                  aria-label={label}
                  aria-describedby={hintId}
                  checked={priority === level}
                  onChange={() => onSetPriority(level)}
                  className="mt-1 accent-primary"
                />
                <span className="min-w-0">
                  <span className="block text-sm text-text">{label}</span>
                  <span id={hintId} className="block text-xs text-text-muted">
                    {hint}
                  </span>
                </span>
              </label>
            );
          })}
        </div>
      </Section>

      <Section title="Lifecycle">
        <div className="flex flex-col gap-2">
          {archived ? (
            <Button variant="outline" size="sm" onClick={onUnarchive} className="justify-start">
              Unarchive project
            </Button>
          ) : (
            !isPro && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setConfirming('archive')}
                className="justify-start"
              >
                Archive project
              </Button>
            )
          )}

          <Button
            variant="outline"
            size="sm"
            onClick={() => setConfirming('delete')}
            className="justify-start text-error border-error/40 hover:bg-error/10"
          >
            {isPro ? 'Delete project…' : 'Delete & purge index…'}
          </Button>
        </div>
      </Section>

      <ConfirmDialog
        open={confirming === 'archive'}
        title="Archive project?"
        description="Locks the project and stops its builds. The index stays on disk — select the project in the list to bring it back."
        warning=""
        confirmLabel="Archive"
        variant="default"
        onCancel={closeConfirm}
        onConfirm={() => {
          closeConfirm();
          onArchive();
        }}
        testId="project-archive-confirm"
      />

      <ConfirmDialog
        open={confirming === 'delete'}
        title="Delete project?"
        description={
          isPro
            ? 'This removes the project from SourcePrep. Its index files stay on disk.'
            : 'This removes the project and deletes its index from disk. Archiving instead locks the project and keeps the index.'
        }
        confirmLabel="Delete"
        confirmDisabled={typed !== project.name}
        onCancel={closeConfirm}
        onConfirm={() => {
          closeConfirm();
          onDelete(!isPro);
        }}
        testId="project-delete-confirm"
      >
        <label className="block text-xs text-text-muted" htmlFor={`${uid}-delete-name`}>
          Type the project name to confirm
        </label>
        <input
          id={`${uid}-delete-name`}
          ref={nameInputRef}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          className="mt-1 w-full px-2 py-1 text-sm rounded border border-border bg-background text-text"
        />
      </ConfirmDialog>
    </>
  );
}
```

Why each non-obvious line is what it is — verified against the tree, not assumed:

- **`onDelete(!isPro)`** — contract §7, reproducing `ProjectList.tsx:116`
  (`onDelete?.(!isPro); // purge if not pro`). The trigger label branches the
  same way `ProjectList.tsx:121` does, and the confirmation description branches
  with it: on Pro the copy must not claim a disk purge, because
  `core/project_registry.py:376-388` only `shutil.rmtree`s when `purge` is true.
  `crud.py:676-682` already forces `purge=True` below Monthly, so sending `false`
  from a Free client would be harmless — and sending `true` from a Pro client is
  the only way to lose the index. The flag is therefore never hardcoded.
- **`activeDisabled = (!isPro && status === 'active') || status === 'locked'`** —
  contract §7, byte-for-byte the predicate at `ProjectList.tsx:57`, computed on
  the normalised status so a stale `locked` on Pro does not dead-lock the control.
  On Free, `get_project_activity_status` never reads `config.active` at all
  (`services/project_helpers.py:252-259`) — it returns the slot map — so an
  unguarded uncheck would cancel running pipelines
  (`useProjectManager.ts:543-547`), bump `updated_at` through `touch`, and then
  snap back on the next refresh.
- **`archived = rawStatus === 'locked'`, not `status`** — the deliberate
  asymmetry. `is_project_archived()` is checked *before* the tier branch
  server-side, so Pro projects do sit in `locked`; if this read the normalised
  value, Unarchive would be unreachable on exactly the tier that has no other way
  back.
- **Archive gated on `!isPro`** — contract §7, reproducing `ProjectList.tsx:96`.
- **Both confirmations are `ConfirmDialog`** — contract §8. It brings
  `role="alertdialog" aria-modal aria-labelledby aria-describedby`
  (`ConfirmDialog.tsx:85-88`), the documented `children` slot for a typed-confirm
  input (`:28`), `disabled={confirmDisabled}` on the confirm button (`:121`), and
  a portal at `z-[9999]` (`:75`, `:129`). It is also what makes Task 6's Escape
  guard work: the dialog's `role="alertdialog"` is what the panel stands down for.
- **`warning=""` on the archive dialog** — `ConfirmDialog.tsx:42` defaults
  `warning` to "This action cannot be undone.", which is false for archive: the
  Unarchive control beside it is the way back. An empty string renders nothing
  (`:102`, `{warning && …}`).
- **`variant="default"` on the archive dialog, and the delete dialog left on its
  `destructive` default** — contract §10 records that the dashboard's Tailwind
  config maps no `destructive` colour, so the delete dialog's confirm button is
  unstyled in the shipped app. That is a shared-primitive defect the contract
  explicitly defers; the archive dialog opts into `default` (`bg-primary`, mapped
  in both configs) because archive is not the irreversible one. TODO row below.
- **`text-error border-error/40 hover:bg-error/10`** — contract §10. Verified by
  compiling this file's classes through `src/prep/dashboard/tailwind.config.js`:
  `.text-error`, `.border-error\/40`, `.hover\:bg-error\/10`, `.bg-success`,
  `.bg-text-subtle`, `.text-text-subtle`, `.accent-primary`, `.bg-surface`,
  `.border-border` and `.bg-background` are all emitted; nothing named
  `destructive` is.
- **`accent-primary` on the radios** — Tailwind's `accentColor` utility defaults
  to the theme palette, so this compiles to `accent-color: hsl(var(--primary))`
  under **both** configs (emitted in the probe above). It is not an escape from
  the token pipeline.
- **`aria-label` kept on each radio, with `aria-describedby` added** — dropping
  the label would fold the hint into the accessible *name* and then repeat it as
  the description. The redundant `role="radio"` on a native input is gone; the
  wrapping `role="radiogroup"` stays because it is what carries the group's name,
  and it is named by the section heading rather than by a duplicate string.
- **`name={`${uid}-priority-group`}`** — a bare `name="priority"` is a
  document-global radio group in an app that renders other forms. The scoping
  reason that actually bites is roving tab order and arrow-key selection across
  instances, not cross-clearing.
- **`useId()` for every id a `<label htmlFor>` resolves** — contract-independent
  correctness: `<label htmlFor>` resolves to the *first* matching id in the
  document, so two instances with static ids cross-wire. React 18.3.1's `useId`
  produces ids containing colons, which is fine for `getElementById` and for
  RTL's label resolution (measured) but would break a hand-written
  `querySelector('#'+id)`.
- **`onLaunchArcheologyPreflight` is not destructured** — it is optional on the
  interface, Task 11 owns the section that consumes it, and an unused destructured
  binding is a `noUnusedLocals` build failure, not a warning.
- **`cn` is called twice** — the disabled label and the auto-build dot.
  `packages/ui/tsconfig.json:15-16` sets `noUnusedLocals`/`noUnusedParameters`, so
  if a later edit removes the last `cn(` call it must remove the import with it.

---

- [ ] **Step 4: Run them and watch them pass**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx 2>&1 | tail -3
```

Expected — **+18 tests in this file**, all green, on top of Task 6's 20:

```
 Test Files  1 passed (1)
      Tests  38 passed (38)
```

---

- [ ] **Step 5: Verify all three gates against the Step 0 recording**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected: **the same file count** as your Step 0 recording — this task creates no
test file — and exactly **+18 tests**, with **0 failures**. Nothing else may
move: the only component this task changes had no consumers before it, and Task
4's `navigationExports.test.ts` imports it as a namespace and asserts
`typeof … === 'function'`, which an implemented component satisfies exactly as
the stub did.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "tsc exit=$?"
```

Expected — contract §1, unchanged: `tsc exit=0`, no output. This is the gate
vitest cannot be: it transpiles with esbuild and never typechecks, so Steps 2–4
would go green on a package that no longer compiles. Three specific hazards it
catches here:

1. A `noUnusedLocals` / `noUnusedParameters` orphan. The stub's `_props` must be
   **replaced** by the destructuring list, not left beside it; every import above
   — `useEffect`, `useId`, `useRef`, `useState`, `ReactNode`, `ActivityStatus`,
   `PriorityLevel`, `ProjectSummary`, `cn`, `Button`, `Checkbox`, `ConfirmDialog`
   — is used, so removing any one of them, or keeping one a later edit no longer
   needs, fails the build.
2. A member added, renamed or dropped on `ProjectOperationsSectionsProps`, which
   would break Task 4's barrel re-export of the type and Task 4's export test.
3. `nameInputRef` typed as `HTMLInputElement` — a mistyped ref is a compile
   error, not a silent runtime no-op.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep "error TS" | sort
```

Expected — contract §1's baseline, **exactly these six lines, unchanged**:

```
src/hooks/useEnrichment.ts(110,5): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(111,5): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(285,9): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(286,9): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(657,7): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
src/hooks/useEnrichment.ts(658,7): error TS2322: Type 'string | null | undefined' is not assignable to type 'string | undefined'.
```

Worth running even though no file under `src/prep/dashboard` is touched:
`src/prep/dashboard/tsconfig.json:20-21` maps
`"@prep/ui": ["../../../packages/ui/src/index.ts"]`, so the dashboard typechecks
`packages/ui` **source**, and this file is inside that program. A seventh line, or
any error outside `useEnrichment.ts`, means this task broke something downstream.

---

- [ ] **Step 6: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx \
        packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
git commit -m "feat(ui): operations panel content, with the row's tier rules carried over

Fills in the sections interface pin with the controls the project row gives up.
The star's three meanings become three named priority levels, each with its hint
wired through aria-describedby so the Exclusive warning - the one piece of copy
that says a choice affects other projects - is reachable and not merely visible.
The bare toggle becomes a labelled checkbox that states what activation does:
run builds and keep the index in sync, which is what config.active actually
gates.

The tier semantics are preserved rather than flattened. Delete purges only on
Free, matching ProjectList.tsx:116, so a paid-tier delete no longer starts
destroying a built index; the trigger label and the confirmation copy branch
with the flag, because on Pro the index files stay on disk. Active is dead while
the Free tier's project is the active one and while any project is archived,
matching ProjectList.tsx:57 computed on the same normalised status as :48-51.
Archive stays Free-only, matching ProjectList.tsx:96. An Unarchive control is
added because is_project_archived() is checked before the tier branch, so a
paid-tier project can already be sitting in 'locked' with no way back.

Both lifecycle actions are confirmed through the shared ConfirmDialog rather
than a hand-rolled div: delete behind a typed project name, archive behind a
plain confirm that states the trade-off the row's deleted copy used to carry.
That brings role=alertdialog, the described warning and a focused input with it,
and it is what lets the panel's Escape handler stand down - the panel already
yields to any open dialog, so Escape over a half-typed name cancels the
confirmation instead of discarding the panel.

Auto-build is reported, never edited. Nothing in src/prep starts a watcher from
config.auto_rebuild.enabled and the dashboard arms watchers from a separate
global flag, so a per-project checkbox would have been a control that does
nothing - and on a reverse-engineering project the write is refused outright.
The panel shows the saved preference and names the switch that owns it.

Control ids come from useId so several instances in one document cannot
cross-wire their labels, and the radio group name is scoped with them.
Destructive affordances use 'error', which the dashboard's Tailwind config maps,
rather than 'destructive', which it does not.

+18 tests in the panel's test file: the four Active cases including both guards
and the paid-tier normalisation, the described-by wiring for the checkbox and
for the Exclusive radio, the read-only auto-build report, the three priority
cases, both delete tiers with the purge flag asserted per tier, focus into the
typed gate, the archive confirmation and its Free-only gate, Unarchive, Escape
precedence at the confirm step, and id scoping across two instances."
```

---

### Hand-offs this task creates

Each is a compile error, a red test, or a defect the later task cannot see from
its own file.

1. **Task 8 — the `ops` object must carry `isPro` and `onUnarchive`, and must not
   carry `onSetAutoBuild`.** `ProjectOperationsSectionsProps` requires
   `project, isPro, onSetActive, onSetPriority, onArchive, onUnarchive, onDelete`
   (contract §2). `isPro` is already in scope at the wiring site
   (`App.tsx:191`, passed to `<ProjectList>` at `:1253`), and
   `handleUnarchiveProject` already exists (`useProjectManager.ts:323-332`) and is
   already destructured in `App.tsx:241` — so neither needs a new handler. Leave
   `onDelete: (purge) => handleDeleteProject(id, purge)` exactly as it is: the
   component supplies the correct flag. Do **not** add a `handleSetAutoBuild`;
   there is no callback for it to land on.
2. **Task 8 — the panel takes no operation callbacks.** Contract §2 and frozen
   Task 6: the composition is
   `<ProjectOperationsPanel open project onClose>{<ProjectOperationsSections … />}</ProjectOperationsPanel>`.
   Passing `onSetActive` and friends to the panel is a TS2322 on an excess JSX
   attribute, not a warning.
3. **Task 11 — add `onLaunchArcheologyPreflight` to the destructuring list in the
   same edit that consumes it.** It is on the interface already (Task 4), and it
   is deliberately absent from this task's destructure because an unused binding
   fails the build. `ArcheologyPreflightModal` renders `role="dialog"`, which the
   panel's Escape guard already honours, so no suppression prop is needed.
4. **Task 11 — the new section goes beside the three here, not inside one**, and
   it must keep using `uid` for any id a `<label htmlFor>` resolves.
5. **Task 12 — this file is safe for the public Storybook bundle.** Every JSDoc
   block above is free of `file:line` citations and design-review history, because
   Storybook renders component JSDoc in the docs page and prop JSDoc in the
   Controls panel even with autodocs off; the citations live in `//` comments
   inside function bodies, which Storybook does not render. The `useId` scoping
   is what makes a multi-story autodocs page behave — do not "simplify" it back to
   static ids when writing the stories.
6. **Final verification — two by-hand checks these unit tests cannot make.**
   (a) *On the Free tier, the Active checkbox is visibly dead and its reason is
   readable without hovering.* (b) *The delete confirmation's confirm button is
   visually distinguishable from Cancel in the running app* — it is not today,
   for the `destructive` reason in T7-TODO-1, and it is the single
   highest-consequence control in the panel.

### TODO rows this task files rather than fixes

| id | row |
|---|---|
| **T7-TODO-1** | `ConfirmDialog`'s confirm button defaults to `variant="destructive"` (`ConfirmDialog.tsx:45`), and `src/prep/dashboard/tailwind.config.js` maps no `destructive` colour — so in the shipped app the Delete button is a transparent rectangle with inherited text colour, sitting in the same `flex gap-2` row as the ghost Cancel beside it. The dialog's own chrome (`border-error/30`, `bg-error/10`, `text-error`) *is* mapped and still reads as dangerous. Contract §10 defers this deliberately: it is a shared primitive with consumers outside this plan. The fix belongs in the dashboard Tailwind config (add `destructive`, `input`, `secondary`, `accent`, and `primary.foreground`), not in a component. |
| **T7-TODO-2** | **The two auto-build switches are unrelated.** `config.auto_rebuild.enabled` is per-project persisted intent, written by Settings → Trace & Indexing → "Live Updates" (`TraceIndexing.tsx:192`); `prep_index_auto_rebuild` is a **global** localStorage flag and is the one that actually starts a watcher (`useTraceSystem.ts:136` → `useProjectManager.ts:381`), alongside `auto_config.fastSync`. Until they are reconciled, no surface can offer a per-project auto-build *control* honestly, which is why this panel only reports. Reconciling them is also the prerequisite for the row indicator ever meaning "a watcher is running for this row". |
| **T7-TODO-3** | **Settings edits do not reach the panel.** `handleSaveConfig` persists `auto_rebuild` but Task 2's reconciliation of `projects[]` is what keeps the row indicator fresh; the panel reads the same summary field, so anything that writes `config.auto_rebuild.enabled` without refreshing `projects[]` leaves this report stale for the rest of the session. Worth a single audit of every writer once the switch above is reconciled. |
| **T7-TODO-4** | **A `Radio` / `RadioGroup` primitive** for `packages/ui/src/components/primitives`, so the scheduler-priority group stops being the one place in the package that styles a native input directly. Not a prerequisite: `accent-primary` compiles correctly in both Tailwind configs, and native radios carry roving tab order and arrow-key selection that a `role="radio"` button group would have to reimplement. |
| **T7-TODO-5** | **The panel's Active description asserts nothing about MCP, deliberately.** The founder directive asks for "active MCP" per project — connected clients, exposed tools, index freshness — and no signal for it exists: the only MCP routes are `/mcp/config`, `/mcp/sse`, `/mcp/message`, `packages/ui/src/api/client.ts` has no MCP method, and the daemon's session registry is not project-scoped. `config.active` gates builds and syncing (`project_helpers.py:276-285`, "Activate this project to resume builds and syncing"), and the copy says only that. Per-project attribution, not an endpoint, is the hard part. |
| **T7-TODO-6** | `ProjectOperationsPanel` and `ProjectOperationsPanel.sections` could be one component with one props interface — there is exactly one call site, and the split costs a duplicated contract that can drift. Declined here because contract §2 and §3 name both modules and Task 4 has already shipped and exported both; revisit when the panel's contents next change shape. |

---

## Task 8: Wire the panel into the app

Three seams, one commit: the row's operations **trigger**, one dedicated **write
path** in `useProjectManager`, and the **`App.tsx` wiring** that binds them to
the shell Task 5 opened and the components Tasks 4/6/7 built.

**What this task consumes from the seven frozen tasks before it**

- **Task 1** renumbered `ProjectList.tsx` (303 → **314** lines). Every citation of
  that file below uses Task 1's post-edit numbers. One correction to Task 1's own
  ledger, which this task depends on being right: Task 1 lists "the row wrapper
  `:72-84`" as *unmoved*, but its `:77` edit inserts six comment lines **inside**
  that wrapper, so only `:72-76` is unmoved. Post-Task-1 the wrapper's tail is
  `onClick={handleClick}` `:86`, `role="button"` `:87`, `tabIndex={0}` `:88`,
  `onKeyDown=…` `:89`, `>` `:90`. Verified against Task 1's own arithmetic: it
  puts `{isLocked && (` at `:142` (`:136` + 6), so `:78` → `:84` and `:83` → `:89`.
- **Task 2** exported `toProjectSummary`, added `auto_rebuild_enabled` and
  `status_known` to `ProjectSummary`, gave the dashboard a `vitest.config.ts` and
  an `npm test -w code-index-dashboard` script, and grew
  `useProjectManager.ts` 715 → **734** lines. Task 2 is the **sole owner** of the
  `handleSaveConfig` + `await refreshProjects()` edit (contract §3): this task
  does not repeat it.
- **Task 4** performed the **single** replacement of `packages/ui/src/index.ts:131-132`
  and owns those lines (contract §3). Every symbol this task imports from
  `@prep/ui` is already exported. This task **verifies** the barrel and never
  edits it.
- **Task 5** added `AppShellProps.overlay?: ReactNode`, rendered as a sibling of
  `<main>` inside a new `relative` content-region div, so an
  `absolute inset-y-0 left-0` overlay spans the canvas only and leaves the tab
  strip clickable.
- **Task 6** implemented the shell: `open`/`project`/`onClose`/`className`/`children`
  and nothing else, `if (!open) return null`, the Escape effect in contract §8's
  final form, **and the return-focus-to-the-opener cleanup**. Focus restoration
  is done; this task does not re-file it.
- **Task 7** implemented the sections against contract §2's props: required
  `isPro`, `onSetActive`, `onSetPriority`, `onArchive`, `onUnarchive`,
  `onDelete(purge)`, optional `onLaunchArcheologyPreflight`. **There is no
  `onSetAutoBuild`** — auto-build is a read-only report (contract §6).

### Where this departs from the pass-3a draft of this task, and why

| # | The draft had | The authority | Resolution |
|---|---|---|---|
| 1 | `handleSetAutoBuild` in `useProjectManager`, wired as `onSetAutoBuild` | Contract §6: "No `onSetAutoBuild`, no `handleSetAutoBuild`"; contract §2's `ProjectOperationsSectionsProps` has no such member | **Deleted outright.** No handler, no wiring, no TODO about wiring it. `ProjectSettingsPanel.tsx:427` and Settings → Trace & Indexing already own the field, and the backend refuses the write for `pipeline_mode: 'reverse_engineer'` (`api/routers/projects/crud.py:376-383`). |
| 2 | `<ProjectOperationsPanel … {...ops}>` with a bound `ops` object spread into **both** components | Contract §2: "The shell declares ONLY what it reads. No operation callbacks on the shell. **No spreading `ops` into it.**" | The shell gets `open`, `project`, `onClose` and `children`. The five callbacks are written out on `<ProjectOperationsSections>`, which is the only thing that reads them. |
| 3 | no `onUnarchive` in the wiring | Contract §2 makes `onUnarchive()` **required** on the sections; contract §7: "Unarchive is how a locked project comes back — the panel must offer it" | Added. `handleUnarchiveProject` is already destructured in `App.tsx:241`. |
| 4 | Step 0 conditionally replaced `packages/ui/src/index.ts:131-132`, and Step 8 staged that file | Contract §3: those two lines are **Task 4's**, "one replacement", everyone else "must not re-edit" | The barrel step is now a **read-only guard**: grep it, and if a name is missing, stop — Task 4 is broken, and the repair belongs there. `packages/ui/src/index.ts` is not in this task's `git add`. |
| 5 | Step 5c added `refreshProjects()` to `handleSaveConfig` | Contract §3: that edit is **Task 2's**, "Task 8 must not repeat the edit" | **Deleted.** It is already in the tree when this task starts. |
| 6 | "No `selectedProject` in any new dependency array" — the new handlers depended on `selectedProjectId` instead, and the memo stayed at its old position | Contract §12: "**Hoist the `selectedProject` memo to just after `selectedProjectId` (`:110`) before any handler references it in a dep array.**" | The hoist is performed (Step 5a), and `handleSetPriority` then names `selectedProject` in its deps. Obeying §12 by moving the declaration is strictly better than obeying it by avoidance: it closes the trap for Tasks 9-12 as well, and it keeps the new handler a line-for-line sibling of `handleCyclePriority`. |
| 7 | the row kept `role="button" tabIndex={0} onKeyDown`, with a `e.currentTarget !== e.target` guard bolted on | Contract §9: "The row must stop being a `<div role="button" tabIndex={0} onKeyDown>` that contains buttons. Make the row's **name a real `<button>`** for selection and drop `role="button"` from the wrapper, so the trigger is a sibling, not a nested control." | The restructure is done **here**, in the commit that adds the trigger, so the nested-interactive violation never exists in the tree. Contract §9 assigns no owner; this is the task whose trigger creates the problem. |

### Findings dispositions (`findings/task-8.md`, 36 findings)

- **2, 5, 7, 8, 9, 10, 19 — [CRITICAL] `selectedProject` / `selectedProjectId` read
  in a dependency array before its declaration.** One defect reported seven ways.
  **Adopted via contract §12.** Step 5a hoists the memo to just after
  `selectedProjectId`; Step 6 anchors the `App.tsx` effect **after** the
  `useProjectManager` destructure at `:247`, never beside the `useState` at
  `:129`. Step 7 typechecks the dashboard, which is the gate that catches a
  `TS2448` — the draft's Step 7 only ran `packages/ui`, which does not contain
  either file.
- **1, 6 — [CRITICAL] the new components never reach `packages/ui/src/index.ts`.**
  **Adopted, relocated.** Contract §3 gives the fix to Task 4, which shipped it.
  Step 0 keeps the guard so a regression fails here instead of at `npm run dev`.
- **3 — [CRITICAL] the panel's delete always purges.** **Adopted, in Task 7.**
  `onDelete(!isPro)` is decided inside the sections (contract §7); this task
  passes the flag straight through and hardcodes nothing.
- **11, 12, 14, 17, 18, 26 — [CRITICAL/HIGH/MEDIUM] the Active checkbox drops the
  Free-tier and locked guards.** **Adopted, in Task 7**, which computes
  `(!isPro && status === 'active') || status === 'locked'` on the normalised
  status. This task's obligation is to supply the input, and Step 6 passes
  `isPro={isPro}` explicitly.
- **24, 29 — [HIGH/MEDIUM] locked projects lose every operation; every operation
  costs a project switch.** **Adopted** as contract §8: the trigger renders on
  every row that gets a handler, and the panel binds to `opsProjectId`.
- **15 — [HIGH] the trigger is a `<button>` inside `role="button"`, and the row's
  keydown double-fires.** **Adopted in full, the preferred branch**, as contract
  §9 requires. Step 3(e) and 3(f).
- **20, 23, 31 — [HIGH/MEDIUM] the priority write loses its success-path
  `refreshProjects()`.** **Adopted.** `handleSetPriority` keeps it, matching
  `useProjectManager.ts:670` (`handleCyclePriority`), `:609`
  (`handleToggleStar`) and `:572` (`handleToggleActive`, whose comment there
  reads "Refresh to ensure we have the authoritative state") — post-Task-2
  numbering throughout.
- **25 — [MEDIUM] a third editor for `config.auto_rebuild`.** **Adopted by
  deletion** — contract §6 removes the control entirely. Its part (3), the stale
  `projects[]` after a Settings save, is **Task 2's**, already in the tree.
- **36 — [LOW] archiving auto-reselects the project just archived.** **Adopted.**
  Step 5b filters the auto-select effect to selectable projects. The other half
  of that finding — swap Archive for Unarchive when locked — is Task 7's, and it
  is implemented there.
- **16, 30, 35 — [HIGH/MEDIUM/LOW] focus is never returned to the trigger.**
  **Adopted, in Task 6**, whose effect captures `document.activeElement` on open
  and restores it in cleanup, guarded by `isConnected`. Nothing left here.
- **32, 33, 35 — [LOW] `aria-controls` dangles.** **Adopted** as contract §8: no
  `aria-controls` anywhere, `aria-expanded` alone. Step 1 pins its absence.
- **4, 13, 21, 28 — [CRITICAL/HIGH/MEDIUM] Task 9 orphans `handleToggleStar`,
  `handleCyclePriority`, `exclusiveProjectId` and the story that passes
  `onCyclePriority`.** **Acknowledged, declined here.** All four are still live
  at the end of this task (`App.tsx:1266-1268` post-Task-8 and
  `FullDashboard.stories.tsx:1436`), so removing anything would break the build
  in the other direction. Step 6(c) keeps them and says so. Handing Task 9 the
  full sweep list is this task's last section.
- **22 — [HIGH] merge the shell and the sections into one component.**
  **Declined**: contract §2 freezes both interfaces and Tasks 4/6/7 shipped them.
- **27 — [MEDIUM] the auto-build checkbox 400s on a reverse-engineering project.**
  **Moot** — there is no auto-build control (contract §6).
- **34 — [LOW] static ids collide across Storybook stories.** **Adopted, in Task 7**
  (`useId()` for every `htmlFor` target).

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectList.tsx` — post-Task-1 lines `4`, `22`, `40`, `46`, `86-89`, `205-207`, `210`, `259`, `286`
- Create: `packages/ui/src/components/navigation/__tests__/ProjectList.trigger.test.tsx`
- Modify: `src/prep/dashboard/src/hooks/useProjectManager.ts` — post-Task-2 lines `110`, `253-258`, `675`, `679-683`, `725`
- Modify: `src/prep/dashboard/src/App.tsx` — lines `10`, `129`, `243`, `266`, `1253`, `1270`

**Not touched, on purpose:** `packages/ui/src/index.ts` and
`packages/ui/src/components/navigation/index.ts` (Task 4, contract §3);
`ProjectOperationsPanel.tsx` and `ProjectOperationsPanel.sections.tsx` (Tasks 6
and 7 — including the Escape effect, contract §3); every `*.stories.tsx`
(Task 12, contract §3); `handleSaveConfig` (Task 2, contract §3).

**Nothing is orphaned.** This task removes exactly three lines of existing code —
`role="button"`, `tabIndex={0}` and the wrapper's `onKeyDown` — and none of them
is a binding: no import, parameter, prop or local loses its last reader. The only
prop-shaped change is *additive* (two optional props on each of
`ProjectListProps` and `ProjectListItemProps`), so the three existing
`<ProjectList>` call sites — `src/prep/dashboard/src/App.tsx:1227`,
`packages/ui/src/stories/navigation/AppShell.stories.tsx:37,67`,
`packages/ui/src/stories/dashboard/FullDashboard.stories.tsx:1427` — compile
unchanged. Both workspaces have `noUnusedLocals` and `noUnusedParameters` on
(`packages/ui/tsconfig.json:15-16`, `src/prep/dashboard/tsconfig.json:15-16`),
and Step 7 is where that is proved.

---

- [ ] **Step 0: Record the contract §1 baselines, and confirm the four frozen facts this task stands on**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output.** Tasks 1-7 are committed; nothing is half-applied.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1: **`exit=0`, no output.** `packages/ui` is clean at the
merge-base and has stayed clean through Tasks 1 and 3-7. Any error here at the
end of this task is this task's.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected — contract §1: **`6`**, every one of them `TS2322` in
`src/hooks/useEnrichment.ts` at lines 110, 111, 285, 286, 657 and 658
(`Type 'string | null | undefined' is not assignable to type 'string | undefined'`).
The command exits 1 because `grep -c` found matches; the `tsc` process itself
exits 2. **"No errors" is false for this workspace.** The gate is "exactly those
six, and nothing else", and Step 7 states it that way.

Now the four frozen facts. Each is a one-line check; a failure means an earlier
task regressed and the repair belongs *there*, not here.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
grep -c 'ProjectOperationsPanel\|ProjectOperationsSections' packages/ui/src/index.ts
grep -n 'overlay?: ReactNode' packages/ui/src/components/navigation/AppShell.tsx
grep -c 'onSetAutoBuild' packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx
grep -n 'await refreshProjects()' src/prep/dashboard/src/hooks/useProjectManager.ts | head -4
```

Expected, in order:

1. **`2`** — Task 4 named both components on `packages/ui/src/index.ts:131` and
   both `*Props` on `:132`. That barrel is an explicit named re-export list, not
   `export * from './components/navigation'`, which is why Step 6's `@prep/ui`
   import resolves. **If this prints `0`, stop** — Task 4's replacement was lost,
   and re-adding it here would violate contract §3.
2. one hit — Task 5's slot exists.
3. **`0`** — contract §6. There is no auto-build callback anywhere in this plan,
   and this task must not invent one.
4. four hits, one of them inside `handleSaveConfig` — Task 2's reconciliation is
   already in the tree, so Step 5 does not repeat it.

---

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/ProjectList.trigger.test.tsx`.
The `__tests__/` directory already exists — Task 1 created it, and Task 4 added
two more files to it. DOM-render pattern per
`archeology/__tests__/ArcheologyPreflightModal.test.tsx:10-11`;
`packages/ui/vitest.config.ts:14` sets `globals: false`, so every helper is
imported, and `afterEach(cleanup)` is the house convention because nothing
auto-cleans between tests without globals.

```tsx
/**
 * Task 8 — the operations trigger, and the row restructure it forces.
 *
 * Two things are pinned here.
 *
 * 1. THE TRIGGER IS ON EVERY ROW (contract §8). A trigger gated on `selected`
 *    would strand archived projects: `ProjectList.tsx:75-85` early-returns from
 *    handleClick for `isLocked && !isPro` and calls `onUnarchive()` instead of
 *    `onClick()`, so a locked row can never become the selected row on the Free
 *    tier. The row's always-visible `×` (`:277-288`, deliberately NOT
 *    hover-gated when locked) is an archived project's only other affordance,
 *    and Task 9 removes it. Hence `Beta` below is locked on purpose.
 *
 * 2. THE ROW IS NO LONGER A role="button" CONTAINING BUTTONS (contract §9).
 *    Interactive content inside `role="button"` is invalid ARIA, and it was
 *    concretely wrong: with focus on a nested control, Enter or Space fired the
 *    row's own `onKeyDown` (`stopPropagation` on a click handler does not
 *    intercept a keydown) as well as the control's default activation. The name
 *    is now a real <button> and the wrapper carries no role, no tabIndex and no
 *    key handler.
 *
 * There is deliberately NO aria-controls (contract §8): the panel does
 * `if (!open) return null`, so the IDREF would dangle for the whole closed
 * state and fail axe's `aria-valid-attr-value`. `aria-expanded` alone is the
 * house pattern — `PanelPicker.tsx:77`, `RebuildDropdown.tsx:104`,
 * `FolderTreePanel.tsx:42`; there is not one first-party `aria-controls` in the
 * package.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { ProjectList, type ProjectListProps } from '../ProjectList';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

const projects: ProjectSummary[] = [
  {
    id: 'p1',
    name: 'Alpha',
    path: '/a',
    mode: 'standalone',
    status: 'fresh',
    activity_status: 'active',
    priority_level: 'none',
    auto_rebuild_enabled: false,
    status_known: true,
  },
  {
    id: 'p2',
    name: 'Beta',
    path: '/b',
    mode: 'standalone',
    status: 'pending',
    activity_status: 'locked',
    priority_level: 'none',
    auto_rebuild_enabled: true,
    status_known: false,
  },
];

function setup(over: Partial<ProjectListProps> = {}) {
  const onToggleOperations = vi.fn();
  const onProjectSelect = vi.fn();
  const view = render(
    <ProjectList
      projects={projects}
      selectedProjectId="p1"
      onProjectSelect={onProjectSelect}
      onAddProject={vi.fn()}
      onToggleOperations={onToggleOperations}
      operationsProjectId={null}
      {...over}
    />,
  );
  return { onToggleOperations, onProjectSelect, container: view.container };
}

describe('ProjectList operations trigger', () => {
  it('renders on every row, including the locked one', () => {
    setup();
    expect(screen.getAllByRole('button', { name: /project operations/i })).toHaveLength(2);
    expect(screen.getByRole('button', { name: 'Project operations for Beta' })).toBeTruthy();
  });

  it('renders nothing when no handler is supplied', () => {
    setup({ onToggleOperations: undefined });
    expect(screen.queryAllByRole('button', { name: /project operations/i })).toHaveLength(0);
  });

  it('reports expanded state for the open project only', () => {
    setup({ operationsProjectId: 'p1' });
    expect(
      screen.getByRole('button', { name: 'Project operations for Alpha' }).getAttribute('aria-expanded'),
    ).toBe('true');
    expect(
      screen.getByRole('button', { name: 'Project operations for Beta' }).getAttribute('aria-expanded'),
    ).toBe('false');
  });

  it('carries no aria-controls, because the panel unmounts when closed', () => {
    setup({ operationsProjectId: 'p1' });
    expect(
      screen.getByRole('button', { name: 'Project operations for Alpha' }).getAttribute('aria-controls'),
    ).toBeNull();
  });

  it('calls back with the id of the row it sits on', () => {
    const { onToggleOperations } = setup();
    fireEvent.click(screen.getByRole('button', { name: 'Project operations for Beta' }));
    expect(onToggleOperations).toHaveBeenCalledWith('p2');
  });

  it('does not select the row it sits on', () => {
    const { onProjectSelect, onToggleOperations } = setup();
    fireEvent.click(screen.getByRole('button', { name: 'Project operations for Alpha' }));
    expect(onToggleOperations).toHaveBeenCalledWith('p1');
    expect(onProjectSelect).not.toHaveBeenCalled();
  });
});

describe('ProjectList row selection', () => {
  it('renders no ARIA button wrapper around the row', () => {
    const { container } = setup();
    expect(container.querySelectorAll('[role="button"]')).toHaveLength(0);
  });

  it('selects the project from the name button', () => {
    const { onProjectSelect } = setup();
    fireEvent.click(screen.getByRole('button', { name: 'Alpha' }));
    expect(onProjectSelect).toHaveBeenCalledWith('p1');
  });

  it('does not select the row when a key is pressed on the trigger', () => {
    const { onProjectSelect } = setup();
    fireEvent.keyDown(screen.getByRole('button', { name: 'Project operations for Alpha' }), {
      key: 'Enter',
    });
    expect(onProjectSelect).not.toHaveBeenCalled();
  });
});
```

Three notes on the fixtures, each load-bearing:

- `auto_rebuild_enabled` and `status_known` are **optional** on `ProjectSummary`
  (Task 2, contract §2), so setting them is documentation, not obligation — but
  setting them keeps this file honest about the shape Task 9 will feed
  `ProjectRowIndicators`.
- `over` is typed `Partial<ProjectListProps>`, not `Record<string, unknown>`. A
  `Record<string, unknown>` spread into JSX widens every prop to `unknown` and
  fails `tsc`; `Partial<ProjectListProps>` type-checks the overrides and lets
  `onToggleOperations: undefined` through, which is exactly what the second test
  needs.
- `name: 'Alpha'` is an **exact** accessible-name match. Today the row wrapper's
  computed name is its whole text content (`Alpha` plus the path `/a`), so the
  query cannot accidentally match it either before or after the restructure.

---

- [ ] **Step 2: Run it and watch it fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.trigger.test.tsx 2>&1 | tail -4
```

Expected — **8 of the 9 fail**:

```
 Test Files  1 failed (1)
      Tests  8 failed | 1 passed (9)
```

| Test | Why it fails today |
|---|---|
| renders on every row… | no trigger exists |
| reports expanded state… | no trigger exists |
| carries no aria-controls… | no trigger exists |
| calls back with the id… | no trigger exists |
| does not select the row it sits on | no trigger exists |
| does not select the row when a key is pressed… | no trigger exists |
| renders no ARIA button wrapper | two `role="button"` divs (`ProjectList.tsx:87`) |
| selects the project from the name button | the name is a `<div>` (`:205-207`); the only `button` role is the wrapper, whose name is `Alpha /a` |

The one that passes now and must keep passing: *renders nothing when no handler
is supplied* — vacuously true while no trigger exists at all.

`vitest` transpiles without typechecking, so the unknown `onToggleOperations` /
`operationsProjectId` props raise nothing here. Step 7 is where they are
type-checked.

---

- [ ] **Step 3: Add the trigger, and make the row's name the real control**

All seven edits are in
`packages/ui/src/components/navigation/ProjectList.tsx`. **Every line number in
the instructions is post-Task-1 and pre-Task-8.** Apply them **from the bottom
of the file upward** — (i), (h), (g), (f), (e), (d), (c), (b), (a) — or re-grep
the anchor text after each edit.

One convention, so nothing reads as a contradiction: line numbers *inside* the
pasted code and comments are **post-Task-8** — the state the file is in once
this commit lands, which is when a reader will follow them. The ledger at the
end of this task maps between the two.

**(a) `:4` — the icon import.** Replace

```tsx
import { FolderPlus, X, Lock, Star } from 'lucide-react';
```

with

```tsx
import { FolderPlus, X, Lock, Star, SlidersHorizontal } from 'lucide-react';
```

`SlidersHorizontal` is exported by the installed `lucide-react` (verified in
`node_modules/lucide-react/dist/lucide-react.d.ts`). Nothing else in the import
changes; `X`, `Lock` and `Star` all still have readers until Task 9.

**(b) `ProjectListProps` — insert after `isPro?: boolean;` (`:22`), before `extraActions?: ReactNode;` (`:23`):**

```tsx
  /** Open or close the operations panel for a project. Receives the project id. */
  onToggleOperations?: (projectId: string) => void;
  /**
   * Id of the project whose operations panel is open, or null.
   *
   * The panel binds to its own project, not to `selectedProjectId` (contract
   * §8): a locked row can never become the selected row on the Free tier
   * (`handleClick`, `:75-85`, returns before `onClick()`), so a
   * selection-gated panel would leave an archived project with no lifecycle
   * controls at all once the row's own delete and archive are removed.
   */
  operationsProjectId?: string | null;
```

**(c) `ProjectListItemProps` — insert after `isDeprioritized?: boolean;` (`:40`), before the closing `}` (`:41`):**

```tsx
  /** Opens or closes this row's operations panel. Absent = no trigger. */
  onToggleOperations?: () => void;
  /** Whether this row's operations panel is the one currently open. */
  operationsOpen?: boolean;
```

**(d) `:46` — the `ProjectListItem` parameter destructure.** Replace

```tsx
function ProjectListItem({ project, selected, isPro, onClick, onDelete, onArchive, onUnarchive, onToggleActive, onToggleStar, onCyclePriority, isDeprioritized }: ProjectListItemProps) {
```

with

```tsx
function ProjectListItem({ project, selected, isPro, onClick, onDelete, onArchive, onUnarchive, onToggleActive, onToggleStar, onCyclePriority, isDeprioritized, onToggleOperations, operationsOpen }: ProjectListItemProps) {
```

**(e) `:86-89` — stop the row being an ARIA button.** Replace

```tsx
      onClick={handleClick}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleClick(); }}
```

with

```tsx
      // No role="button", no tabIndex, no onKeyDown here (contract §9). This
      // row holds real buttons — the name below, the star, the toggle, the
      // delete and the operations trigger — and interactive content inside
      // role="button" is invalid ARIA. It was also concretely wrong: a keypress
      // on a nested control bubbled to the row's own handler (stopPropagation
      // on a click handler does not intercept a keydown) AND fired the
      // control's default activation, two handlers per keystroke; and the
      // handler never called preventDefault, so Space scrolled the sidebar.
      // The click below stays as a mouse convenience for the row background.
      // The keyboard path is the name button.
      onClick={handleClick}
```

**(f) `:205-207` — the name becomes the control.** Replace

```tsx
              <div className="font-medium text-sm truncate max-w-[200px]" title={project.path}>
                {project.name}
              </div>
```

with

```tsx
              {/* Contract §9: selection is a real <button>, so the operations
                  trigger is a sibling rather than a control nested inside a
                  role="button" div. The row's accessible name still comes from
                  its text content — never from an aria-label, which would
                  override every indicator Task 9 puts inside it. */}
              <button
                type="button"
                onClick={(e) => { e.stopPropagation(); handleClick(); }}
                title={project.path}
                className="font-medium text-sm truncate max-w-[200px] text-left bg-transparent border-0 p-0 rounded-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary"
              >
                {project.name}
              </button>
```

`e.stopPropagation()` is required: the wrapper still carries `onClick`, so
without it a click on the name would call `handleClick` twice. This position is
a JSX **children** slot, so `{/* … */}` is the correct comment form — unlike
`:143-147`, which is inside the expression slot of `{isLocked && (…)}` and must
use `/* … */`. `focus-visible:ring-1 focus-visible:ring-primary` uses `primary`,
which contract §10 lists as mapped in both Tailwind configs.

**(g) `:210` — the trigger, as the first child of the right-hand action group.**
Insert immediately after `<div className="flex items-center gap-1">` and before
the `{!isLocked && onToggleActive && (` block:

```tsx
              {onToggleOperations && (
                <button
                  type="button"
                  onClick={(e) => { e.stopPropagation(); onToggleOperations(); }}
                  aria-label={`Project operations for ${project.name}`}
                  aria-expanded={!!operationsOpen}
                  title="Project operations"
                  className={cn(
                    // relative z-20 / pointer-events-auto: a locked row's
                    // padlock host is an absolutely positioned sibling, so the
                    // controls have to sit above it — the same treatment the
                    // row's own delete button already uses.
                    'p-1 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-all relative z-20 pointer-events-auto',
                    // Calm by default; permanent on the selected row, on the row
                    // whose panel is open, and on locked rows — which cannot be
                    // selected and would otherwise have no reachable controls at
                    // all (contract §8).
                    !(selected || operationsOpen || isLocked) && 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100',
                  )}
                >
                  <SlidersHorizontal className="w-3.5 h-3.5" />
                </button>
              )}
```

No `aria-controls` (contract §8). Do not add `id="project-operations-panel"` to
the panel's `<aside>` for it to point at — Task 6 already sets that id, from
`PROJECT_OPERATIONS_PANEL_ID`, for tests and deep links only.
`hover:bg-surface-raised`, `text-text-muted` and `hover:text-text` are all in
contract §10's safe set.

**(h) `:259` — the `ProjectList` destructure.** Insert after `isPro = false,`
and before `extraActions,`:

```tsx
  onToggleOperations,
  operationsProjectId = null,
```

**(i) `:286` — forward both in the `projects.map` call.** Insert after
`isDeprioritized={!!exclusiveProjectId && exclusiveProjectId !== project.id}`
and before the `/>` on `:287`:

```tsx
              onToggleOperations={onToggleOperations ? () => onToggleOperations(project.id) : undefined}
              operationsOpen={operationsProjectId === project.id}
```

The `onToggleOperations ? … : undefined` shape is the file's own convention for
every optional row callback (`:280-285`), and it is what makes the "renders
nothing when no handler is supplied" test true at the item level.

> **For Task 9:** the trigger JSX in (g) is the canonical copy. When you rewrite
> the action group, move it — do not re-type it from the original plan text,
> which carried an `aria-controls` line that must not come back.

---

- [ ] **Step 4: Run it and watch it pass**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.trigger.test.tsx 2>&1 | tail -4
```

Expected — **+9 tests in this file**, all green:

```
 Test Files  1 passed (1)
      Tests  9 passed (9)
```

---

- [ ] **Step 5: One dedicated write path in `useProjectManager`, and two ordering repairs**

All four edits are in `src/prep/dashboard/src/hooks/useProjectManager.ts`.
**Every line number is post-Task-2 and pre-Task-8** (the file is 734 lines when
this task starts). Apply them **bottom-up** — 5d, then the deletion half of 5a,
then 5c, then 5b, then the insertion half of 5a — or re-grep after each edit.

As in Step 3, line numbers *inside* the pasted code and comments are
**post-Task-8**; the instructions around them are pre-Task-8.

No import changes: `useMemo` (`:1`), `ProjectConfig` (`:5`) and `PriorityLevel`
(`:10`) are all already imported, and this task uses no others.

**5a. Hoist the `selectedProject` memo (contract §12).**

Delete `:679-683` — the memo plus the blank line under it — leaving the
`// ── Derived ──` banner (`:677`) directly above `const projectStatus`:

```ts
  const selectedProject = useMemo(
    () => projects.find((p) => p.id === selectedProjectId) ?? null,
    [projects, selectedProjectId],
  )

```

and insert it immediately after
`const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null)`
(`:110`), before `const [projectStatuses, …]` (`:111`):

```ts

  // Contract §12 — `selectedProject` is declared here, immediately after
  // `selectedProjectId`, and NOT under the `// ── Derived ──` banner where it
  // used to sit. A useCallback dependency array is an array literal evaluated
  // eagerly during render at the line it is written on, so any handler above
  // that banner naming `selectedProject` in its deps reads the binding inside
  // its temporal dead zone: TS2448 at compile time, and `ReferenceError:
  // Cannot access 'selectedProject' before initialization` on the hook's first
  // render — a blank dashboard. `projects` (:109) and `selectedProjectId`
  // (:110) are both above this line, so the memo itself is safe here.
  const selectedProject = useMemo(
    () => projects.find((p) => p.id === selectedProjectId) ?? null,
    [projects, selectedProjectId],
  )
```

The memo reads nothing but `projects` and `selectedProjectId`, so its new
position is legal; the rest of the `// ── Derived ──` block (`projectStatus`,
`projectStatusUnreachable`, `projectSummaries`) stays exactly where it is.

**Deliberately not done:** adding `selectedProject` to the dep arrays of
`handleToggleActive` (`:583`), `handleToggleStar` (`:614`) and
`handleCyclePriority` (`:675`), which the hoist now makes legal. All three read
it from their closure and all three are behaviourally untouched by this plan;
changing when they re-create is a separate, testable change and does not belong
in a wiring commit. It is filed below.

**5b. Stop auto-select re-selecting a project that was just archived.**

`handleArchiveProject` (`:322`) nulls the selection and refreshes, and the
archived project is still in the list with `activity_status: 'locked'` —
`is_project_archived()` is checked *before* the tier branch
(`src/prep/services/project_helpers.py:249-250`), so it reports `locked` on every
tier. The auto-select effect then re-selects `projects[0]`, which can be that
same project. With Archive moving into the panel (Task 7), that becomes the
visible outcome of pressing Archive. Replace `:253-258`:

```ts
  // Auto-select first project
  useEffect(() => {
    if (!selectedProjectId && projects.length > 0) {
      setSelectedProjectId(projects[0].id)
    }
  }, [projects, selectedProjectId])
```

with

```ts
  // Auto-select the first SELECTABLE project. Locked projects (archived, or
  // over the Free-tier slot limit) are excluded: ProjectList.tsx:75-85 refuses
  // to select them, and handleArchiveProject (:342) nulls the selection while
  // leaving the archived project in the list with activity_status 'locked'
  // (services/project_helpers.py:249-250 reports archived before the tier
  // branch, on every tier). Without the filter, archiving projects[0] from the
  // operations panel immediately re-selects the project just archived.
  useEffect(() => {
    if (selectedProjectId) return
    const selectable = projects.find((p) => p.activity_status !== 'locked')
    if (selectable) setSelectedProjectId(selectable.id)
  }, [projects, selectedProjectId])
```

This keeps Task 2's `saveConfigRefresh.test.tsx` green: its fixture project is
`activity_status: 'active'`, and the test waits on
`result.current.selectedProjectId === 'p1'` driven by this very effect. Step 7
runs that suite.

**5c. Add `handleSetPriority`.** Insert after `handleCyclePriority` closes
(`}, [api, projects, refreshProjects]);`, `:675`) and before the
`// ── Derived ──` banner (`:677`):

```ts

  /**
   * Set a named priority level directly — what the panel's radios call.
   *
   * `handleCyclePriority` (`:637`) cycles none -> boost -> exclusive -> none.
   * A radio group names a level, and a cycler cannot express "leave it where
   * it is", so wiring the radios to it would be a bug rather than a reuse.
   *
   * The body below is `handleCyclePriority`'s, unchanged, including the
   * success-path `refreshProjects()` at `:690`. That call is not optional: the
   * optimistic pass above it clears whichever OTHER project the local cache
   * says held exclusive, and the registry is the authority —
   * `pipeline_scheduler.set_priority` is invoked only for the project named in
   * the request (`src/prep/api/routers/projects/crud.py:468-480`), and never
   * rewrites the other project's persisted config. Without the refetch the
   * list keeps the guess until something unrelated refreshes it.
   *
   * `selectedProject` is legal in the dependency array only because step 5a
   * moved its memo above every handler (contract §12).
   */
  const handleSetPriority = useCallback(async (projectId: string, next: PriorityLevel) => {
    setProjects(prev => prev.map(p => {
      if (p.id === projectId) {
        return {
          ...p,
          config: {
            ...p.config,
            is_starred: next !== 'none',
            priority_level: next,
          } as ProjectConfig
        };
      }
      // Exclusive is singular: taking it clears whoever held it.
      if (next === 'exclusive' && (p.config?.priority_level as PriorityLevel) === 'exclusive') {
        return {
          ...p,
          config: {
            ...p.config,
            is_starred: false,
            priority_level: 'none' as PriorityLevel,
          } as ProjectConfig
        };
      }
      return p;
    }));

    if (projectId === selectedProject?.id) {
      setProjectConfig(prev => ({ ...prev, is_starred: next !== 'none', priority_level: next }));
    } else if (next === 'exclusive' && selectedProject?.config?.priority_level === 'exclusive') {
      // We just took the exclusive lock from the currently selected project.
      setProjectConfig(prev => ({ ...prev, is_starred: false, priority_level: 'none' }));
    }

    try {
      const { project } = await api.getProject(projectId);
      await api.updateProject(projectId, {
        config: {
          ...(project.config || {}),
          is_starred: next !== 'none',
          priority_level: next,
        },
        touch: false,
      });
      refreshProjects();
    } catch (e) {
      refreshProjects();
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t update priority. Please try again.', 'warning');
    }
  }, [api, selectedProject, refreshProjects]);
```

Three details that are not style:

- **`'Couldn’t …'` is written as the escape, not as a literal `’`.** Every
  one of the nine error strings in this file is spelled that way
  (`grep -c "Couldn\\\\u2019t"` returns `9`, `grep -c "Couldn’t"` returns `0`).
  Matching it keeps the file byte-consistent.
- **`projects` is *not* in the dep array**, unlike `handleCyclePriority`'s
  `[api, projects, refreshProjects]`. That handler reads `projects.find(…)` to
  compute the *current* level before cycling; this one is told the level, so it
  never reads `projects` and listing it would be a lie. The optimistic update
  goes through `setProjects(prev => …)`, which needs no dependency.
- **`handleCyclePriority` is left exactly as it is.** It is not refactored into a
  shared `applyPriority`: Task 9 deletes its only production caller
  (`App.tsx:1267` → `ProjectList.tsx:285` → the star button), so a shared applier
  would be an abstraction whose second caller is dead one commit later. The
  duplication is deliberate and short-lived.

**5d. Return it.** In the return object, after `handleCyclePriority,` (`:725`):

```ts
    handleSetPriority,
```

`handleCyclePriority` and `handleToggleStar` stay in the return object — Task 9
retires them together with their consumers.

---

- [ ] **Step 6: Wire `App.tsx`**

All five edits are in `src/prep/dashboard/src/App.tsx` (1376 lines at the start
of this task; no earlier task touches it — Task 2's dashboard edits are confined
to `useProjectManager.ts`, `types.ts`, `vitest.config.ts`, `package.json` and two
new test files). **Line numbers in the instructions are pre-Task-8**; numbers
inside the pasted code are post-Task-8. Apply **bottom-up** — (g), (f), (e),
(d), (c), (b).

**(b) `:10` — the `@prep/ui` value import.** Insert after `ProjectList,` and
before `SidebarAIGateway,`:

```tsx
  ProjectOperationsPanel,
  ProjectOperationsSections,
```

No change to the **type** import at `:3`. `PriorityLevel` is not needed there:
every callback below is contextually typed by
`ProjectOperationsSectionsProps`, so `(level)`, `(active)` and `(purge)` all get
their types from the prop signatures.

**(c) `:243` — the hook destructure.** Replace

```tsx
    handleToggleActive, handleToggleStar, handleCyclePriority,
```

with

```tsx
    handleToggleActive, handleToggleStar, handleCyclePriority, handleSetPriority,
```

`handleToggleStar` and `handleCyclePriority` stay: `:1250-1251` still passes both
to `<ProjectList>`. Removing either here without removing the prop there — or
the other way round — is a `TS6133`/`TS2322` in the same commit
(`src/prep/dashboard/tsconfig.json:15-16`). Task 9 removes the props and these
two names together.

**(d) `:129` — the panel's own selection state.** Insert after
`const [sidebarCollapsed, setSidebarCollapsed] = useState(false)`:

```tsx
  // The operations panel binds to its own project, never to the selection
  // (contract §8): locked rows are not selectable, so a selection-bound panel
  // would strand archived projects with no lifecycle controls at all.
  const [opsProjectId, setOpsProjectId] = useState<string | null>(null)
```

That placement is safe — the declaration forward-references nothing.

**(e) `:266` — the reset effect.** Insert **after** the `⌘,` keydown effect
closes (`}, [selectedProjectId])`, beside the other post-hook effects:

```tsx

  // Close the panel only when its project leaves the list — deleted, most
  // often. Not on every selection change: the panel follows opsProjectId, so
  // switching projects must not shut it, and a locked project (unselectable,
  // ProjectList.tsx:75-85) keeps reachable lifecycle controls.
  useEffect(() => {
    if (opsProjectId && !projectSummaries.some((p) => p.id === opsProjectId)) {
      setOpsProjectId(null)
    }
  }, [projectSummaries, opsProjectId])
```

It must **not** go beside the `useState` at `:129`: `projectSummaries` and
`selectedProjectId` are `const`s destructured at `:238-243` in the same
`function App()` scope, so a dependency array written at `:130` is evaluated
during render while those bindings are still in the temporal dead zone —
`TS2448`, and a blank dashboard (contract §12).

**(f) `:1253` — the trigger props on `<ProjectList>`.** Insert after
`isPro={isPro}` and before `extraActions={`:

```tsx
                operationsProjectId={opsProjectId}
                onToggleOperations={(projectId: string) =>
                  setOpsProjectId((prev) => (prev === projectId ? null : projectId))
                }
```

**(g) `:1270` — the `overlay` slot on `<AppShell>`.** Insert between the `}` that
closes the `sidebar={…}` prop (`:1270`) and the `>` that closes the opening tag
(`:1271`):

```tsx
        overlay={(() => {
          // The panel follows `opsProjectId`, never `selectedProjectId`
          // (contract §8). When that project is gone the whole subtree is
          // absent, which is why `open` below is unconditionally true: the
          // shell's own `if (!open) return null` does the same thing one
          // level down.
          const summary = opsProjectId
            ? projectSummaries.find((p) => p.id === opsProjectId)
            : undefined
          if (!summary) return undefined
          // Bound once, so nothing below can disagree about which project
          // these five callbacks act on.
          const projectId = summary.id
          // touch = !isPro mirrors what the row's own projects.map forwards
          // (`onToggleActive(project.id, active, !isPro)`) — the Free tier
          // needs updated_at bumped to steal an active slot. purge is NOT
          // decided here: ProjectOperationsSections derives it from the tier,
          // exactly as the row's confirm branch does with `onDelete?.(!isPro)`,
          // because on Pro purge=false is what leaves the built index on disk.
          // handleArchiveProject and handleUnarchiveProject rethrow after
          // toasting, so their rejections are swallowed here; the other three
          // catch their own errors and never reject.
          return (
            <ProjectOperationsPanel
              open
              project={summary}
              onClose={() => setOpsProjectId(null)}
            >
              <ProjectOperationsSections
                project={summary}
                isPro={isPro}
                onSetActive={(active) => handleToggleActive(projectId, active, !isPro)}
                onSetPriority={(level) => handleSetPriority(projectId, level)}
                onArchive={() => { handleArchiveProject(projectId).catch(() => {}) }}
                onUnarchive={() => { handleUnarchiveProject(projectId).catch(() => {}) }}
                onDelete={(purge) => handleDeleteProject(projectId, purge)}
              />
            </ProjectOperationsPanel>
          )
        })()}
```

Contract §2 in one line: **nothing is spread into the shell.** It gets `open`,
`project`, `onClose` and `children`, which is everything it reads; the five
callbacks are written out on the component that actually consumes them. There is
no `onSetAutoBuild` (contract §6) and no `onLaunchArcheologyPreflight` — that one
is optional on the interface and Task 11 owns the section that needs it.

`isPro` is already in scope (`:191`) and already passed to `<ProjectList>`
(`:1253`). `handleArchiveProject`, `handleUnarchiveProject` and
`handleDeleteProject` are already destructured (`:241`).

---

- [ ] **Step 7: Verify all four gates against the Step 0 recording**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected: **`0 failed`**, with **+9 tests** over whatever Tasks 1 and 3-7 left —
the nine in `ProjectList.trigger.test.tsx`. The gate is zero failures, not a
count: contract §1's 311 is the merge-base number and six tasks have added files
since. In particular every test written by an earlier task must still pass,
including Task 4's `navigationExports.test.ts` (which goes red if either barrel
is edited — this task edits neither) and Task 6's and Task 7's
`ProjectOperationsPanel.test.tsx`.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected: **`exit=0`, no output** — contract §1's `packages/ui` baseline,
unchanged. `tsconfig.json:25` sets `"include": ["src"]`, so this covers the new
test file *and* both story files that render `<ProjectList>`
(`stories/navigation/AppShell.stories.tsx:37,67`,
`stories/dashboard/FullDashboard.stories.tsx:1427`). Neither needs an edit: this
task removes no prop.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -E 'error TS' | grep -v '^src/hooks/useEnrichment\.ts' || echo "OK: nothing outside the contract §1 baseline"
```

Expected: **`OK: nothing outside the contract §1 baseline`**. There must be no
error in `src/App.tsx` or `src/hooks/useProjectManager.ts` — an error there is
this task's. Then confirm the baseline itself is untouched:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected: **`6`** — contract §1's six `TS2322`s in `src/hooks/useEnrichment.ts`
at 110, 111, 285, 286, 657, 658. This is the gate the pass-3a draft's predecessor
did not run, which is how a `TS2448` in the hook could have been committed here
and only surfaced in Task 9.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm test -w code-index-dashboard 2>&1 | tail -4
```

Expected: **`0 failed`**, and **+0 tests** — this task adds no dashboard test.
Task 2's `handleSaveConfig > reconciles projects[] so the row indicator is not
stale` is the one to watch: it drives selection through the auto-select effect
that Step 5b rewrites, and its fixture project is `activity_status: 'active'`, so
the new `!== 'locked'` filter must leave it selected.

The four failure modes this gate exists for:

- `TS2305 Module '"@prep/ui"' has no exported member 'ProjectOperationsPanel'` —
  Step 0's barrel guard was skipped, or Task 4 regressed. Fix it in Task 4.
- `TS2448 Block-scoped variable 'selectedProject' used before its declaration` —
  Step 5a's hoist was not applied, or 5c was inserted above `:110`.
- `TS2448 … 'projectSummaries' used before its declaration` — Step 6(e)'s effect
  landed beside the `useState` at `:129` instead of after `:266`.
- `TS6133 … is declared but never used` — something was removed without its
  imports, parameters or call sites. Both workspaces have `noUnusedLocals` and
  `noUnusedParameters` on.

---

- [ ] **Step 8: Walk it in the running app**

The panel is now reachable for the first time, and four of this task's decisions
— the every-row trigger, the `opsProjectId` binding, the content-region
anchoring and the Escape precedence — cannot be seen from a test.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm run dev
```

1. Hover any project row. A sliders glyph fades in at the right of the row; on
   the **selected** row it is already solid.
2. Click it. The panel appears at the left edge of the canvas, starting at the
   sidebar's right edge and **stopping below the project tab strip** — the tabs
   stay visible and clickable (Task 5's content-region anchoring).
3. With the panel open, click a **different** project in the list. The panel
   stays open on *its* project while the canvas switches. That is contract §8;
   a selection-bound panel would have closed.
4. Free tier: archive a spare project, then find its locked row. Its trigger is
   **permanently visible** — it is the only operations affordance a locked row
   has, and the row cannot be selected. Open it and confirm *Unarchive project*
   is offered.
5. Press Escape. The panel closes and focus returns to the trigger you opened it
   from (Task 6). Press Escape again — nothing else closes.
6. Open the panel, then open *Delete project…*. Press Escape once: the
   confirmation closes and the **panel stays open** (contract §8's precedence
   guard).
7. Tab through a row with the keyboard: the project name is a focus stop that
   selects, and the trigger is the next stop. Neither fires the other.

---

- [ ] **Step 9: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/components/navigation/ProjectList.tsx \
        packages/ui/src/components/navigation/__tests__/ProjectList.trigger.test.tsx \
        src/prep/dashboard/src/App.tsx \
        src/prep/dashboard/src/hooks/useProjectManager.ts
git commit -m "feat(ui): wire the operations panel into the shell

The trigger renders on every project row, not only the selected one. Locked
rows are not selectable — handleClick returns early for isLocked && !isPro and
unarchives instead — so a selection-gated trigger would leave an archived
project with no lifecycle controls at all once the row's own delete and archive
go away. It carries aria-expanded and no aria-controls: the panel unmounts when
closed, so the IDREF would dangle for the whole closed state, and aria-expanded
alone is the pattern every other disclosure trigger in this package uses — there
is not one first-party aria-controls in it.

The row stops being a role=button div that contains buttons. Selection moves
onto the project name as a real button and the wrapper loses role, tabIndex and
its key handler. Interactive content inside role=button is invalid ARIA, and it
misbehaved: a keypress on a nested control bubbled to the row handler as well as
firing the control's own activation, and the handler never called preventDefault
so Space scrolled the sidebar instead of selecting.

The panel binds to its own opsProjectId rather than to the selection, so pausing
another project no longer forces a full project switch and rehydration, and
switching projects does not shut a panel that is being watched. It closes only
when its project leaves the list.

handleSetPriority is new, so the panel's named radios set a level directly
instead of driving the star's cycler, which cannot express leaving the level
alone. It keeps the success-path refreshProjects: the optimistic pass clears
whichever other project the local cache thinks held exclusive, and the registry
is the authority, since set_priority runs only for the project in the request.

The selectedProject memo moves up beside selectedProjectId. A useCallback
dependency array is evaluated eagerly during render, so naming that memo from a
handler declared above it reads the binding in its temporal dead zone and blanks
the dashboard on first paint.

Auto-select now skips locked projects. handleArchiveProject nulls the selection
while leaving the archived project in the list, so archiving the first project
re-selected the project that had just been archived — which becomes the visible
outcome of pressing Archive now that Archive lives in the panel."
```

---

### Line-number ledger for the tasks that follow

`ProjectList.tsx` grows from **314 to 374 lines**; `useProjectManager.ts` from
**734 to 819**; `App.tsx` from **1376 to 1436**. Post-Task-8 numbers:

| Thing | Pre-Task-8 | Post-Task-8 |
|---|---|---|
| `ProjectList.tsx` — icon import | `:4` | `:4` |
| `ProjectList.tsx` — `ProjectListProps` | `:8-26` | `:8-38` (new props `:23-34`) |
| `ProjectList.tsx` — `ProjectListItemProps` | `:28-41` | `:40-57` (new props `:53-56`) |
| `ProjectList.tsx` — `ProjectListItem` destructure | `:46` | `:62` |
| `ProjectList.tsx` — `handleClick` | `:59-69` | `:75-85` |
| `ProjectList.tsx` — row wrapper `<div … >` | `:72-90` | `:88-113` (no role/tabIndex/onKeyDown; comment `:102-111`, `onClick` `:112`, `>` `:113`) |
| `ProjectList.tsx` — `isLocked &&` row-ground branch | `:83` | `:99` |
| `ProjectList.tsx` — lock overlay `<div>` | `:148` | `:171` |
| `ProjectList.tsx` — star `<button>` block | `:156-204` | `:179-227` |
| `ProjectList.tsx` — name `<button>` | `:205-207` (was a `<div>`) | `:228-240` |
| `ProjectList.tsx` — action-group `<div>` | `:210` | `:243` |
| `ProjectList.tsx` — operations trigger | — | `:244-266` |
| `ProjectList.tsx` — Toggle block | `:211-220` | `:267-276` |
| `ProjectList.tsx` — delete `<button>` block | `:221-232` | `:277-288` |
| `ProjectList.tsx` — `ProjectList` destructure | `:247-263` | `:303-321` |
| `ProjectList.tsx` — `projects.map` call | `:273-288` | `:331-348` |
| `useProjectManager.ts` — `selectedProject` memo | `:679-682` | **`:121-124`** |
| `useProjectManager.ts` — auto-select effect | `:253-258` | `:267-278` |
| `useProjectManager.ts` — `handleSaveConfig` (Task 2's, untouched) | `:495` | `:515` |
| `useProjectManager.ts` — `handleToggleActive` | `:539` | `:559` |
| `useProjectManager.ts` — `handleToggleStar` | `:585` | `:605` |
| `useProjectManager.ts` — `handleCyclePriority` | `:617-675` | `:637-695` |
| `useProjectManager.ts` — `handleSetPriority` | — | `:696-764` |
| `useProjectManager.ts` — `// ── Derived ──` banner | `:677` | `:766` |
| `useProjectManager.ts` — `projectStatus` | `:684` | `:768` |
| `useProjectManager.ts` — `projectSummaries` memo | `:687-690` | `:771-774` |
| `useProjectManager.ts` — return object opens | `:694` | `:778` |
| `useProjectManager.ts` — `handleCyclePriority,` in return | `:725` | `:809` (`handleSetPriority,` `:810`) |
| `App.tsx` — `opsProjectId` state | — | `:132-135` (the `const` on `:135`) |
| `App.tsx` — hook destructure line with `handleSetPriority` | `:243` | `:249` |
| `App.tsx` — `} = project` | `:247` | `:253` |
| `App.tsx` — panel reset effect | — | `:273-282` |
| `App.tsx` — `exclusiveProjectId` memo | `:276-279` | `:292-295` |
| `App.tsx` — `<AppShell` | `:1213` | `:1229` |
| `App.tsx` — `<ProjectList` | `:1227` | `:1243` |
| `App.tsx` — `onDeleteProject=` / `onArchiveProject=` / `onUnarchiveProject=` | `:1244` / `:1245` / `:1246` | `:1260` / `:1261` / `:1262` |
| `App.tsx` — `onToggleActive={…}` block | `:1247-1249` | `:1263-1265` |
| `App.tsx` — `onToggleStar=` / `onCyclePriority=` / `exclusiveProjectId=` | `:1250` / `:1251` / `:1252` | `:1266` / `:1267` / `:1268` |
| `App.tsx` — `isPro={isPro}` | `:1253` | `:1269` |
| `App.tsx` — `<ProjectList>`'s `/>` | `:1267` | `:1287` |
| `App.tsx` — trigger props | — | `:1270-1273` |
| `App.tsx` — `}` closing the `sidebar={…}` prop | `:1270` | `:1290` |
| `App.tsx` — `overlay={…}` | — | `:1291-1330` |
| `App.tsx` — `>` closing the `<AppShell` tag | `:1271` | `:1331` |

### Hand-off to Task 9 — the full dead-binding sweep this task deliberately leaves

`noUnusedLocals` and `noUnusedParameters` are on in both workspaces, so Task 9's
removals have to be complete **within one commit** or its own typecheck gate
fails. Verified against this task's post-edit tree:

1. In `App.tsx`, deleting `onToggleStar={handleToggleStar}` (`:1266`),
   `onCyclePriority={handleCyclePriority}` (`:1267`) and
   `exclusiveProjectId={exclusiveProjectId}` (`:1268`) orphans
   `handleToggleStar` and `handleCyclePriority` in the hook destructure
   (`:249`) and the entire `exclusiveProjectId` `useMemo` (`:292-295`). All five
   go together.
2. Deleting `onDeleteProject=`, `onArchiveProject=` and the `onToggleActive={…}`
   block (`:1260`, `:1261`, `:1263-1265`) orphans nothing — this task's
   `overlay` keeps `handleDeleteProject`, `handleArchiveProject` and
   `handleToggleActive` alive through `onDelete`, `onArchive` and `onSetActive`.
   `onUnarchiveProject={handleUnarchiveProject}` (`:1262`) likewise: the panel
   uses it too.
3. In `ProjectList.tsx`, removing the star block (`:179-227`), the Toggle block
   (`:267-276`) and the delete block (`:277-288`) orphans, in order:
   `onToggleStar` / `onCyclePriority` / `isDeprioritized` on
   `ProjectListItemProps` and its destructure; `onDelete` / `onArchive` /
   `onToggleActive` on the same two places; `isToggleDisabled` (`:73`) and then
   `isToggleChecked` (`:71`), whose only reader is `isToggleDisabled`; the
   `useState` import (`:1`, whose only use is `confirmingDelete`); the
   `PriorityLevel` type import (`:2`, used only inside the star block); and the
   `Toggle`, `X` and `Star` icon imports. `Lock`, `Button`, `FolderPlus`, `cn`
   and `SlidersHorizontal` all keep readers.
4. `packages/ui/src/stories/dashboard/FullDashboard.stories.tsx` passes
   `onCyclePriority={handleCyclePriority}` at `:1436` and declares that
   `useCallback` at `:1030-1039`. `packages/ui/tsconfig.json` has
   `"include": ["src"]`, and `src/stories/` is under it, so both lines must go in
   the same commit as the prop removal or `tsc` fails with `TS2322` plus
   `TS6133`. `stories/navigation/AppShell.stories.tsx:37,67` is unaffected — it
   passes only `projects`, `selectedProjectId`, `onProjectSelect` and
   `onAddProject`.

### Recorded, not fixed — do not let this commit close them

1. **Three handlers still read `selectedProject` from their closure with it
   absent from their deps** — `handleToggleActive` (`:559`, deps at `:603`),
   `handleToggleStar` (`:605`, deps at `:634`) and `handleCyclePriority`
   (`:637`, deps at `:695`), post-Task-8 numbering. Step 5a's hoist makes adding
   it legal for the first time, and doing so would remove a latent staleness
   when `selectedProjectId` changes without `projects` changing. It also changes
   when three untouched handlers are re-created, which needs its own test, and
   two of the three are on Task 9's deletion list anyway.
2. **Two auto-build switches that do not agree.** `config.auto_rebuild.enabled`
   is persisted intent; the dashboard arms watchers from the global
   `localStorage['prep_index_auto_rebuild']` flag (`useTraceSystem.ts:136` →
   `useProjectManager.ts:381`) reconciled with `config.auto_config.fastSync`. A
   project can report "auto-build configured" with no watcher running, or the
   reverse. Contract §6 makes this a tracker row and forbids a second editor in
   the panel; Task 7 ships the read-only report and names the real editor.
3. **The backend refuses `auto_rebuild.enabled` for reverse-engineering
   projects** (`api/routers/projects/crud.py:376-383`, HTTP 400
   `AUTO_REBUILD_NOT_ALLOWED`), and `ProjectSummary` carries no `pipeline_mode`,
   so no UI can gate on it. Moot while the panel only reports the field; it
   becomes load-bearing the moment anyone proposes an editor.
4. **`ConfirmDialog`'s confirm button defaults to `variant="destructive"`**
   (`ConfirmDialog.tsx:45`), and `src/prep/dashboard/tailwind.config.js` maps no
   `destructive` colour (contract §10), so the delete confirmation's primary
   button is unstyled in the shipped app. The fix is in a shared primitive with
   call sites well outside this plan.
5. **Active MCP — founder directive item 1 — is deferred, by name.** The panel's
   Active control says "Run builds and keep this project's index in sync"
   (Task 7), which is what `config.active` actually gates
   (`services/project_helpers.py:276-285`); it makes no MCP claim, because no
   per-project MCP signal exists. The only MCP routes are `/mcp/config`,
   `/mcp/sse` and `/mcp/message`; `packages/ui/src/api/client.ts` has no MCP
   method; and the daemon's session registry is not project-scoped
   (`mcp_sse.py:70`). Connected clients, exposed tools and index freshness need
   per-project attribution first — that is the hard part, not an endpoint.

---

## Task 9: The row stops holding controls and starts reporting

Every control the row carried now has a named home in the operations panel, so
this is the commit that takes them off the row. Three things happen together, and
they cannot be split — `noUnusedLocals` and `noUnusedParameters` are on in both
workspaces (`packages/ui/tsconfig.json:15-16`,
`src/prep/dashboard/tsconfig.json:15-16`), so a half-removal is a hard build
failure, not a lint warning:

1. **The controls go.** The inline active `<Toggle>`, the priority `<Star>`
   button, the hover `X` and the in-row delete confirmation form it morphed the
   row into. With them go their props on both interfaces, their parameters, their
   locals, their imports and the two call sites that pass them.
2. **`ProjectRowIndicators` takes their place.** Task 4 built it; this is the task
   that wires it in. The row becomes a report: activity, auto-build, priority,
   queued-behind-exclusive, build status — every one of them read-only, and none
   of them nested inside a control.
3. **The scrim loses its padlock.** Contract §7: a locked row shows **one**
   padlock, and it is the strip's glyph. The scrim `<div>` stays as Task 1 left
   it — no fill, `z-0`, a positioning host — and its inner badge goes.

What this task does **not** do: it does not touch the row's interaction model.
Contract §9's restructure — `role="button"`/`tabIndex`/`onKeyDown` off the
wrapper, the name promoted to a real `<button>` — is already in the tree, done by
Task 8 in the commit that introduced the trigger, so the nested-interactive
violation never existed. This task inherits it and keeps it.

### What this consumes from the eight frozen tasks before it

- **Task 1** repaired the row's dead colour classes and grew `ProjectList.tsx`
  303 → 314 lines. Contract §3 and §4 make its strings this task's to **carry
  forward verbatim**: `isLocked && 'bg-background hover:bg-background border-l-border'`
  with its six-line comment, the fill-less scrim host with its five-line comment,
  the container's `bg-surface`, and both `isLocked && "opacity-40"` uses. Task 1's
  `ProjectList.tokens.test.ts` reads this file off disk and will go red if any of
  them is paraphrased.
- **Task 2** added `auto_rebuild_enabled?: boolean` and `status_known?: boolean`
  to `ProjectSummary` (`packages/ui/src/types.ts:75-76` post-edit) and mapped both
  in `toProjectSummary`. The strip reads both; this task passes the whole
  `project` through and maps nothing itself.
- **Task 3** gave `StatusBadge` its `dot` variant. Reached only through
  `ProjectRowIndicators`; not imported here.
- **Task 4** built `ProjectRowIndicators` and owns its interface (contract §2):
  `project`, required `isPro`, `deprioritized?`, `collapsed?`, `className?`.
  There is **no `selected`** and **no `activityStatus`** prop. Its hand-off #2
  requires the `exclusiveProjectId` plumbing to survive — the queued glyph lives
  inside that component and is fed by `deprioritized` — and its hand-off #3
  assigns the scrim-badge deletion here.
- **Task 8** rewrote this file last: `ProjectList.tsx` is **374 lines** when this
  task starts. It added `onToggleOperations`/`operationsProjectId` to
  `ProjectListProps`, `onToggleOperations`/`operationsOpen` to
  `ProjectListItemProps`, the trigger JSX, and the contract §9 restructure. Its
  hand-off section lists the full dead-binding sweep this task must complete;
  every item is reproduced and verified below.

### Where this departs from the pass-3a draft of this task, and why

| # | The draft had | The authority | Resolution |
|---|---|---|---|
| 1 | `<ProjectRowIndicators project={project} activityStatus={status} />` | Contract §2: the prop is `isPro: boolean`, required; §7: the strip "applies the **same** normalisation via its required `isPro`" | `isPro={isPro}`. The component re-derives `isPro && raw === 'locked' ? 'inactive' : raw` itself, character-for-character the rule at the row's own `status` line. There is no `activityStatus` prop to pass. |
| 2 | `ProjectList` rendered its own queued-behind-exclusive `<span role="img">` beside the strip | Contract §3: "The queued-behind-exclusive glyph — **Task 4**, inside `ProjectRowIndicators`. Task 9 passes `deprioritized={…}`; it does not render its own." | The span is gone. The list still owns the *derivation* (it is list-level — it depends on sibling rows) and hands the boolean down; Task 4 owns the glyph. Two glyphs with the same `aria-label` would also have broken Task 4's frozen tests the moment Task 10 renders the strip twice. |
| 3 | the trigger rendered under `(selected \|\| isLocked)` | Contract §8: "Trigger renders on **EVERY** row that receives `onToggleOperations`" | Task 8 already shipped the every-row form with the calm-state class. It is moved, not re-derived. |
| 4 | `aria-controls="project-operations-panel"` on the trigger | Contract §8: "**No `aria-controls`.** … `aria-expanded` only." | Absent. Task 8's own test asserts its absence, so re-typing the trigger from the old plan text would have turned a frozen test red. |
| 5 | `bg-muted/30` on the locked row and `bg-muted/50` on the scrim | Contract §4 and §3: Task 1's strings, verbatim | `bg-background hover:bg-background border-l-border` on the row; **no fill at all** on the scrim. `bg-muted` paints nothing — dark `--muted` is byte-identical to `--surface`, light `--muted` to `--surface-raised`. Task 1's token guard resolves both grounds through the real token tables and fails on either substitution. |
| 6 | `App.tsx` gained `operationsProjectId` / `setOperationsProjectId` and deleted a reset effect | Contract §8 fixes the name as `opsProjectId`, and Task 8 already added it plus the "close when its project leaves the list" effect | Nothing new is added to `App.tsx`; this task only **removes** what it orphans there. Re-adding state Task 8 shipped under a second name would have produced two sources of truth. |
| 7 | `onSetAutoBuild: (enabled) => handleSetAutoBuild(opsId, enabled)` in the overlay | Contract §6: "No `onSetAutoBuild`, no `handleSetAutoBuild`"; contract §2's sections interface has no such member | Gone. Task 8's overlay is already correct and this task does not touch it. |
| 8 | the `exclusiveProjectId` `useMemo` deleted from `App.tsx` | Task 4 hand-off #2 keeps the whole chain alive to feed the queued glyph | The memo, the prop and the per-row derivation all stay. Only `handleToggleStar` and `handleCyclePriority` come out of the destructure. |

### Findings dispositions (`findings/task-9.md`, 30 findings)

- **1, 4, 6, 7, 8, 24, 27, 29 — [CRITICAL/HIGH/MEDIUM] the removal orphans props,
  locals, parameters, imports, two call sites and a story.** One defect reported
  eight ways. **Adopted in full.** The sweep is enumerated as a table below, was
  produced by grep against the post-Task-8 tree rather than by reading the plan,
  and is proved by Step 6's `tsc` and Step 8's baseline comparison. Finding 29's
  second half — also delete the `exclusiveProjectId` `useMemo` — is **declined**:
  it keeps its single reader, because the queued glyph is fed from it (Task 4
  hand-off #2).
- **2 — [CRITICAL] `aria-label={project.name}` on the `role="button"` row silences
  every indicator.** **Adopted as contract §9, discharged by Task 8.** The row is
  already a plain `<div>` with a real `<button>` name. What is left for this task
  is the structural guard that catches a regression, which Task 4's hand-off #4
  specifies and Step 1 writes: Testing Library models neither presentational
  children nor container-`aria-label` precedence, so `getByRole('img')` passes
  green against an accessibility tree containing nothing.
- **3, 17, 22 — [CRITICAL/HIGH/MEDIUM] locked projects lose every lifecycle
  control, and every other project's controls cost a project switch.**
  **Adopted as contract §8, shipped by Task 8:** the trigger renders on every row,
  and the panel binds to `opsProjectId`, not to the selection. Finding 22's
  proposed "D-8 — per-project controls belong to the selected project only" is
  **superseded**: the contract took the opposite branch, and the cost it asked to
  document no longer exists.
- **5 — [HIGH] the task's own test file passes a prop the same task deletes.**
  **Adopted.** Verified rather than assumed: Task 8's `ProjectList.trigger.test.tsx`
  passes `projects`, `selectedProjectId`, `onProjectSelect`, `onAddProject`,
  `onToggleOperations`, `operationsProjectId` and a `Partial<ProjectListProps>`
  spread — **not one removed prop**. It needs no edit, and Step 4 runs it to prove
  that.
- **9, 27 — [HIGH/MEDIUM] the prop removal breaks Storybook consumers the plan
  never mentions.** **Adopted.** `FullDashboard.stories.tsx` is the only one:
  `:1432-1433` and `:1435-1436`, plus the two `useCallback`s at `:1025-1039` and
  the `setProjects` setter they are the only users of.
  `stories/navigation/AppShell.stories.tsx:37,67` passes only `projects`,
  `selectedProjectId`, `onProjectSelect`, `onAddProject` and is unaffected —
  grepped, not assumed. `packages/ui/tsconfig.json:25` is `"include": ["src"]`
  with no exclude, so stories are typechecked and this is a build break, not a
  Storybook-only one.
- **10, 25 — [HIGH/MEDIUM] "queued behind an exclusive project" is dropped from
  the vocabulary.** **Adopted, in Task 4's file** (contract §3). It survives the
  star's removal as a read-only glyph with the label
  `Queued behind an exclusive project` — the only answer the UI gives to "why is
  my project not building". This task keeps the derivation that feeds it.
- **11 — [HIGH] at the collapsed sidebar's 64px the strip and the trigger are
  clipped off the row.** **Acknowledged, owned by Task 10**, which is the task
  that introduces collapsed rendering — `ProjectList` has no `collapsed` prop
  until then, so there is nothing here to gate. The measurement is handed over
  verbatim in the hand-off section so Task 10 does not re-derive it wrongly, and
  this task leaves the action group on a single flex line with `shrink-0` and the
  name `min-w-0`, so Task 10's fix is a padding change rather than a restructure.
- **12 — [HIGH] the trigger is a `<button>` inside `role="button"` and the row's
  keydown double-fires.** **Adopted as contract §9, discharged by Task 8.**
- **13, 16 — [HIGH] the panel's delete always purges, and Pro gains an Archive it
  never had.** **Adopted, in Task 7** (contract §7: `onDelete(purge)` with
  `purge === !isPro`, Archive rendered only when `!isPro`). This task's obligation
  is to stop the row from being a second, contradictory delete surface, which it
  does by removing it.
- **14, 18, 19 — [HIGH/MEDIUM] "Expected: no errors" for the dashboard typecheck
  is false.** **Adopted** as contract §1: the gate is *exactly* the six `TS2322`s
  in `src/hooks/useEnrichment.ts` at 110, 111, 285, 286, 657, 658, and Step 8
  states it that way twice — once filtered, once counted.
- **15, 26 — [HIGH/MEDIUM] `handleCyclePriority` and `handleToggleStar` lose their
  last production caller.** **Adopted at the App boundary** (Step 7 removes both
  from the destructure, which is where `noUnusedLocals` would fire) and
  **declined inside the hook**: both remain members of the hook's return object,
  which is a use, so nothing goes red. Deleting them is a second rewrite of the
  file Task 8 just rewrote, one commit later; it is a TODO row below.
- **20, 23, 28 — [MEDIUM] the strip re-derives activity and loses the Pro
  locked→inactive coercion, so the row contradicts itself; and a locked Pro row
  grows a third padlock.** **Adopted**, in the shape contract §2 and §7 pin:
  required `isPro` on the strip (Task 4), and the scrim's inner badge deleted here
  so a locked Free row shows one padlock. Step 1 asserts both — that a locked
  project on Pro reports *Inactive*, and that the scrim contains no icon.
- **21 — [MEDIUM] gating the status dot on `selected` hides truthful Building
  state.** **Adopted** as contract §5: there is no `selected` input to the strip
  at all; the dot renders iff `status_known`. Step 1 asserts it on an
  **unselected** row.
- **30 — [LOW] archiving from the panel auto-reselects the project just
  archived.** **Adopted, in Task 8** (the auto-select effect now skips locked
  projects) and **Task 7** (Archive swaps to Unarchive when locked). Nothing left
  here.

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectList.tsx` — full replacement, 374 → 238 lines
- Create: `packages/ui/src/components/navigation/__tests__/ProjectList.row.test.tsx`
- Modify: `packages/ui/src/stories/dashboard/FullDashboard.stories.tsx` — `:1022-1039` and four JSX attributes at `:1432-1436` (1500 → 1481 lines)
- Modify: `src/prep/dashboard/src/App.tsx` — post-Task-8 lines `249`, `1260-1261`, `1263-1267` (1436 → 1429 lines)

**Not touched, on purpose:** `packages/ui/src/index.ts` and
`packages/ui/src/components/navigation/index.ts` (Task 4, contract §3 — this task
adds and removes no exported name, so neither barrel moves);
`ProjectRowIndicators.tsx`, `ProjectOperationsPanel.tsx` and
`ProjectOperationsPanel.sections.tsx` (Tasks 4/6/7);
`packages/ui/src/components/primitives/Toggle.tsx` (a shared primitive with other
consumers — this task stops importing it, it does not delete it);
`src/prep/dashboard/src/hooks/useProjectManager.ts` (Task 2 and Task 8 — see the
TODO rows); `packages/ui/src/stories/navigation/AppShell.stories.tsx` (passes no
removed prop).

**On the one story file.** Contract §3 makes Task 12 the sole owner of Storybook
*stories*. This is not story authoring: it is the mandatory call-site repair for a
removed prop, in the same commit as the removal, because `packages/ui`'s
`"include": ["src"]` typechecks `src/stories/` and the tree must be green at the
end of this task. No story is added, renamed or re-scripted; four attributes and
two now-unreachable handlers come out. Task 12 still owns everything else in that
file.

### The removal sweep, verified against the post-Task-8 tree

Every row is a `TS6133`, `TS6196` or `TS2322` if skipped. Line numbers are
**post-Task-8** — the state the file is in when this task starts.

| Removed | Why it is orphaned |
|---|---|
| `useState` from the `react` import (`:1`) | its only use was `confirmingDelete` (`:63`) |
| `PriorityLevel` from the type import (`:2`) | its only use was `const level: PriorityLevel` (`:182`), inside the star block |
| `X`, `Lock`, `Star` from `lucide-react` (`:4`) | the delete button (`:277-288`), the confirm form's *Archive (Lock)* (`:136`) and the scrim badge (`:173`), the star (`:224`). `FolderPlus` and `SlidersHorizontal` keep readers |
| `import { Toggle } from '../primitives/Toggle';` (`:6`) | the toggle block (`:267-276`) |
| `ProjectListProps.onDeleteProject` (`:13`), `onArchiveProject` (`:14`), `onToggleActive` (`:16`), `onToggleStar` (`:17` + comment `:18`), `onCyclePriority` (`:19`) | nothing forwards them after the map pass-throughs go |
| `ProjectList` destructure entries `onDeleteProject` (`:308`), `onArchiveProject` (`:309`), `onToggleActive` (`:311`), `onToggleStar` (`:312`), `onCyclePriority` (`:313`) | removing the pass-throughs without these is `TS6133`; removing these without the interface fields leaves five props no consumer can reach |
| map pass-throughs `onDelete` (`:338`), `onArchive` (`:339`), `onToggleActive` (`:341`), `onToggleStar` (`:342`), `onCyclePriority` (`:343`) | their targets are gone |
| `ProjectListItemProps.onDelete` (`:45`), `onArchive` (`:46`), `onToggleActive` (`:48`), `onToggleStar` (`:49`), `onCyclePriority` (`:50`) | same, one level down |
| the same five names in the `ProjectListItem` parameter destructure (`:62`) | `noUnusedParameters` flags unused **destructured parameters** |
| local `isToggleDisabled` (`:73` + comment `:72`), then local `isToggleChecked` (`:71`) | the toggle block reads both; `:73` reads `:71`, so remove `:73` first |
| local `confirmingDelete` / `setConfirmingDelete` (`:63`) | the confirm form (`:114-162`) and the delete button's `onClick` (`:279`) |
| the whole `{confirmingDelete ? ( … ) : ( … )}` ternary (`:114-163`, `:294-295`) and the `<>…</>` fragment it required (`:164`, `:294`) | the row has no second mode any more; the else-branch body becomes the body |
| the scrim's inner padlock badge (`:172-174`) | contract §7 — one padlock per locked row, and it is the strip's |
| the star `<button>` IIFE (`:179-227`) | contract §3 — priority is a report; the panel's radios set it |
| the `<Toggle>` block (`:267-276`) and the delete `<button>` (`:277-288`) | both live in the panel now |

**Renamed, not removed:** `ProjectListItemProps.isDeprioritized` → `deprioritized`
(`:51-52` and `:62` and `:344`). Contract §2 spells the attribute name, and
`ProjectRowIndicators` reads it.

**Kept, with the reader that keeps them live:** `Lock`'s replacement is the
strip's own glyph, so the import goes but the meaning does not; `Button` +
`FolderPlus` (Add Project); `cn`; `SlidersHorizontal` (the trigger);
`onUnarchiveProject` / `onUnarchive` (`handleClick`'s locked branch — the
pre-existing click-to-unarchive shortcut); `exclusiveProjectId` and the per-row
derivation (they feed the strip's queued glyph); `isPro` (the locked→inactive
normalisation, and the strip needs it); `selected`; `operationsOpen`.

**Added:** `data-project-id={project.id}` on the row wrapper. The row has no role
to query by any more — that was the point of contract §9 — and the indicators are
per-row, so tests (and Tasks 10 and 12) need one stable handle to scope an
assertion to a row. It is an attribute, not a prop: no interface changes.

---

- [ ] **Step 0: Start clean, and record the three contract §1 baselines**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output.** Tasks 1-8 are committed; nothing is half-applied.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

**Write down the two numbers.** Every expectation below is a delta against them.
For orientation only: contract §1's merge-base reading is 23 files / 311 tests,
and Tasks 1, 3, 4, 5, 6, 7 and 8 have added files since. The gate is **zero
failures**, never an absolute.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1: **`exit=0`, no output.** `packages/ui` is clean at the
merge-base and has stayed clean through every task. Any error at the end of this
one is this task's.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected — contract §1: **`6`**, all `TS2322` in `src/hooks/useEnrichment.ts` at
110, 111, 285, 286, 657 and 658. **"No errors" is false for this workspace.**

Then four one-line checks on what this task stands on. A failure means an earlier
task regressed and the repair belongs *there*:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
wc -l packages/ui/src/components/navigation/ProjectList.tsx
grep -c 'role="button"' packages/ui/src/components/navigation/ProjectList.tsx
grep -n 'export interface ProjectRowIndicatorsProps' -A 6 packages/ui/src/components/navigation/ProjectRowIndicators.tsx
grep -c 'isLocked && .bg-background hover:bg-background border-l-border' packages/ui/src/components/navigation/ProjectList.tsx
```

Expected, in order: **`374`** (Task 8's post-edit size); **`0`** (contract §9's
restructure is already in the tree); the five props of contract §2 with `isPro`
**required** and no `activityStatus`; **`1`** (Task 1's locked-row string, which
this task reproduces byte-for-byte).

---

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/ProjectList.row.test.tsx`.
The `__tests__/` directory already exists (Task 1 created it; Tasks 4 and 8 added
to it). `packages/ui/vitest.config.ts:14` sets `globals: false`, so every helper
is imported and `afterEach(cleanup)` is explicit — the house convention, since
nothing auto-cleans without globals.

```tsx
/**
 * Task 9 — the row after the inversion.
 *
 * Task 8's `ProjectList.trigger.test.tsx` pins the trigger and the row's
 * interaction model. This file pins the other half: the three controls the row
 * used to carry are gone, and what replaced them is a report.
 *
 * Two kinds of assertion live here that neither Task 4's component test nor
 * Task 8's trigger test can make:
 *
 * 1. INTEGRATION. `ProjectRowIndicators` is tested in isolation by Task 4, so
 *    what is still unproven is that the ROW hands it the right inputs — the
 *    tier (so a stale `locked` normalises to `inactive` exactly as the row's
 *    own styling does) and the list-level `deprioritized` derivation.
 * 2. STRUCTURE. Task 4's hand-off #4: Testing Library models neither
 *    presentational children nor container-`aria-label` precedence, so a
 *    `getByRole('img')` query passes green against an accessibility tree that
 *    contains nothing. The assertions that actually catch a regression to
 *    `<div role="button" aria-label={project.name}>` are structural.
 *
 * `packages/ui/vitest.config.ts:14` sets `globals: false`, so every helper is
 * imported and `afterEach(cleanup)` is explicit.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { ProjectList, type ProjectListProps } from '../ProjectList';
import type { ProjectSummary } from '../../../types';

/**
 * Read the subject off disk, the way `ProjectList.tokens.test.ts` does. A
 * removed *prop* leaves no runtime trace — a control that is never rendered
 * because its handler was not passed looks exactly like a control that no
 * longer exists — so the deletion itself is asserted against the source, and
 * `tsc` (which fails on the story and on App.tsx if a call site still passes
 * one) is the second half of the same gate.
 */
const SRC = readFileSync(resolve(__dirname, '..', 'ProjectList.tsx'), 'utf-8');

const REMOVED = [
  'onDeleteProject',
  'onArchiveProject',
  'onToggleActive',
  'onToggleStar',
  'onCyclePriority',
  'onDelete',
  'onArchive',
  'isDeprioritized',
];

const KEPT = [
  'onUnarchiveProject',
  'exclusiveProjectId',
  'deprioritized',
  'onToggleOperations',
  'operationsProjectId',
  'ProjectRowIndicators',
];

afterEach(cleanup);

const projects: ProjectSummary[] = [
  {
    id: 'p1',
    name: 'Alpha',
    path: '/a',
    mode: 'standalone',
    status: 'fresh',
    activity_status: 'active',
    priority_level: 'boost',
    auto_rebuild_enabled: true,
    status_known: true,
  },
  {
    id: 'p2',
    name: 'Beta',
    path: '/b',
    mode: 'standalone',
    status: 'building',
    activity_status: 'inactive',
    priority_level: 'none',
    auto_rebuild_enabled: false,
    status_known: true,
  },
];

const lockedOnly: ProjectSummary[] = [
  {
    id: 'p3',
    name: 'Gamma',
    path: '/g',
    mode: 'standalone',
    status: 'pending',
    activity_status: 'locked',
    priority_level: 'none',
    auto_rebuild_enabled: false,
    status_known: false,
  },
];

function setup(over: Partial<ProjectListProps> = {}) {
  const onProjectSelect = vi.fn();
  const view = render(
    <ProjectList
      projects={projects}
      selectedProjectId="p1"
      onProjectSelect={onProjectSelect}
      onAddProject={vi.fn()}
      onToggleOperations={vi.fn()}
      operationsProjectId={null}
      {...over}
    />,
  );
  const row = (id: string) => {
    const el = view.container.querySelector(`[data-project-id="${id}"]`);
    if (!el) throw new Error(`no row for ${id}`);
    return el as HTMLElement;
  };
  return { onProjectSelect, container: view.container, row };
}

describe('ProjectList row — the controls are gone', () => {
  it('renders no inline active toggle', () => {
    setup();
    expect(screen.queryAllByRole('switch')).toHaveLength(0);
  });

  it('renders no inline delete control', () => {
    setup();
    expect(screen.queryAllByRole('button', { name: /remove project/i })).toHaveLength(0);
  });

  it('renders no priority control', () => {
    setup();
    expect(screen.queryAllByRole('button', { name: /priority/i })).toHaveLength(0);
  });

  it('leaves each row exactly two buttons: its name and its operations trigger', () => {
    const { row } = setup();
    expect(row('p1').querySelectorAll('button')).toHaveLength(2);
    expect(row('p2').querySelectorAll('button')).toHaveLength(2);
  });

  it('leaves a locked row the same two, so archiving is not a dead end', () => {
    const { row } = setup({ projects: lockedOnly, selectedProjectId: undefined });
    expect(row('p3').querySelectorAll('button')).toHaveLength(2);
  });
});

describe('ProjectList row — what it reports instead', () => {
  it('reports each row’s activity', () => {
    const { row } = setup();
    expect(row('p1').querySelector('[aria-label="Active"]')).not.toBeNull();
    expect(row('p2').querySelector('[aria-label="Inactive"]')).not.toBeNull();
  });

  it('reports auto-build on the configured project only, and never claims it is running', () => {
    const { row } = setup();
    expect(screen.getAllByRole('img', { name: 'Auto-build configured' })).toHaveLength(1);
    expect(row('p1').querySelector('[aria-label="Auto-build configured"]')).not.toBeNull();
  });

  it('reports priority as a glyph rather than a control', () => {
    setup();
    const star = screen.getByRole('img', { name: 'Boosted priority' });
    expect(star.closest('button')).toBeNull();
  });

  it('reports build status on an unselected row, because status is known there too', () => {
    const { row } = setup();
    expect(row('p2').querySelector('[aria-label="Building"]')).not.toBeNull();
  });

  it('reports no build status while the status is unknown', () => {
    setup({ projects: lockedOnly, selectedProjectId: undefined });
    expect(screen.queryByRole('img', { name: 'Pending' })).toBeNull();
  });
});

describe('ProjectList row — queued behind an exclusive project', () => {
  it('marks every row but the holder', () => {
    const { row } = setup({ exclusiveProjectId: 'p1' });
    const queued = screen.getAllByRole('img', { name: 'Queued behind an exclusive project' });
    expect(queued).toHaveLength(1);
    expect(row('p2').querySelector('[aria-label="Queued behind an exclusive project"]')).not.toBeNull();
  });

  it('marks nothing when no project holds exclusive priority', () => {
    setup();
    expect(screen.queryByRole('img', { name: 'Queued behind an exclusive project' })).toBeNull();
  });
});

describe('ProjectList row — locked rows', () => {
  it('shows one padlock, not two', () => {
    const { row } = setup({ projects: lockedOnly, selectedProjectId: undefined });
    expect(screen.getAllByRole('img', { name: 'Locked' })).toHaveLength(1);
    // The scrim survives as a positioning host with no fill and no content;
    // the single padlock is the strip's, inside the row's z-10 content.
    const scrim = row('p3').querySelector('.pointer-events-none');
    expect(scrim).not.toBeNull();
    expect(scrim!.querySelectorAll('svg')).toHaveLength(0);
  });

  it('agrees with the row body that a paid tier has no locked projects', () => {
    setup({ projects: lockedOnly, selectedProjectId: undefined, isPro: true });
    expect(screen.getByRole('img', { name: 'Inactive' })).toBeTruthy();
    expect(screen.queryByRole('img', { name: 'Locked' })).toBeNull();
  });
});

describe('ProjectList row — structural accessibility', () => {
  it('puts no indicator inside a button, so none becomes a presentational child', () => {
    setup();
    for (const name of ['Active', 'Auto-build configured', 'Boosted priority', 'Fresh']) {
      const glyph = screen.getByRole('img', { name });
      expect(glyph.closest('button')).toBeNull();
      expect(glyph.closest('[role="button"]')).toBeNull();
    }
  });

  it('carries no container aria-label that would swallow the row contents', () => {
    const { row } = setup();
    expect(document.querySelector('[role="button"][aria-label]')).toBeNull();
    expect(row('p1').getAttribute('aria-label')).toBeNull();
  });

  it('names the row control with the project name alone, not the path', () => {
    setup();
    expect(screen.getByRole('button', { name: 'Alpha' }).textContent).toBe('Alpha');
  });
});

describe('ProjectList prop surface after the inversion', () => {
  it('drops every control prop the row no longer owns', () => {
    expect(REMOVED.filter((name) => SRC.includes(name))).toEqual([]);
  });

  it('keeps the props the report still needs', () => {
    expect(KEPT.filter((name) => !SRC.includes(name))).toEqual([]);
  });

  it('holds no local state and imports no control primitive', () => {
    // `confirmingDelete` was the row's only state; the star and the toggle were
    // its only other controls. Their imports go with them or `noUnusedLocals`
    // (tsconfig.json:15) fails the build.
    expect(SRC).not.toContain('useState');
    expect(SRC).not.toContain('primitives/Toggle');
    expect(SRC).not.toMatch(/\bStar\b/);
  });
});
```

Four notes on the fixtures and the queries, each load-bearing:

- **`p2` is unselected and `status: 'building'` with `status_known: true`.** That
  is contract §5's whole point: `projectStatuses` is a never-cleared accumulator
  and `deriveStatus` returns `'building'` from its `building` argument before it
  consults `ps`, so a project the user has switched away from still has truthful
  status. A `selected`-gated dot would hide it. The assertion is scoped to `p2`'s
  row precisely so "it renders somewhere" cannot pass for it.
- **The source-read block is not decoration.** A prop that is removed leaves no
  runtime trace: a `<Toggle>` that never renders because `onToggleActive` was not
  passed is indistinguishable from a `<Toggle>` that no longer exists. The three
  runtime "controls are gone" assertions are therefore vacuously true today and
  are kept only as regression guards; the deletion itself is asserted against the
  file, the way `ProjectList.tokens.test.ts` already does in this directory, and
  against `tsc`, which fails on the two call sites.
- **`'onDelete'` and `'onArchive'` are substring checks that also cover
  `onDeleteProject` and `onArchiveProject`; `'onUnarchiveProject'` contains
  neither**, so the KEPT and REMOVED lists do not fight. Verified by hand against
  both lists.
- **`getByRole('button', { name: 'Alpha' })` is an exact match**, and the last
  test pins `textContent` too. The row's accessible name comes from its text
  content and never from an `aria-label` (contract §9); `title={project.path}` on
  the name button is a fallback that content outranks, so the path never leaks
  into the name.

---

- [ ] **Step 2: Run it and watch it fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.row.test.tsx 2>&1 | tail -4
```

Expected — **14 of the 20 fail**:

```
 Test Files  1 failed (1)
      Tests  14 failed | 6 passed (20)
```

| Failing test | Why it fails today |
|---|---|
| leaves each row exactly two buttons | three more: star, toggle, delete |
| leaves a locked row the same two | the locked row's `X` is permanently visible (`:282`) |
| reports each row's activity | no strip is rendered |
| reports auto-build… | no strip |
| reports priority as a glyph | no strip; the star is a `<button>` |
| reports build status on an unselected row | no strip |
| marks every row but the holder | the queued signal is a red `<Star>` inside a button, with no `role="img"` |
| shows one padlock, not two | the scrim's badge is still there |
| agrees with the row body… on Pro | no strip |
| puts no indicator inside a button | no indicator exists to look at |
| carries no container aria-label | `row('p1')` throws — `data-project-id` is not on the row yet |
| drops every control prop | all eight names are still in the source |
| keeps the props the report still needs | `deprioritized` and `ProjectRowIndicators` are absent |
| holds no local state… | `useState`, `primitives/Toggle` and `Star` are all present |

The six that pass now and must keep passing: the three runtime control guards
(vacuous — this `setup()` passes no control handler, so nothing renders them),
*reports no build status while the status is unknown*, *marks nothing when no
project holds exclusive priority*, and *names the row control with the project
name alone* (Task 8 already made the name a real button).

---

- [ ] **Step 3: Replace `ProjectList.tsx`**

Replace the whole file. It is a rewrite rather than a sequence of deletions
because the `{confirmingDelete ? … : …}` ternary and its `<>` fragment come out,
which re-indents the entire row body — a patch would be less reviewable than the
result.

Three things in here are **carried forward verbatim and must not be
paraphrased**: Task 1's locked-row `cn()` branch with its comment, Task 1's
fill-less scrim host with its comment, and Task 8's trigger `<button>`. Two of
Task 8's comments are trimmed where this commit makes them false, and nothing
else: the wrapper comment no longer lists the star, the toggle and the delete
among the row's real buttons, and the trigger's `relative z-20` comment no longer
says "the same treatment the row's own delete button already uses", because that
button is gone.

```tsx
import type { ReactNode } from 'react';
import type { ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { FolderPlus, SlidersHorizontal } from 'lucide-react';
import { Button } from '../primitives/Button';
import { ProjectRowIndicators } from './ProjectRowIndicators';

export interface ProjectListProps {
  projects: ProjectSummary[];
  selectedProjectId?: string;
  onProjectSelect: (projectId: string) => void;
  onAddProject: () => void;
  /**
   * Click-to-unarchive for a locked row. The operations panel offers the same
   * thing by name; this is the pre-existing shortcut and the only reason a
   * locked row responds to a click at all.
   */
  onUnarchiveProject?: (projectId: string) => void;
  /**
   * ID of the project that currently holds exclusive priority, if any.
   * Read-only. It is a list-level fact — it depends on the other rows — so the
   * list derives `deprioritized` per row and hands it to ProjectRowIndicators,
   * which owns the glyph.
   */
  exclusiveProjectId?: string | null;
  isPro?: boolean;
  /** Open or close the operations panel for a project. Receives the project id. */
  onToggleOperations?: (projectId: string) => void;
  /**
   * Id of the project whose operations panel is open, or null.
   *
   * The panel binds to its own project, not to `selectedProjectId` (contract
   * §8): a locked row can never become the selected row on the Free tier
   * (`handleClick`, `:72-82`, returns before `onClick()`), so a
   * selection-gated panel would leave an archived project with no lifecycle
   * controls at all once the row's own delete and archive are removed.
   */
  operationsProjectId?: string | null;
  extraActions?: ReactNode;
  beforeActions?: ReactNode;
  className?: string;
}

export interface ProjectListItemProps {
  project: ProjectSummary;
  selected: boolean;
  isPro: boolean;
  onClick: () => void;
  onUnarchive?: () => void;
  /** Whether another project holds exclusive priority. */
  deprioritized?: boolean;
  /** Opens or closes this row's operations panel. Absent = no trigger. */
  onToggleOperations?: () => void;
  /** Whether this row's operations panel is the one currently open. */
  operationsOpen?: boolean;
}

/**
 * ProjectListItem - Single project row in the sidebar.
 *
 * The row reports; the operations panel changes. The only control on the row
 * besides the name is the operations trigger.
 */
function ProjectListItem({ project, selected, isPro, onClick, onUnarchive, deprioritized, onToggleOperations, operationsOpen }: ProjectListItemProps) {
  const rawStatus = project.activity_status ?? 'active';
  // In Pro tier, there are no locked projects — only active/inactive.
  // Force any stale locked from a race condition to "inactive".
  const status = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;
  const isLocked = status === 'locked';
  const isInactive = status === 'inactive';

  const handleClick = () => {
    if (isLocked && !isPro) {
      // Locked projects on Free tier shouldn't be selectable
      // Instead, they might trigger an upsell modal (handled by parent or via unarchive)
      if (onUnarchive) {
        onUnarchive();
      }
      return;
    }
    onClick();
  };

  return (
    <div
      data-project-id={project.id}
      className={cn(
        'w-full text-left px-4 py-3 border-b border-border group relative overflow-hidden',
        'hover:bg-surface-raised transition-colors cursor-pointer',
        selected ? 'bg-surface-raised border-l-4 border-l-primary' : 'border-l-4 border-l-transparent',
        // --background is the one ground token that differs from the list's
        // --surface in BOTH themes; --muted is byte-identical to --surface in
        // dark (tokens/index.css:248 vs :235) and to --surface-raised in light
        // (:187 vs :175), so it would paint nothing. hover: is pinned too, or
        // hovering a locked row restores the ground it was recessed from. The
        // rail carries the cue in light, where the fill delta is only 2pt L.
        isLocked && 'bg-background hover:bg-background border-l-border',
        isInactive && 'opacity-90', // Slightly reduce opacity for paused/read-only
      )}
      // No role="button", no tabIndex, no onKeyDown here (contract §9). This
      // row holds a real button — the name below — and the operations trigger,
      // and interactive content inside role="button" is invalid ARIA. It was
      // also concretely wrong: a keypress on a nested control bubbled to the
      // row's own handler (stopPropagation on a click handler does not
      // intercept a keydown) AND fired the control's default activation, two
      // handlers per keystroke; and the handler never called preventDefault,
      // so Space scrolled the sidebar.
      // The click below stays as a mouse convenience for the row background.
      // The keyboard path is the name button.
      onClick={handleClick}
    >
      {isLocked && (
        /* Positioning host for the padlock only - no fill. It sits at
           z-0 beneath the row content (`relative z-10`), so it cannot dim
           anything; the content's own `opacity-40` does that. A second
           wash in the row's own ground token would composite to zero. The
           recess lives on the row element's isLocked branch. */
        <div className="absolute inset-0 z-0 flex items-center justify-center pointer-events-none" />
      )}
      <div className="flex items-center justify-between gap-2 relative z-10">
        <div className={cn("flex items-center gap-1.5 min-w-0", isLocked && "opacity-40")}>
          {/* Contract §9: selection is a real <button>, so the operations
              trigger is a sibling rather than a control nested inside a
              role="button" div. The row's accessible name still comes from
              its text content — never from an aria-label, which would
              override every indicator beside it. */}
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); handleClick(); }}
            title={project.path}
            className="font-medium text-sm truncate max-w-[200px] text-left bg-transparent border-0 p-0 rounded-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary"
          >
            {project.name}
          </button>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <ProjectRowIndicators
            project={project}
            isPro={isPro}
            deprioritized={deprioritized}
          />
          {onToggleOperations && (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onToggleOperations(); }}
              aria-label={`Project operations for ${project.name}`}
              aria-expanded={!!operationsOpen}
              title="Project operations"
              className={cn(
                // relative z-20 / pointer-events-auto: a locked row's
                // padlock host is an absolutely positioned sibling, so the
                // controls have to sit above it.
                'p-1 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-all relative z-20 pointer-events-auto',
                // Calm by default; permanent on the selected row, on the row
                // whose panel is open, and on locked rows — which cannot be
                // selected and would otherwise have no reachable controls at
                // all (contract §8).
                !(selected || operationsOpen || isLocked) && 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100',
              )}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
      <span className={cn("text-xs text-text-muted truncate block mt-1 relative z-10", isLocked && "opacity-40")}>
        {project.path}
      </span>
    </div>
  );
}

/**
 * ProjectList - List of registered projects in sidebar
 */
export function ProjectList({
  projects,
  selectedProjectId,
  onProjectSelect,
  onAddProject,
  onUnarchiveProject,
  exclusiveProjectId,
  isPro = false,
  onToggleOperations,
  operationsProjectId = null,
  extraActions,
  beforeActions,
  className,
}: ProjectListProps) {
  return (
    <div className={cn('flex flex-col h-full bg-surface overflow-hidden relative', className)}>
      {/* Scrollable Project List */}
      <div className="flex-1 overflow-y-auto">
        {projects.length === 0 ? (
          <div className="p-4 text-center text-text-muted text-sm italic py-8">
            No projects yet
          </div>
        ) : (
          projects.map((project) => (
            <ProjectListItem
              key={project.id}
              project={project}
              selected={project.id === selectedProjectId}
              isPro={isPro}
              onClick={() => onProjectSelect(project.id)}
              onUnarchive={onUnarchiveProject ? () => onUnarchiveProject(project.id) : undefined}
              deprioritized={!!exclusiveProjectId && exclusiveProjectId !== project.id}
              onToggleOperations={onToggleOperations ? () => onToggleOperations(project.id) : undefined}
              operationsOpen={operationsProjectId === project.id}
            />
          ))
        )}
      </div>
      {beforeActions && (
        <div className="flex-shrink-0 border-t border-border">
          {beforeActions}
        </div>
      )}
      <div className="px-2 py-2 border-t border-border flex gap-1.5">
        <Button
          onClick={onAddProject}
          variant="outline"
          size="sm"
          className="flex-1 bg-surface hover:bg-surface-raised"
          icon={FolderPlus}
        >
          Add Project
        </Button>
        {extraActions && (
          <div className="flex-1 [&>div]:w-full [&_button:first-child]:w-full">
            {extraActions}
          </div>
        )}
      </div>
    </div>
  );
}
```

Why the two structural decisions inside are what they are:

- **The strip sits before the trigger in the right-hand group**, and the group
  gains `shrink-0` while the outer flex row gains `gap-2`. Reading order is
  *what is true about this project*, then *the control that changes it*, which is
  the same left-to-right logic the strip uses internally (Task 4). `shrink-0` plus
  the name's `min-w-0` keeps a long project name truncating instead of crushing
  the indicators — the row is `overflow-hidden`, so a squeezed strip would be
  silently clipped rather than wrapped.
- **The left group survives with a single child.** It carries
  `isLocked && "opacity-40"`, which Task 1 explicitly froze ("Do not touch
  `isLocked && "opacity-40"`"), and `min-w-0`, which is what makes `truncate`
  work inside a flex parent. Keeping the strip *outside* it is deliberate: the
  padlock and the build dot on a locked row must stay legible at full opacity,
  because they are the row's only remaining report.

---

- [ ] **Step 4: Run it and watch it pass — with every earlier test in this folder**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation 2>&1 | tail -8
```

Expected — **+20 tests in `ProjectList.row.test.tsx`**, and **zero failures**
across the folder. Four files run here, and three of them are frozen tests that
this rewrite could plausibly have broken:

| File | Owner | Why it is at risk, and why it holds |
|---|---|---|
| `ProjectList.tokens.test.ts` (14) | Task 1 | reads this file off disk: no `surface-elevated` / `surface-muted` / `surface-base` / `surface-sunken`, no `-destructive` colour class, no `var(--color-*)`, `surface-raised` still present, and the locked ground and container ground resolve to different declared tokens in both themes. The rewrite keeps `bg-background hover:bg-background border-l-border` and `bg-surface`, and the star block it deletes was the last `fill-primary`/`drop-shadow` site |
| `ProjectRowIndicators.test.tsx` (25) | Task 4 | untouched component |
| `ProjectList.trigger.test.tsx` (9) | Task 8 | passes no removed prop, so it needs no edit. Its `getAllByRole('button', { name: /project operations/i })` still finds two, its exact `getByRole('button', { name: 'Alpha' })` still resolves to the name button, and `container.querySelectorAll('[role="button"]')` is still empty |
| `ProjectList.row.test.tsx` (20) | this task | new |

If `ProjectList.trigger.test.tsx` goes red here, the trigger was re-typed rather
than moved — compare it against Task 8's Step 3(g), which is the canonical copy.

---

- [ ] **Step 5: Fix the one story that passes the removed props**

`packages/ui/tsconfig.json:25` is `"include": ["src"]` with no exclude, so
`src/stories/` is typechecked. `FullDashboard.stories.tsx` is the only story that
passes any removed prop — `stories/navigation/AppShell.stories.tsx:37,67` passes
only `projects`, `selectedProjectId`, `onProjectSelect` and `onAddProject`:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui
grep -rn 'onDeleteProject\|onArchiveProject\|onToggleActive\|onToggleStar\|onCyclePriority\|isDeprioritized' src/stories/
```

Expected: exactly four hits, all in `src/stories/dashboard/FullDashboard.stories.tsx`
— `:1432`, `:1433`, `:1435`, `:1436`.

**(a) Delete four JSX attributes** (`:1432-1436`; `onUnarchiveProject` stays):

```diff
                 projects={projects}
                 selectedProjectId="demo-project"
                 onProjectSelect={noop}
                 onAddProject={noop}
-                onDeleteProject={noop}
-                onArchiveProject={noop}
                 onUnarchiveProject={noop}
-                onToggleActive={handleToggleActive}
-                onCyclePriority={handleCyclePriority}
                 isPro={true}
```

**(b) Delete the two handlers that orphans, and the setter they were the only
users of.** Replace `:1022-1039`:

```tsx
    // Single demo project, lifted to state so the active/inactive toggle
    // and the star priority cycle actually work in the demo.
    const [projects, setProjects] = useState<ProjectSummary[]>([initialMockProject]);
    const handleToggleActive = useCallback((projectId: string, active: boolean) => {
      setProjects((prev) => prev.map((p) =>
        p.id === projectId ? { ...p, activity_status: active ? 'active' : 'inactive' } : p
      ));
    }, []);
    const handleCyclePriority = useCallback((projectId: string) => {
      setProjects((prev) => prev.map((p) => {
        if (p.id !== projectId) return p;
        const next: ProjectSummary['priority_level'] =
          p.priority_level === 'none' ? 'boost' :
          p.priority_level === 'boost' ? 'exclusive' :
          'none';
        return { ...p, priority_level: next };
      }));
    }, []);
```

with:

```tsx
    // Single demo project. The row carries no controls any more, so nothing
    // here mutates it — the operations panel owns every write.
    const [projects] = useState<ProjectSummary[]>([initialMockProject]);
```

`useState` and `useCallback` both keep other readers in this file (`useCallback`
at `:1069`, `:1086`, `:1102`, `:1116`, `:1127` pre-edit), and `projects` is still
read at `:1428`. The file goes 1500 → 1481 lines.

---

- [ ] **Step 6: The `packages/ui` gate — the whole suite, then `tsc`**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected: **zero failures**, and **+1 test file / +20 tests** over the Step 0
reading. Nothing outside `src/components/navigation/__tests__/` should move: no
other test in the package renders `ProjectList`.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected: **`exit=0`, no output** — contract §1's `packages/ui` baseline,
unchanged.

This is the load-bearing step, and it is the only thing that catches three of
this task's four failure modes. Vitest does not typecheck; the dashboard's own
`tsc` resolves `@prep/ui` to `packages/ui/src/index.ts` and so pulls in only
*imported* sources, never `src/stories/` and never this package's test files. A
`TS6133` from the sweep, a `TS2322` in the story, or a `TS6133` in the new test
file would otherwise surface for the first time three tasks later.

If it prints `TS6133 … 'setProjects' is declared but its value is never read`,
Step 5(b) was applied by halves.

---

- [ ] **Step 7: Rewire `App.tsx`**

Two edits, both pure removals of things this task orphaned. **Line numbers are
post-Task-8** (the file is 1436 lines when this task starts). Apply **bottom-up**
— (b) then (a) — or re-grep the anchor text after the first.

**(a) `:249` — the hook destructure.** `handleToggleStar` and
`handleCyclePriority` have exactly one reader each, both deleted in (b):

```diff
-    handleToggleActive, handleToggleStar, handleCyclePriority, handleSetPriority,
+    handleToggleActive, handleSetPriority,
```

`handleToggleActive` stays: Task 8's `overlay` passes it as `onSetActive`
(`:1291-1330`). `useProjectManager.ts` is **not** edited — both removed names are
still members of the hook's return object (`:809` and the line above it,
post-Task-8), which counts as a use, so nothing there goes red. Deleting them is a
separate change to a file Task 8 rewrote one commit ago; it is a TODO row below.

**(b) `:1260-1267` — the `<ProjectList>` props.** Delete the seven lines the row
no longer accepts (`:1262`, `onUnarchiveProject`, sits between them and stays),
and keep the three the row still takes — `onUnarchiveProject`,
`exclusiveProjectId`, `isPro`:

```diff
                 onProjectSelect={setSelectedProjectId}
                 onAddProject={() => setAddModalOpen(true)}
-                onDeleteProject={handleDeleteProject}
-                onArchiveProject={handleArchiveProject}
                 onUnarchiveProject={handleUnarchiveProject}
-                onToggleActive={(projectId: string, active: boolean, touch?: boolean) => {
-                  handleToggleActive(projectId, active, touch)
-                }}
-                onToggleStar={handleToggleStar}
-                onCyclePriority={handleCyclePriority}
                 exclusiveProjectId={exclusiveProjectId}
                 isPro={isPro}
                 operationsProjectId={opsProjectId}
```

Nothing else is orphaned, and every one of these was grepped rather than assumed:

- `handleDeleteProject`, `handleArchiveProject` and `handleToggleActive` stay
  alive through Task 8's `overlay` — `onDelete`, `onArchive` and `onSetActive`.
- `handleUnarchiveProject` has two readers: this prop and the panel's
  `onUnarchive`.
- **`exclusiveProjectId` stays.** Its `useMemo` (`:292-295`) keeps its single
  reader, and the prop keeps feeding the row's `deprioritized` derivation, which
  is what renders the queued glyph inside `ProjectRowIndicators` (Task 4 hand-off
  #2). Deleting it — as one audit finding proposed — would silently retire the
  only answer the UI gives to "why is my project not building".
- `handleToggleStar` and `handleCyclePriority` have no other reader anywhere in
  `src/prep/dashboard/src` — verified with
  `grep -rn 'handleToggleStar\|handleCyclePriority' src/prep/dashboard/src`, which
  returns only these two lines, the destructure in (a), and the hook's own
  definitions and return entries.

No state is added and no effect is added, so contract §12 has nothing new to
catch here: `opsProjectId` and the panel-reset effect are Task 8's and are already
positioned after the `useProjectManager` destructure.

---

- [ ] **Step 8: The dashboard gates, against the recorded baseline**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -E 'error TS' | grep -v '^src/hooks/useEnrichment\.ts' || echo "OK: nothing outside the contract §1 baseline"
```

Expected: **`OK: nothing outside the contract §1 baseline`**. Any line printed is
this task's — most likely a `TS6133` from Step 7(a) applied without 7(b), or a
`TS2322 … 'onToggleStar' does not exist on type 'ProjectListProps'` from 7(b)
applied without Step 3.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected: **`6`** — contract §1's six `TS2322`s in `src/hooks/useEnrichment.ts` at
110, 111, 285, 286, 657 and 658. They predate this branch, no task in this plan
edits that file, and **they are not yours — do not fix them.** The two commands
are both needed: the first proves nothing new appeared, the second proves nothing
old was "helpfully" cleaned up.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm test -w code-index-dashboard 2>&1 | tail -4
```

Expected: **zero failures**, **+0 tests** — this task adds no dashboard test.
Task 2's two files are the ones to watch: `toProjectSummary.test.ts` is untouched
by anything here, and `saveConfigRefresh.test.tsx` drives selection through the
auto-select effect, which this task does not edit.

---

- [ ] **Step 9: Walk the row in the running app**

Three of this task's outcomes are invisible to a happy-dom test — that the strip
*fits*, that the locked row reads as recessed with one padlock, and that nothing
destructive is one hover-click away any more.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm run dev
```

1. Hover a project row. **Nothing destructive appears.** The `×` is gone; the
   sliders glyph fades in at the right, and it is the only control besides the
   name.
2. Read a row that is *not* selected and has been built at least once this
   session: its build dot is painted. Switch projects and look again — it is still
   painted, because status is knowledge, not selection.
3. On a project with auto-build configured in Settings → Trace & Indexing, the
   refresh glyph appears. Hover it with a screen reader running: it says
   **"Auto-build configured"**, never "on" or "running" (contract §6 — the live
   watcher is a different switch, and that divergence is a TODO row, not a lie the
   UI is allowed to tell).
4. Give one project exclusive priority from its operations panel. Every *other*
   row grows the queued glyph; the holder grows the exclusive star with its glow.
5. On the Free tier, archive a spare project from its panel. Its row recesses to
   `--background` with a grey left rail, shows **exactly one** padlock — in the
   indicator strip, not a badge floating in the row's centre — and its trigger is
   permanently visible. Open it and use *Unarchive project*.
6. Make one project's name long enough to truncate. The name ellipsises; the
   indicators and the trigger stay put and stay fully visible.
7. Tab through a row: the name is a focus stop that selects, the trigger is the
   next stop, and neither fires the other. No indicator is a focus stop.

---

- [ ] **Step 10: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/components/navigation/ProjectList.tsx \
        packages/ui/src/components/navigation/__tests__/ProjectList.row.test.tsx \
        packages/ui/src/stories/dashboard/FullDashboard.stories.tsx \
        src/prep/dashboard/src/App.tsx
git commit -m "refactor(ui): the project row reports state instead of holding controls

The inline active toggle, the priority star and the hover delete that turned the
row into a confirmation form all come off. Each of them has a named home in the
operations panel now, where delete keeps the tier meaning the row encoded --
purge on Free, leave the index on Pro -- instead of being one hover and two
clicks from any row in the list.

What replaces them is a report. ProjectRowIndicators renders activity,
auto-build, priority, queued-behind-exclusive and build status, none of it
focusable and none of it inside a button, so nothing on the row is both a claim
and a control. Build status is gated on whether the status is known rather than
on whether the row is selected: the status map is a never-cleared accumulator
and a building project stays building after you switch away from it, so hiding
it on unselected rows was hiding something true.

The locked row loses the padlock badge floating in its middle and keeps the one
in the indicator strip. The strip takes the tier rather than a pre-resolved
status, so it applies the same locked-to-inactive normalisation the row applies
to its own styling and can no longer contradict the row it sits in.

Queued-behind-exclusive survives the star's removal. The list still derives it --
it depends on the sibling rows, so it cannot live inside a per-project component
-- and hands it down as a boolean; the glyph is the strip's. It is the only
answer the UI gives to why a project is not building.

App.tsx and the full-dashboard story drop the props that no longer exist, and
the two priority handlers that lose their last consumer come out of the hook
destructure with them. Both tsconfigs set noUnusedLocals and noUnusedParameters,
so the sweep is all or nothing."
```

---

### Line-number ledger for Tasks 10-12

`ProjectList.tsx` shrinks from **374 to 238 lines**;
`FullDashboard.stories.tsx` from **1500 to 1481**; `App.tsx` from **1436 to
1429**. Post-Task-9 numbers for `ProjectList.tsx`:

| Thing | Post-Task-8 | Post-Task-9 |
|---|---|---|
| icon import | `:4` | `:4` (`FolderPlus, SlidersHorizontal`) |
| `ProjectRowIndicators` import | — | `:6` |
| `ProjectListProps` | `:8-38` | `:8-42` |
| `ProjectListItemProps` | `:40-57` | `:44-56` |
| `ProjectListItem` destructure | `:62` | `:64` |
| `rawStatus` / `status` / `isLocked` / `isInactive` | `:65-69` | `:65-70` |
| `handleClick` | `:75-85` | `:72-82` |
| row wrapper `<div>` | `:88-113` | `:85-111` (`data-project-id` `:86`, `cn(` `:87-99`, comment `:100-109`, `onClick` `:110`, `>` `:111`; the wrapper closes at `:170`) |
| `isLocked &&` row-ground branch | `:99` | `:97` (comment `:91-96`) |
| scrim host | `:165-176` | `:112-119` (no inner badge) |
| inner flex row | `:177` | `:120` |
| left group (`opacity-40`, `min-w-0`) | `:178` | `:121` |
| name `<button>` | `:228-240` | `:127-134` (comment `:122-126`) |
| right-hand group `<div>` | `:243` | `:137` |
| `<ProjectRowIndicators>` | — | `:138-142` |
| operations trigger | `:244-266` | `:143-164` |
| path `<span>` | `:291-293` | `:167-169` |
| `ProjectList` destructure | `:303-321` | `:177-190` |
| list container `<div>` | `:323` | `:192` |
| `projects.map` call | `:331-348` | `:200-212` |

### Hand-offs this task creates

1. **Task 10 — the collapsed rail is a layout change, not a content filter.**
   Measured with the real compiled utilities, not estimated: `Sidebar.tsx:86` is
   `w-16` = 64px; the row's `px-4 py-3` plus `border-l-4` leaves an inner content
   box of **28px**; the indicator strip alone measures **58px** and the
   strip-plus-trigger group **84px**, against a row `clientWidth` of 60 under
   `overflow-hidden` — so roughly 40px is clipped and the trigger is entirely
   unreachable. Hiding the name and the path does not fix it. Change the row's
   horizontal budget (`px-1`, `border-l-2`) and decide explicitly how the trigger
   is reached at 64px; contract §9 also requires the collapsed row to keep an
   abbreviated visible label plus `title={project.name}`, and Task 4's `collapsed`
   prop makes the strip wrap two-up. Note that happy-dom performs no layout, so a
   DOM-presence test proves nothing here — assert `row.scrollWidth <=
   row.clientWidth` in a real browser, on the worst case: a selected project with
   `priority_level: 'exclusive'` **and** `auto_rebuild_enabled: true`.
   This task leaves the group on one flex line with `shrink-0` and the name
   `min-w-0`, so that is a padding change rather than a restructure.
2. **Task 10 — the row handle is `data-project-id`.** The row has no role to query
   by (contract §9), so scope per-row assertions with
   `container.querySelector('[data-project-id="p1"]')`. It is an attribute, not a
   prop.
3. **Task 12 — the story file still needs its story work.** This task made the
   minimum call-site repair in `FullDashboard.stories.tsx` and nothing else. Task 12
   still owns adding `ProjectList` stories, including the locked row under both the
   light and `.dark` decorators (Task 1's tracker row 3) — the treatment Task 1
   repaired is asserted but not yet reviewable — and `ProjectRowIndicators.stories.tsx`
   with Task 4's seven story names, `AutoBuildConfigured` among them (never
   `AutoBuildArmed`, contract §6).
4. **Task 12 — nothing left to remove.** After this commit,

   ```bash
   cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
   grep -rn 'onDeleteProject\|onArchiveProject\|onToggleActive\|onToggleStar\|onCyclePriority\|isDeprioritized' \
     packages/ui/src src/prep/dashboard/src
   ```

   returns **exactly one hit**: the `REMOVED` array inside
   `ProjectList.row.test.tsx`, which is the guard that asserts their absence.
   (`handleToggleActive` and `handleToggleStar` in `useProjectManager.ts` do not
   match — the prop names are not substrings of the handler names.) That is the
   check that proves the sweep was complete.

### Recorded, not fixed — do not let this commit close them

1. **`handleToggleStar` and `handleCyclePriority` are now dead product code.**
   After Step 7 they have no caller: they are defined at
   `useProjectManager.ts:605` and `:637` (post-Task-8) and returned at `:808-809`,
   and a member of a returned object is a use, so `noUnusedLocals` stays quiet and
   the tree stays green. Deleting them, their return entries and the priority
   cycle they implement is a `useProjectManager` change — a second rewrite of the
   file Task 8 rewrote one commit earlier — and it should come with a test that
   the panel's radios fully replace the cycler. Not in a row-refactor commit.
2. **The empty scrim host.** Contract §7 removes the locked row's padlock badge
   and contract §3/§4 freeze Task 1's string for the host that contained it, so
   what survives is an `absolute inset-0 z-0` div with no fill and no children —
   dead markup that renders nothing. Removing it is a one-line change to a string
   this task is forbidden to re-edit; file it against whoever next owns the
   locked-row treatment. *(Obeyed as written; recorded as a disagreement.)*
3. **Two auto-build switches that do not agree.** `config.auto_rebuild.enabled` is
   persisted intent and is what the strip reports; the live watcher starts from
   the global `localStorage['prep_index_auto_rebuild']` flag
   (`useTraceSystem.ts:136` → `useProjectManager.ts:381`). A project can report
   "auto-build configured" with no watcher running, or the reverse. Contract §6
   forbids a second editor in the panel and makes this a tracker row.
4. **The queued-behind-exclusive gate under-reports.** `scheduler.py` holds every
   *other* project with an active stage, not only the `priority_level: 'none'`
   ones, so a boosted project is held too and shows an unqualified gold star. Task
   4 preserved today's exact gate so the inversion is behaviour-neutral; widening
   the signal is a design decision to take explicitly (Task 4's T4-TODO-2).
5. **`ConfirmDialog`'s confirm button is unstyled in the product.** It defaults to
   `variant="destructive"` (`ConfirmDialog.tsx:45`) and
   `src/prep/dashboard/tailwind.config.js` maps no `destructive` colour (contract
   §10), so the panel's delete and archive confirmations render their primary
   button with no destructive styling. The fix is in a shared primitive with call
   sites far outside this plan. After this commit no `destructive` colour class
   survives in `ProjectList.tsx` itself.

---

## Task 10: Stop the collapsed sidebar unmounting the project list

`App.tsx:1226` — `:1242` by the time this task starts — wraps the whole
`<ProjectList>` in `{!sidebarCollapsed && (`, so a
collapsed sidebar cannot switch projects. With indicators on the row, collapsed is
exactly when the list matters most — and after Task 9 the row *is* the report, so
unmounting it throws away the only surface that says what every project is doing.

Deleting the conditional is not enough, and doing only that makes the app worse in
two measurable ways.

1. **That wrapper is the only thing gating `beforeActions` and `extraActions`.**
   `beforeActions` carries the 472-line `SidebarPipelineQueue` — with a 10s
   `setInterval` poll (`SidebarPipelineQueue.tsx:193`) — and a second,
   *full-width* `SidebarAIGateway`, while the `Sidebar`'s own `footer` already
   renders the collapsed gateway when and only when `sidebarCollapsed`
   (`App.tsx:1234-1240` post-Task-9). `SidebarAIGateway` branches on its own `collapsed` prop
   (`:19`, `:305`, `:327`), and the `beforeActions` instance is not given one. So
   removing the wrapper alone renders the same stateful widget twice, starts a
   poller behind a rail nobody can read, and drops the `PanelPicker` and a
   `whitespace-nowrap` "Add Project" button (`Button.tsx:8`) into 64px of
   `overflow-hidden` (`ProjectList.tsx:192` post-Task-9, `Sidebar.tsx:86` →
   `w-16`).
2. **A rail row still has to identify itself.** Hiding the name and the path and
   leaving four glyphs produces a column of anonymous dots; the row's only
   tooltip is `title={project.path}` on the name button, which disappears with it.
   Contract §9 settles this: *"the collapsed row keeps an abbreviated visible
   label plus `title={project.name}` — identity is never hidden entirely."* The
   collapsed row therefore gets a real layout — a monogram button carrying the
   full name as its accessible name and its hover text, the indicator strip
   beneath it, the operations trigger beneath that — not a filter over the
   expanded one.

### What this consumes from the nine frozen tasks before it

- **Task 1** owns `ProjectList.tsx`'s locked-row colours (contract §3). The rail
  row carries the same branch **verbatim** —
  `isLocked && 'bg-background hover:bg-background border-l-border'` — because
  `ProjectList.tokens.test.ts` extracts it with
  `/isLocked && '([^']*\bbg-[^']*)'/` (first match in the file) and resolves it
  through the real token tables. A paraphrase in the rail branch turns that frozen
  test red even though the expanded row is untouched.
- **Task 3** gave `StatusBadge` its `dot` variant; reached only through the strip.
- **Task 4** owns `ProjectRowIndicators` and its `collapsed?: boolean` prop, which
  swaps `gap-1.5` for `flex-wrap justify-center gap-1` in the strip's own `cn()`
  call and drops the hairline rule between the two dot groups (its
  `{!collapsed && <span aria-hidden="true" className="… w-px h-3 bg-border …" />}`
  guard). This task is the only caller that passes it. The props are contract §2's five:
  `project`, required `isPro`, `deprioritized?`, `collapsed?`, `className?` —
  there is no `activityStatus` and no `selected`.
- **Task 5** added `AppShellProps.overlay?: ReactNode`. Untouched here; the
  collapse flag does not reach it.
- **Task 8** made the row's name a real `<button>`, dropped `role="button"` from
  the wrapper, added the every-row trigger with `aria-expanded` and **no**
  `aria-controls`, and added `opsProjectId` to `App.tsx`. The rail row mirrors all
  of it.
- **Task 9** left `ProjectList.tsx` at **238 lines**, put `data-project-id` on the
  row wrapper as the per-row test handle, and recorded the 64px measurement this
  task acts on (its hand-off #1): at `w-16` the expanded row's `px-4 py-3` plus
  `border-l-4` leaves a **28px** content box, against a **58px** strip and an
  **84px** strip-plus-trigger group — roughly 40px clipped and the trigger
  entirely unreachable. It also left the action group on one flex line with
  `shrink-0` and the name `min-w-0`, so this is a layout swap rather than a
  restructure. Its `ProjectList.row.test.tsx` reads the file off disk, so nothing
  added here may contain `onDeleteProject`, `onArchiveProject`, `onToggleActive`,
  `onToggleStar`, `onCyclePriority`, `onDelete`, `onArchive`, `isDeprioritized`,
  `useState`, `primitives/Toggle`, or the word `Star`.

### Where this departs from the pass-3a draft of this task, and why

| # | The draft had | The authority | Resolution |
|---|---|---|---|
| 1 | `<ProjectRowIndicators project={project} activityStatus={status} … />` | Contract §2: the prop is `isPro: boolean`, required; there is no `activityStatus` | `isPro={isPro}` plus `collapsed`. The component applies the Pro `locked`→`inactive` normalisation itself, from the same input the row uses. |
| 2 | `aria-controls="project-operations-panel"` on the rail trigger | Contract §8: "**No `aria-controls`.** … `aria-expanded` only." | Absent. Task 8's frozen trigger test asserts its absence, and re-typing the trigger from the old plan text would have turned it red. |
| 3 | `isLocked && 'bg-muted/30'` on the rail row and `bg-muted/50` on a scrim | Contract §3/§4: Task 1's strings, verbatim; `bg-muted` paints nothing | The row carries Task 1's exact branch. **No scrim at all** in the rail: contract §7 gives the locked row one padlock and it is the strip's glyph, and Task 9 already emptied the expanded scrim of content — repeating an empty `absolute inset-0` div in a second layout is dead markup, not a carried-forward string. |
| 4 | a template-literal `title` of `name — path` | Contract §9 spells the attribute: `title={project.name}` | `title={project.name}`. The path is the one thing the rail genuinely cannot afford, and the contract is explicit. Recorded as a disagreement below — the path is the only thing that disambiguates two projects with the same basename. |
| 5 | Edits to `AppShell.stories.tsx` and `FullDashboard.stories.tsx` | Contract §3: "Every Storybook story file — **Task 12**." | **Dropped.** This task removes no prop, so neither story is a build break: `collapsed` is optional and `"include": ["src"]` still typechecks both clean. The two story changes are handed to Task 12 instead (hand-off #2). Task 9 was allowed into `FullDashboard.stories.tsx` only because a *removed* prop made it a compile error in the same commit; nothing here is. |
| 6 | `container.querySelector('[role="button"]')` as the only structural guard | Contract §9 and Task 4's hand-off #4 | Kept, and joined by a per-indicator `closest('button')` check. Testing Library models neither presentational children nor container-`aria-label` precedence, so `getByRole('img', …)` passes green against an accessibility tree that contains nothing; only the structural assertions catch a regression. |

### Findings dispositions (`findings/task-10.md`, 16 findings)

- **1 — [CRITICAL] `aria-label={project.name}` on the `role="button"` row silences
  every indicator.** **Adopted as contract §9 and discharged by Task 8** for the
  expanded row. This task inherits it for the rail: the wrapper has no `role`, no
  `tabIndex`, no `onKeyDown` and no `aria-label`; the monogram is a real
  `<button>` and the strip is its sibling. The `aria-label` that *does* appear is
  on that leaf button, where it replaces a two-letter abbreviation with the full
  name and overrides nothing else. Step 1's structural block is the guard.
- **2, 4, 5, 7, 9, 10, 11, 13 — [HIGH/MEDIUM] removing the wrapper mounts
  `beforeActions`, so the AI gateway renders twice and the queue, PanelPicker and
  Add-Project button land in a 64px rail.** One defect reported eight ways.
  **Adopted in full, in both places, deliberately.** Step 6 gates the two slot
  props at the call site — that is what stops the components *mounting* and stops
  the queue's 10s poller — and Step 3 suppresses them again inside `ProjectList`,
  which is what protects every other caller (the stories, these tests, Task 12's
  work) from laying out a rail it cannot fill. Neither `SidebarPipelineQueue` nor
  `SidebarAIGateway` is modified, so the plan's out-of-scope boundary holds; Step 8
  corrects the sentence that claimed the *seam* was untouched.
- **3 — [HIGH] at 64px the strip and the trigger are clipped off the row, so the
  panel cannot be opened at all.** **Adopted.** The rail row is a separate layout:
  `px-1 py-2` and `border-l-2` raise the content box from 28px to **54px**, the
  three parts stack vertically instead of competing on one line, and Task 4's
  `collapsed` makes the strip wrap rather than overflow. The finding's option (a)
  — make the whole row the trigger — is **declined**: it would put the panel's
  control back inside a click target that also selects, which is the nesting
  contract §9 exists to remove. Option (b) — expanded-only trigger — is
  **declined** too: contract §8 puts the trigger on every row precisely so locked
  projects keep lifecycle controls.
- **6, 12, 14 — [HIGH/MEDIUM] "Expected: no errors" for the dashboard typecheck is
  false.** **Adopted** as contract §1. Steps 5 and 7 cite the baseline both ways —
  filtered (nothing outside `useEnrichment.ts`) and counted (exactly `6`) — and
  neither uses a pipeline's exit status as the gate, because a pipeline reports
  grep's status, not tsc's.
- **8, 16 — [HIGH/MEDIUM] collapsed rows carry no identity, and no hover or focus
  affordance recovers it.** **Adopted**, in the shape contract §9 pins: a visible
  two-letter monogram, `title={project.name}` for the mouse, `aria-label` for
  assistive tech, and a two-project fixture whose first assertion is that the two
  rails are visibly *different*. The finding's `${name} — ${path}` tooltip is
  declined against the contract (row 4 above). Its `px-2`/`flex-col` suggestion is
  adopted as `px-1`/`flex-col`, which is what fits the measured 54px.
- **15 — [MEDIUM] the task's "verify it fails" step is wrong; two of its three
  tests already pass.** **Adopted.** Step 2 states the split exactly — **6 of 14
  red, 8 green** — names each red test with the line that makes it red, and labels
  the eight as regression guards on Tasks 4, 8 and 9's output, so a
  6-fail/8-pass run does not read as a broken environment. Its item 4 is adopted
  in Step 9: the `App.tsx` change has no automated coverage, and the hand-check
  list is the whole of it.
- **Global 1 (Active MCP), Global 2-4 (D-4's z-index table)** — not this task's
  files. Nothing here renders MCP state or sets a z-index above the `z-20` the row
  already used.
- **Declined: a browser geometry assertion** (`row.scrollWidth <= row.clientWidth`
  at 64px, findings 3 and 15). Neither workspace has a browser runner —
  `packages/ui` runs vitest on happy-dom, the dashboard runs no component tests —
  and standing one up for a single assertion is a larger change than this task.
  The measurement is answered *structurally* instead: the strip wraps, so overflow
  cannot be clipped however many indicators exist, and the worst case is named
  explicitly in Step 9's hand-check.

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectList.tsx` (238 → 361 lines)
- Create: `packages/ui/src/components/navigation/__tests__/ProjectList.collapsed.test.tsx`
- Modify: `src/prep/dashboard/src/App.tsx` (1429 → 1433 lines)
- Modify: `docs/Phase150_Dashboard-IA-Redesign/D1a_PLAN_project-row-and-operations-panel.md` (the "Out of scope, deliberately" first bullet — this task is its only editor)

**Not touched, on purpose:** `packages/ui/src/index.ts` and
`packages/ui/src/components/navigation/index.ts` (Task 4, contract §3 — this task
exports no new name); `ProjectRowIndicators.tsx` (Task 4 — its `collapsed` prop is
consumed, not changed); `ProjectOperationsPanel.tsx` and
`ProjectOperationsPanel.sections.tsx` (Tasks 6/7); `AppShell.tsx` (Task 5);
`Sidebar.tsx` (`w-16` is the constraint, not the subject);
`SidebarPipelineQueue.tsx` and `SidebarAIGateway.tsx` (out of scope by the plan —
only *when* they mount changes, and that change is at the call site);
`src/prep/dashboard/src/hooks/useProjectManager.ts` (Tasks 2 and 8); every
Storybook story file (Task 12, contract §3).

---

- [ ] **Step 0: Start clean, and record the three contract §1 baselines**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output.** Tasks 1-9 are committed; nothing is half-applied.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

**Write down the two numbers.** Every expectation below is a delta against them.
For orientation only: contract §1's merge-base reading is 23 files / 311 tests, and
Tasks 1, 3, 4, 5, 6, 7, 8 and 9 have added files since. The gate is **zero
failures**, never an absolute.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1: **`exit=0`, no output.** `packages/ui` is clean at the
merge-base and has stayed clean through nine tasks. Any error at the end of this
one is this task's.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected — contract §1: **`6`**, all `TS2322` in `src/hooks/useEnrichment.ts` at
110, 111, 285, 286, 657 and 658. **"No errors" is false for this workspace**, and
those six are not yours — do not fix them.

Then five one-line checks on what this task stands on. A failure means an earlier
task regressed and the repair belongs *there*:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
wc -l packages/ui/src/components/navigation/ProjectList.tsx
grep -c 'data-project-id={project.id}' packages/ui/src/components/navigation/ProjectList.tsx
grep -c "isLocked && 'bg-background hover:bg-background border-l-border'" packages/ui/src/components/navigation/ProjectList.tsx
grep -n 'collapsed?: boolean;' packages/ui/src/components/navigation/ProjectRowIndicators.tsx
grep -c 'aria-controls' packages/ui/src/components/navigation/ProjectList.tsx
```

Expected, in order: **`238`** (Task 9's post-edit size); **`1`** (Task 9's row
handle); **`1`** (Task 1's locked-row string, which the rail row reproduces
byte-for-byte); **one hit** (Task 4's `collapsed` prop, contract §2); **`0`**
(contract §8 — the trigger uses `aria-expanded` alone, and the rail trigger must
not reintroduce `aria-controls`).

---

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/ProjectList.collapsed.test.tsx`.
The `__tests__/` directory already exists (Task 1 created it; Tasks 4, 8 and 9
added to it). `packages/ui/vitest.config.ts:14` sets `globals: false`, so every
helper is imported and `afterEach(cleanup)` is explicit.

```tsx
/**
 * Task 10 — the 64px rail.
 *
 * `Sidebar` is `w-16` — 64px — when collapsed (Sidebar.tsx:86). Two projects,
 * because the point of the rail is that the user can still tell them apart; the
 * selected one carries the worst-case indicator load (exclusive priority,
 * auto-build configured, status known) so the strip is exercised at its widest,
 * and the other carries none of it.
 *
 * happy-dom performs no layout, so nothing here can prove the strip *fits*. Fit
 * is answered structurally rather than arithmetically: the collapsed strip wraps
 * (Task 4's `collapsed` → `flex-wrap`), so an over-wide strip takes a second line
 * instead of being clipped by the row's `overflow-hidden`. Step 9's hand-check is
 * what actually looks at it.
 *
 * `packages/ui/vitest.config.ts:14` sets `globals: false`, so describe/it/expect
 * are imported and cleanup is explicit.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { ProjectList } from '../ProjectList';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

const projects: ProjectSummary[] = [
  {
    id: 'p1',
    name: 'Alpha',
    path: '/a',
    mode: 'standalone',
    status: 'fresh',
    activity_status: 'active',
    priority_level: 'exclusive',
    auto_rebuild_enabled: true,
    status_known: true,
  },
  {
    id: 'p2',
    name: 'Beta',
    path: '/b',
    mode: 'standalone',
    status: 'pending',
    activity_status: 'inactive',
    priority_level: 'none',
    auto_rebuild_enabled: false,
    status_known: false,
  },
];

function renderList(collapsed: boolean) {
  return render(
    <ProjectList
      projects={projects}
      selectedProjectId="p1"
      collapsed={collapsed}
      onProjectSelect={vi.fn()}
      onAddProject={vi.fn()}
      onToggleOperations={vi.fn()}
      operationsProjectId={null}
      beforeActions={<div data-testid="before-actions" />}
      extraActions={<div data-testid="extra-actions" />}
    />,
  );
}

describe('ProjectList collapsed — the rail still says which project it is', () => {
  it('shows a monogram for every project, so two rails are not identical', () => {
    renderList(true);
    expect(screen.getByText('AL')).toBeTruthy();
    expect(screen.getByText('BE')).toBeTruthy();
  });

  it('carries the full name as hover text (contract §9)', () => {
    renderList(true);
    expect(screen.getByTitle('Alpha')).toBeTruthy();
    expect(screen.getByTitle('Beta')).toBeTruthy();
  });

  it('names the row control with the full project name, not the monogram', () => {
    renderList(true);
    expect(screen.getByRole('button', { name: 'Alpha' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Beta' })).toBeTruthy();
  });

  it('hides the path line, which is the one thing 64px cannot afford', () => {
    renderList(true);
    expect(screen.queryByText('/a')).toBeNull();
    expect(screen.queryByText('/b')).toBeNull();
  });

  it('keeps the per-row handle Task 9 added', () => {
    const { container } = renderList(true);
    expect(container.querySelector('[data-project-id="p1"]')).not.toBeNull();
    expect(container.querySelector('[data-project-id="p2"]')).not.toBeNull();
  });
});

describe('ProjectList collapsed — the report survives', () => {
  it('keeps the indicator strip, which is the whole point of collapsing', () => {
    renderList(true);
    expect(screen.getByRole('img', { name: 'Active' })).toBeTruthy();
    expect(screen.getByRole('img', { name: 'Inactive' })).toBeTruthy();
    expect(screen.getByRole('img', { name: 'Auto-build configured' })).toBeTruthy();
    expect(screen.getByRole('img', { name: 'Exclusive priority' })).toBeTruthy();
  });

  it('still gates build status on knowledge, not on width', () => {
    renderList(true);
    // p1 has status_known; p2 does not (contract §5).
    expect(screen.getByRole('img', { name: 'Fresh' })).toBeTruthy();
    expect(screen.queryByRole('img', { name: 'Pending' })).toBeNull();
  });

  it('keeps the operations trigger on every row, locked or not (contract §8)', () => {
    renderList(true);
    expect(
      screen.getAllByRole('button', { name: /project operations for/i }),
    ).toHaveLength(2);
  });
});

describe('ProjectList collapsed — the sidebar chrome does not', () => {
  it('does not render beforeActions', () => {
    renderList(true);
    expect(screen.queryByTestId('before-actions')).toBeNull();
  });

  it('does not render extraActions', () => {
    renderList(true);
    expect(screen.queryByTestId('extra-actions')).toBeNull();
  });

  it('renders the add control icon-only, named by aria-label', () => {
    renderList(true);
    expect(screen.queryByText('Add Project')).toBeNull();
    expect(screen.getByRole('button', { name: 'Add project' })).toBeTruthy();
  });
});

describe('ProjectList collapsed — structural accessibility', () => {
  it('puts no indicator inside a button and no aria-label on a container', () => {
    const { container } = renderList(true);
    // A container with role="button" drops its descendants' semantics, and an
    // aria-label on it replaces them outright — either one silences every
    // indicator this plan exists to add (contract §9). Testing Library models
    // neither rule, so the assertion has to be structural.
    expect(container.querySelector('[role="button"]')).toBeNull();
    expect(container.querySelector('[role="button"][aria-label]')).toBeNull();
    for (const name of ['Active', 'Auto-build configured', 'Exclusive priority', 'Fresh']) {
      expect(screen.getByRole('img', { name }).closest('button')).toBeNull();
    }
  });
});

describe('ProjectList expanded — unchanged by this task', () => {
  it('still shows the name, the path, both slots and the labelled add button', () => {
    renderList(false);
    expect(screen.getByText('Alpha')).toBeTruthy();
    expect(screen.getByText('/a')).toBeTruthy();
    expect(screen.getByTestId('before-actions')).toBeTruthy();
    expect(screen.getByTestId('extra-actions')).toBeTruthy();
    expect(screen.getByText('Add Project')).toBeTruthy();
  });

  it('renders no monogram when there is room for the real name', () => {
    renderList(false);
    expect(screen.queryByText('AL')).toBeNull();
    expect(screen.queryByText('BE')).toBeNull();
  });
});
```

Four notes on the fixtures and the queries, each load-bearing:

- **`{ name: 'Alpha' }` is an exact, case-sensitive match.** In the rail the
  monogram button's accessible name comes from its `aria-label`, so it is `Alpha`
  and not `AL`; the trigger beside it is `Project operations for Alpha` and does
  not collide. In the expanded row the same query resolves to Task 8's name
  button by text content — which is why the third test is green before this task
  and after it, in both modes.
- **`Add project` (lower-case p) is the `aria-label`; `Add Project` is the visible
  label.** The casing difference is deliberate: it lets one test assert the text
  is gone *and* the control is still named, with no chance of the accessible-name
  query accidentally matching the text node.
- **`status_known` differs across the two fixtures** so the collapsed rail proves
  contract §5 has not been quietly re-derived from width or selection: `p1` is
  selected *and* known, `p2` is neither.
- **The two `beforeActions`/`extraActions` sentinels are passed in both modes.**
  The plan's original three collapsed tests passed neither, which is exactly why
  nothing in it caught the duplicate-gateway defect.

---

- [ ] **Step 2: Run it and watch it fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.collapsed.test.tsx 2>&1 | tail -4
```

Expected — **6 of the 14 fail**:

```
 Test Files  1 failed (1)
      Tests  6 failed | 8 passed (14)
```

`collapsed` is not a prop yet. React drops an unknown prop silently — it never
reaches the DOM and never throws — so *both* renders produce the expanded row, and
only the six assertions that describe a rail are red:

| Failing test | Why it fails today |
|---|---|
| shows a monogram for every project | nothing renders `AL`/`BE` |
| carries the full name as hover text | the only `title` is `project.path` (`ProjectList.tsx:130` post-Task-9) |
| hides the path line | the path `<span>` (`:167-169`) renders unconditionally |
| does not render beforeActions | `:215-219` renders it unconditionally |
| does not render extraActions | `:230-234` renders it unconditionally |
| renders the add control icon-only | `:221-229` is the labelled "Add Project" button |

The other **eight are regression guards on frozen work and must already be
green**: the name button and the two-row trigger set are Task 8's, the indicator
strip and its `status_known` gate are Tasks 4 and 2's, `data-project-id` is
Task 9's, the structural block is contract §9 as Task 8 discharged it, and both
expanded-mode cases describe the file exactly as Task 9 left it. If any of those
eight is red, **do not "fix" it here** — an earlier task regressed and the repair
belongs there.

(vitest does not typecheck, which is why the test can pass `collapsed` before the
prop exists. `tsc` would flag it as `TS2322`; that gate runs in Step 5, after the
prop lands.)

---

- [ ] **Step 3: Give `ProjectList` a real rail layout**

Six anchored edits, all in
`packages/ui/src/components/navigation/ProjectList.tsx`. Line numbers are
**post-Task-9** — the state the file is in when this task starts. Apply
**bottom-up** (f → a) or re-grep each anchor after the edit above it.

**(a) The prop, on both interfaces.** In `ProjectListProps`, insert immediately
after `isPro?: boolean;` (`:26`):

```tsx
  /**
   * The sidebar is collapsed to its 64px rail (`Sidebar.tsx:86` — `w-16`). The
   * rows stay, because a collapsed sidebar must still be able to switch
   * projects; the sidebar chrome this component hosts does not fit at that width
   * and is suppressed. It is suppressed here as well as at the call site: the
   * call site stops the components mounting, this stops any other caller laying
   * out a rail it cannot fill.
   */
  collapsed?: boolean;
```

In `ProjectListItemProps`, insert immediately after
`operationsOpen?: boolean;` (`:55`):

```tsx
  /** Render the 64px rail row instead of the full row. */
  collapsed?: boolean;
```

**(b) Both destructures.** `ProjectListItem`'s parameter list (`:64`) — add
`collapsed = false` at the end, before the closing brace:

```tsx
function ProjectListItem({ project, selected, isPro, onClick, onUnarchive, deprioritized, onToggleOperations, operationsOpen, collapsed = false }: ProjectListItemProps) {
```

`ProjectList`'s destructure — add one line immediately after
`operationsProjectId = null,` (`:186`):

```tsx
  collapsed = false,
```

Both bindings are read below, so neither trips `TS6133`
(`packages/ui/tsconfig.json:20-21`).

**(c) The rail row.** Insert this block in `ProjectListItem` between the blank
line after the closing `};` of `handleClick` (`:82`, blank at `:83`) and the
component's `return (` (`:84`):

```tsx
  // ── The 64px rail ───────────────────────────────────────────────────────
  // A different layout, not a filter over the expanded row. At `w-16`
  // (Sidebar.tsx:86) the content box is 64 − 8 (`px-1`) − 2 (`border-l-2`) =
  // 54px, against 28px under the expanded row's `px-4` + `border-l-4`. The three
  // parts stack — identity, then the report, then the one control — and the
  // strip wraps at this width rather than overflowing into `overflow-hidden`.
  if (collapsed) {
    const monogram = project.name.trim().slice(0, 2).toUpperCase() || '?';
    return (
      <div
        data-project-id={project.id}
        className={cn(
          'w-full px-1 py-2 border-b border-border group relative overflow-hidden',
          'hover:bg-surface-raised transition-colors cursor-pointer',
          selected ? 'bg-surface-raised border-l-2 border-l-primary' : 'border-l-2 border-l-transparent',
          // Contract §4, carried forward from Task 1 verbatim: --background is
          // the one ground token that differs from the list's --surface in BOTH
          // themes, and the rail carries the cue where the fill delta is thin.
          // ProjectList.tokens.test.ts extracts the FIRST locked-row background
          // branch in this file and resolves it through the real token tables,
          // so this string and the expanded row's must stay byte-identical --
          // and no comment in this file may spell that branch out literally, or
          // the extractor matches the comment instead of the code.
          isLocked && 'bg-background hover:bg-background border-l-border',
          isInactive && 'opacity-90',
        )}
        // No role, no tabIndex, no onKeyDown, no aria-label on the wrapper
        // (contract §9). A container with role="button" drops its descendants'
        // semantics and a container aria-label replaces them outright — either
        // one silences the indicator strip, which is the whole reason the rail
        // is worth keeping. The click here is a mouse convenience for the row
        // background; the keyboard path is the monogram button.
        onClick={handleClick}
      >
        <div className="flex flex-col items-center gap-1 relative z-10">
          {/* Contract §9: the collapsed row keeps an abbreviated visible label
              plus title={project.name}, so identity is never hidden entirely.
              The aria-label here is on a leaf control and overrides only the
              monogram — the strip is its sibling, not its child. */}
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); handleClick(); }}
            aria-label={project.name}
            title={project.name}
            className={cn(
              'w-full text-center text-[11px] font-medium uppercase tracking-wide',
              'bg-transparent border-0 p-0 rounded-sm text-text-muted hover:text-text transition-colors',
              'focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary',
              isLocked && 'opacity-40',
            )}
          >
            {monogram}
          </button>

          <ProjectRowIndicators
            project={project}
            isPro={isPro}
            deprioritized={deprioritized}
            collapsed
          />

          {onToggleOperations && (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onToggleOperations(); }}
              aria-label={`Project operations for ${project.name}`}
              aria-expanded={!!operationsOpen}
              title="Project operations"
              className={cn(
                'p-0.5 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-all relative z-20 pointer-events-auto',
                // The same calm rule as the expanded row (contract §8): permanent
                // on the selected row, on the row whose panel is open, and on
                // locked rows, which cannot be selected and would otherwise have
                // no reachable controls at all.
                !(selected || operationsOpen || isLocked) && 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100',
              )}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    );
  }

```

Why it is shaped this way — each point verified, not assumed:

- **No lock scrim.** The expanded row keeps Task 1's fill-less `absolute inset-0
  z-0` host because contract §3/§4 freeze that string; after Task 9 emptied it of
  content it renders nothing at all. Repeating an empty positioning host in a
  second layout would be copying dead markup, not carrying a string forward. The
  locked rail still reads as locked: the row ground is `--background` with a grey
  left rail, the monogram is `opacity-40`, and the strip shows the single padlock
  contract §7 allows.
- **`isPro`, not a pre-resolved status.** Contract §2 — the strip applies the Pro
  `locked`→`inactive` normalisation from the same input the row uses, so the two
  cannot disagree. There is no `activityStatus` prop to pass.
- **`collapsed` on the strip** is Task 4's prop: `flex-wrap justify-center gap-1`
  instead of `gap-1.5`, and the hairline rule between the configuration glyphs and
  the status dot is dropped, because a horizontal rule in a wrapped stack points
  the wrong way. Wrapping — not arithmetic — is what makes the strip safe at any
  indicator count: the worst case here is five glyphs (activity dot, auto-build,
  exclusive priority, queued, status dot) and it takes a second line rather than
  being cut off.
- **`aria-expanded`, never `aria-controls`** (contract §8). The panel does
  `if (!open) return null`, so an IDREF would dangle for the whole closed state
  and fail axe's `aria-valid-attr-value`.
- **Every colour is in the set contract §10 permits**: `background`,
  `surface-raised`, `border`, `primary`, `text`, `text-muted`, plus core
  `transparent`. No `destructive`, no `surface-elevated` / `-muted` / `-base` /
  `-sunken` — Task 1's source guard greps this file for all of them, and Step 5
  re-runs it.

**(d) Pass it down.** In the `projects.map(...)` call, add one line immediately
after `operationsOpen={operationsProjectId === project.id}` (`:210`):

```tsx
              collapsed={collapsed}
```

**(e) The empty state.** `"No projects yet"` at `p-4 text-sm italic py-8` wraps to
four lines inside 64px. Replace exactly (`:195-199`):

```tsx
        {projects.length === 0 ? (
          <div className="p-4 text-center text-text-muted text-sm italic py-8">
            No projects yet
          </div>
        ) : (
```

with:

```tsx
        {projects.length === 0 ? (
          collapsed ? (
            <div className="px-1 py-4 text-center text-text-muted text-sm" title="No projects yet">
              <span aria-hidden="true">—</span>
              <span className="sr-only">No projects yet</span>
            </div>
          ) : (
            <div className="p-4 text-center text-text-muted text-sm italic py-8">
              No projects yet
            </div>
          )
        ) : (
```

`sr-only` is a Tailwind core utility (present in both configs) and is already in
use in this package at
`packages/ui/src/components/archeology/SubsystemBlueprintsPanel.tsx:404`.

**(f) The sidebar chrome.** Replace exactly (`:215-235`):

```tsx
      {beforeActions && (
        <div className="flex-shrink-0 border-t border-border">
          {beforeActions}
        </div>
      )}
      <div className="px-2 py-2 border-t border-border flex gap-1.5">
        <Button
          onClick={onAddProject}
          variant="outline"
          size="sm"
          className="flex-1 bg-surface hover:bg-surface-raised"
          icon={FolderPlus}
        >
          Add Project
        </Button>
        {extraActions && (
          <div className="flex-1 [&>div]:w-full [&_button:first-child]:w-full">
            {extraActions}
          </div>
        )}
      </div>
```

with:

```tsx
      {/* The rail has no room for the sidebar chrome this component hosts. The
          call site gates the same two props on the same flag, which is what
          stops the queue and the second gateway from mounting at all; this is
          the backstop for every other caller. */}
      {!collapsed && beforeActions && (
        <div className="flex-shrink-0 border-t border-border">
          {beforeActions}
        </div>
      )}
      <div className={cn('px-2 py-2 border-t border-border flex gap-1.5', collapsed && 'justify-center')}>
        {collapsed ? (
          <Button
            onClick={onAddProject}
            variant="outline"
            size="icon-sm"
            className="bg-surface hover:bg-surface-raised"
            icon={FolderPlus}
            aria-label="Add project"
            title="Add project"
          />
        ) : (
          <>
            <Button
              onClick={onAddProject}
              variant="outline"
              size="sm"
              className="flex-1 bg-surface hover:bg-surface-raised"
              icon={FolderPlus}
            >
              Add Project
            </Button>
            {extraActions && (
              <div className="flex-1 [&>div]:w-full [&_button:first-child]:w-full">
                {extraActions}
              </div>
            )}
          </>
        )}
      </div>
```

`size="icon-sm"` is `h-7 w-7 p-1` (`Button.tsx:27`) and `Button` renders a bare
`h-4 w-4` icon with no margin when it has no children (`:73`) — a 28px control
inside the footer's 48px content box, against 60px+ for the labelled button, whose
base class is `whitespace-nowrap` (`:8`) so it cannot shrink. `aria-label` and
`title` reach the element through `{...props}` (`:67`).

---

- [ ] **Step 4: Run it and watch it pass — with every earlier test in this folder**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation 2>&1 | tail -8
```

Expected — **+14 tests in `ProjectList.collapsed.test.tsx`**, and **zero
failures** across the folder. Six files run here, five of them frozen:

| File | Owner | Why it is at risk, and why it holds |
|---|---|---|
| `ProjectList.tokens.test.ts` (14) | Task 1 | reads this file off disk. The rail row adds a second `isLocked && '…bg-…'` branch *earlier* in the file than the expanded one, so its extractor now matches the rail's — which is byte-identical, resolves to the same `--background`, and still contains `border-l-border`. No new `surface-elevated` / `-muted` / `-base` / `-sunken`, no `-destructive` class, no `var(--color-*)`, and `bg-surface-raised` is still present |
| `ProjectRowIndicators.test.tsx` (25) | Task 4 | untouched component; its `collapsed` case is already covered there |
| `navigationExports.test.ts` (6) | Task 4 | neither barrel is edited — this task exports no new name |
| `ProjectList.trigger.test.tsx` (9) | Task 8 | renders expanded (no `collapsed` prop), so it sees the file exactly as Task 9 left it |
| `ProjectList.row.test.tsx` (20) | Task 9 | renders expanded, **and** reads the file off disk. Nothing added in Step 3 contains `onDeleteProject`, `onArchiveProject`, `onToggleActive`, `onToggleStar`, `onCyclePriority`, `onDelete`, `onArchive`, `isDeprioritized`, `useState`, `primitives/Toggle`, or `Star`; every KEPT name is still present |
| `ProjectList.collapsed.test.tsx` (14) | this task | new |

If `ProjectList.tokens.test.ts` goes red, the rail's locked branch was
paraphrased — compare it character for character against contract §4.

---

- [ ] **Step 5: The `packages/ui` gate — the whole suite, then `tsc`**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected: **zero failures**, and **+1 test file / +14 tests** over the Step 0
reading. Nothing outside `src/components/navigation/__tests__/` should move: no
other test in the package renders `ProjectList`.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected: **`exit=0`, no output** — contract §1's `packages/ui` baseline,
unchanged.

`tsconfig.json:25` is `"include": ["src"]` with no exclude, so this covers the new
test file *and* both story files that render `<ProjectList>`
(`src/stories/navigation/AppShell.stories.tsx:37,67`,
`src/stories/dashboard/FullDashboard.stories.tsx`). **Neither needs an edit**:
`collapsed` is optional and this task removes nothing, so no call site breaks.
Story *content* belongs to Task 12 (contract §3) and is handed over below.

Two failure modes this step exists for, neither of which vitest can see:

- `TS6133 … 'collapsed' is declared but its value is never read` — (b) applied
  without (c), (d) or (f).
- `TS2322 … 'collapsed' does not exist on type 'ProjectRowIndicatorsProps'` —
  Task 4 regressed; fix it there, not here.

---

- [ ] **Step 6: Keep the list mounted, gate what the wrapper was gating, persist the collapse**

Five anchored edits in `src/prep/dashboard/src/App.tsx` (**1429 lines**
post-Task-9). Apply **bottom-up** — (e), (d), (c), (b), (a).

**(a) `:129` — persist the collapse, as the sidebar width already is
(`Sidebar.tsx:39-43`, `prep_sidebar_width`).** Replace exactly:

```tsx
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
```

with:

```tsx
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try { return localStorage.getItem('prep_sidebar_collapsed') === '1' } catch { return false }
  })
  useEffect(() => {
    try { localStorage.setItem('prep_sidebar_collapsed', sidebarCollapsed ? '1' : '0') } catch { /* private mode */ }
  }, [sidebarCollapsed])
```

`useEffect` is already imported (`App.tsx:1`). The effect's dependency array names
only `sidebarCollapsed`, which is declared on the line above it, so contract §12
has nothing to catch: it forward-references no hook result and no `const`
destructured from `useProjectManager` at `:238-249`. It must stay here rather than
being folded into the existing theme effect (the one that writes `prep_ui_mode`,
`prep_ui_theme` and `prep_bg_image`, `// ── Theme effect ──`) — that effect reads
`bgImage`, and mixing an unrelated flag into its deps would rewrite
`prep_bg_image` on every collapse.

**(b) `:1242-1243` — drop the mount guard, add the prop.** Replace exactly:

```tsx
            {!sidebarCollapsed && (
              <ProjectList
```

with:

```tsx
              <ProjectList
                collapsed={sidebarCollapsed}
```

The element keeps its current indentation so the diff stays two lines. Nothing
lints JSX indentation here: `packages/ui/.eslintrc.json` is the only eslint config
in the tree and `src/prep/dashboard` has none.

**(c) `:1244-1255` — gate `beforeActions`.** Replace exactly:

```tsx
                beforeActions={
                  <>
                    <SidebarPipelineQueue
                      baseUrl={import.meta.env.DEV ? `http://${window.location.hostname}:8400` : api.baseUrl}
                      queueVersion={queueVersion}
                    />
                    <SidebarAIGateway
                      slotsStatus={llmSlotsStatus}
                      onOpenDetails={() => layoutApiRef.current?.openDetails('llm-status')}
                    />
                  </>
                }
```

with:

```tsx
                beforeActions={sidebarCollapsed ? undefined : (
                  <>
                    <SidebarPipelineQueue
                      baseUrl={import.meta.env.DEV ? `http://${window.location.hostname}:8400` : api.baseUrl}
                      queueVersion={queueVersion}
                    />
                    <SidebarAIGateway
                      slotsStatus={llmSlotsStatus}
                      onOpenDetails={() => layoutApiRef.current?.openDetails('llm-status')}
                    />
                  </>
                )}
```

This is the edit that preserves today's behaviour exactly. The collapsed
`SidebarAIGateway` in the `Sidebar`'s `footer` (`:1234-1240`) stays the **only**
gateway on screen — the `beforeActions` instance has no `collapsed` prop and would
render the full-width variant (`SidebarAIGateway.tsx:327`) beside it — and
`SidebarPipelineQueue` stays unmounted, and therefore not polling every 10s
(`SidebarPipelineQueue.tsx:187-193`), while the rail is up. Neither component file
is modified.

**(d) `:1267-1268` — gate `extraActions`.** Replace exactly:

```tsx
                extraActions={
                  dashboardLayout && layoutApiRef.current ? (
```

with:

```tsx
                extraActions={
                  !sidebarCollapsed && dashboardLayout && layoutApiRef.current ? (
```

**(e) `:1280-1282` — close it.** Replace exactly:

```tsx
              />
            )}
          </Sidebar>
```

with:

```tsx
              />
          </Sidebar>
```

Nothing else in `App.tsx` moves. No state is added beyond the initializer, no
handler gains a dependency, and `opsProjectId` and its reset effect (Task 8) are
untouched.

---

- [ ] **Step 7: The dashboard gates, against the recorded baseline**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -E 'error TS' | grep -v '^src/hooks/useEnrichment\.ts' || echo "OK: nothing outside the contract §1 baseline"
```

Expected: **`OK: nothing outside the contract §1 baseline`**. Any line printed is
this task's — most likely a `TS2322 … 'collapsed' does not exist on type
'ProjectListProps'` from Step 6 applied without Step 3, or a JSX parse error from
(e) applied without (b).

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected: **`6`** — contract §1's six `TS2322`s in `src/hooks/useEnrichment.ts` at
110, 111, 285, 286, 657 and 658. They predate this branch, no task in this plan
edits that file, and **they are not yours — do not fix them.** Both commands are
needed: the first proves nothing new appeared, the second proves nothing old was
"helpfully" cleaned up. Do not turn either into a pass/fail gate on its exit
status — a pipeline reports grep's status, not tsc's, which inverts the signal.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm test -w code-index-dashboard 2>&1 | tail -4
```

Expected: **zero failures**, **+0 tests** — this task adds no dashboard test.
Task 2's two files are untouched by anything here: neither `toProjectSummary` nor
`handleSaveConfig` reads the collapse flag.

Then three mechanical checks on the seam this task moves:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
grep -c '{!sidebarCollapsed && (' src/prep/dashboard/src/App.tsx
grep -c 'collapsed={sidebarCollapsed}' src/prep/dashboard/src/App.tsx
grep -c 'beforeActions={sidebarCollapsed ? undefined' src/prep/dashboard/src/App.tsx
```

Expected: **`0`**, then **`2`**, then **`1`**. The first proves the mount guard is
gone — note that `extraActions`' gate reads `!sidebarCollapsed && dashboardLayout`
and so does not match. The second is the `<Sidebar collapsed={sidebarCollapsed}>`
that was already there plus the new `<ProjectList collapsed={sidebarCollapsed}>`.

---

- [ ] **Step 8: Correct the plan's own claim about this seam**

This task is the only editor of the plan's "Out of scope, deliberately" section.
Its first bullet currently reads, in part:

> Nothing in this plan touches that seam.

That is false as of this commit. Replace that one sentence with:

> This plan does not change what `SidebarPipelineQueue` or `SidebarAIGateway`
> render — neither file is modified. Task 10 does change *when* they mount: the
> `{!sidebarCollapsed && …}` wrapper that unmounted the whole list is replaced by
> `beforeActions` / `extraActions` props gated on the same flag, so both stay
> unmounted while the sidebar is collapsed exactly as they are today, and the
> collapsed gateway in the `Sidebar` footer remains the only one on screen.

Keep the rest of the bullet unchanged, including the tracker correction that
`ProjectList.beforeActions` is load-bearing and must not be removed — this task is
the proof of it.

---

- [ ] **Step 9: Walk it in the running app**

Everything in Step 6 is covered by this list and nothing else. The dashboard has
no React component-test harness for `App.tsx`: its only tests are
`src/components/settings/v2/__tests__/{routeParser,devGate}.test.ts` plus Task 2's
two hook tests, and nothing renders `App`. Mounting a 1433-line root component to
assert a slot is gated is a larger fixture than the change; the suppression is
tested where it is testable, inside `ProjectList` (Step 1), and the call-site half
is checked here.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm run dev
```

- Collapse the sidebar. The rows are still there, each with a two-letter
  monogram; clicking one switches project, and the selected one keeps its left
  rail.
- With two projects and no active work, the rail still tells them apart, and
  hovering either shows its full name.
- Count the AI gateways while collapsed: **exactly one**, in the sidebar footer.
  The pipeline queue, the PanelPicker and the labelled "Add Project" button are
  all absent; the add control is a single 28px icon, and hovering it says
  "Add project".
- **The worst case, at 64px:** the selected project with `priority_level:
  'exclusive'`, auto-build configured and a known build status — five glyphs. The
  strip must wrap onto a second line rather than being cut off, and the operations
  trigger below it must be clickable and open the panel.
- Archive a project on the Free tier and collapse. Its rail row is recessed to
  `--background` with a grey left rail, shows exactly one padlock, and its trigger
  is permanently visible — a locked project is never selectable, so that trigger
  is its only way back.
- Expand again: the queue and the gateway come back exactly once each, and the
  labelled add button and the PanelPicker return.
- Collapse, reload the page: still collapsed. Expand, reload: still expanded.
- Tab through a collapsed row: the monogram is a focus stop that selects, the
  trigger is the next stop, and neither fires the other. No indicator is a focus
  stop.

---

- [ ] **Step 10: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/components/navigation/ProjectList.tsx \
        packages/ui/src/components/navigation/__tests__/ProjectList.collapsed.test.tsx \
        src/prep/dashboard/src/App.tsx \
        docs/Phase150_Dashboard-IA-Redesign/D1a_PLAN_project-row-and-operations-panel.md
git commit -m "fix(dashboard): the collapsed sidebar keeps the project list

App.tsx unmounted ProjectList whenever the sidebar collapsed, so a 64px rail
could not switch projects -- and the indicators the row now carries were
invisible in the one state where they are the only thing left to read.

ProjectList renders a rail row rather than a filtered one. The expanded row's
px-4 and border-l-4 leave a 28px content box at w-16, against a 58px indicator
strip, so hiding the name and the path would not have been enough: the rail row
drops to px-1 and border-l-2 for a 54px box and stacks its three parts instead of
competing for one line. A two-letter monogram button carries the full project
name as its accessible name and its hover text, because a column of anonymous
dots is a different way of losing the user, not a fix. The strip wraps at this
width, so an over-wide strip takes a second line instead of being clipped.

The same wrapper was the only gate on beforeActions and extraActions. Removing it
alone would have mounted SidebarPipelineQueue -- with its 10s poll -- and a
second, full-width SidebarAIGateway inside the rail, while the collapsed gateway
already renders in the sidebar footer. Both slots are now gated on the collapse
flag at the call site, which is what stops them mounting, and suppressed again
inside ProjectList for every other caller. Neither component is modified.

The collapse state persists, as the sidebar width already did."
```

---

### Line-number ledger for Tasks 11 and 12

`ProjectList.tsx` grows from **238 to 361 lines** (+9 and +2 on the two
interfaces, +85 for the rail block and its trailing blank line, +1 destructure,
+1 map, +7 empty state, +18 chrome); `App.tsx` from **1429 to 1433** (+5 for the
persisted initializer and its effect, −1 for the `)}` that closed the mount
guard). Post-Task-10 numbers:

| Thing | Post-Task-9 | Post-Task-10 |
|---|---|---|
| `ProjectListProps` | `:8-42` | `:8-51` (`collapsed?: boolean;` at `:35`) |
| `ProjectListItemProps` | `:44-56` | `:53-67` (`collapsed?: boolean;` at `:66`) |
| `ProjectListItem` destructure | `:64` | `:75` |
| `handleClick` | `:72-82` | `:83-93` |
| **rail-row block** (`if (collapsed) {` … `}`) | — | `:95-178`, blank at `:179` |
| expanded `return (` | `:84` | `:180` |
| expanded row wrapper `<div>` | `:85-111` | `:181-207` |
| expanded `isLocked &&` ground branch | `:97` | `:193` |
| scrim host | `:112-119` | `:208-215` |
| name `<button>` | `:127-134` | `:223-230` |
| `<ProjectRowIndicators>` (expanded) | `:138-142` | `:234-238` |
| operations trigger (expanded) | `:143-164` | `:239-260` |
| path `<span>` | `:167-169` | `:263-265` |
| `ProjectList` destructure | `:177-190` | `:273-287` (`collapsed = false,` at `:283`) |
| list container `<div>` | `:192` | `:289` |
| empty state | `:195-199` | `:292-303` |
| `projects.map` call | `:200-212` | `:304-317` |
| `beforeActions` block | `:215-219` | `:320-328` (comment `:320-323`) |
| footer action row | `:220-235` | `:329-358` |
| `App.tsx` — `sidebarCollapsed` state + persist effect | `:129` | `:129-134` |
| `App.tsx` — `opsProjectId` const | `:133` | `:138` |
| `App.tsx` — `<ProjectList` | `:1243` | `:1247` |
| `App.tsx` — `collapsed={sidebarCollapsed}` | — | `:1248` |
| `App.tsx` — `<ProjectList>`'s `/>` | `:1280` | `:1285` |
| `App.tsx` — `</Sidebar>` | `:1282` | `:1286` |
| `App.tsx` — `overlay={…}` | `:1284-1323` | `:1288-1327` |

### Hand-offs this task creates

1. **Task 11 — the rail is a layout, not a filter.** If the archeology affordance
   adds anything to the row, it has 54px and a wrapping stack to live in, and
   `ProjectListItem` returns early on `collapsed` — an edit to the expanded row's
   JSX does **not** reach the rail. Contract §8 also binds the archeology
   affordance to `opsProjectId`, which the collapse flag does not touch.
2. **Task 12 — two story surfaces are now out of date, and both are yours**
   (contract §3). Neither is a build break, which is why this task left them
   alone:
   - `packages/ui/src/stories/navigation/AppShell.stories.tsx`, story
     `CollapsedSidebar` (`:87`): the `<Sidebar collapsed …>` body (`:91-92`) is
     still the placeholder
     `<div className="p-2 text-center text-gray-400">...</div>`. It
     should render the real thing —
     `<ProjectList projects={mockProjects} selectedProjectId="1" collapsed onProjectSelect={() => {}} onAddProject={() => {}} onToggleOperations={() => {}} />`.
     `ProjectList` is already imported (`:4`) and `mockProjects` already declared
     (`:21-25`), so nothing new is introduced and nothing is orphaned; it also
     drops a raw-palette `text-gray-400` on the way past.
   - `packages/ui/src/stories/dashboard/FullDashboard.stories.tsx` still carries
     the identical `footer={sidebarCollapsed ? …}` / `{!sidebarCollapsed && (<ProjectList beforeActions={…}>)}`
     pairing that Step 6 replaced in the app (post-Task-9, the wrapper is around
     `:1411` and the `beforeActions` prop around `:1419-1424`). Mirror Step 6:
     drop the wrapper, add `collapsed={sidebarCollapsed}`, and make
     `beforeActions` conditional. Left as-is the documented reference diverges from
     the product in exactly the way this task exists to fix.
   - The rail itself deserves a story of its own, with a locked row under both the
     light and `.dark` decorators, so the treatment Task 1 repaired and this task
     reuses is reviewable at 64px rather than only asserted.
3. **The `collapsed` prop is suppression in two places, on purpose.** The call
   site controls *mounting*; `ProjectList` controls *layout*. Anyone adding a
   third sidebar slot must gate it in both, or it renders for whichever caller
   forgets.

### Recorded, not fixed — do not let this commit close them

1. **The rail's hover text is the name only, not the name and path.** Contract §9
   pins `title={project.name}`, and it is obeyed exactly. I believe it is wrong:
   two projects whose basenames collide (`~/work/api` and `~/oss/api`) produce
   identical monograms *and* identical tooltips, and the path is the only thing
   that separates them — the expanded row's tooltip is the path for precisely
   that reason. A template-literal `title` of name-then-path would cost nothing
   and lose nothing. *(Obeyed as written; recorded as a disagreement.)*
2. **The expanded row's lock scrim is dead markup.** Task 9 emptied it of content
   and contract §3/§4 freeze Task 1's string for the host, so what survives is an
   `absolute inset-0 z-0` div with no fill and no children. The rail row omits it;
   the expanded row cannot, because that string is frozen. Task 9 recorded the
   same row — it is one deletion, owned by whoever next holds the locked-row
   treatment.
3. **`Button`'s `variant="outline"` is unstyled in the product.** Its base classes
   are `border-input bg-background hover:bg-accent hover:text-accent-foreground`
   (`Button.tsx:14`), and `src/prep/dashboard/tailwind.config.js` maps no `input`
   and no `accent` (its colour block is `:79-119`), so the outline border and the
   hover are dead in the app. Pre-existing on both add-project buttons and
   untouched here; same root cause as contract §10's `ConfirmDialog` row.
4. **The collapsed rail has no automated proof that it fits.** happy-dom performs
   no layout, so Step 1's assertions prove presence, never geometry. The durable
   fix is a browser runner for `packages/ui` — Storybook interaction tests or
   Playwright — measuring `row.scrollWidth <= row.clientWidth` at 64px on the
   five-glyph worst case. That is infrastructure, not a task in this plan; until
   it exists, Step 9's hand-check is the gate.
5. **The collapse flag is a third UI preference that does not reach the backend.**
   `prep_ui_mode`, `prep_ui_theme` and `prep_bg_image` are mirrored to
   `api.updateGlobalConfig({ ui_preferences: … })` by the debounced effect under
   `// ── Persist UI preferences to backend ──`;
   `prep_sidebar_collapsed` — like `prep_sidebar_width` (`Sidebar.tsx:39`) before
   it — is local-only, so the sidebar's shape does not follow the user to another
   machine. Deliberate here (it matches the width's existing behaviour); worth one
   decision rather than two accidents.

---

## Task 11: The archeology launch affordance — the one path that can start a first run

`ArcheologyPreflightModal` is finished, tested and exported (`packages/ui/src/index.ts:313`),
and **imported nowhere**. `App.tsx:1327` (merge-base) still reads
`onRerun={undefined /* T4.1 pre-flight modal opens this — not yet built */}`. Nothing in the
running app can start a reverse-engineering run. This task closes that, and only that.

> **Anchors win over line numbers.** Every edit below is anchored on **quoted source text**. Line
> numbers are a parenthetical navigation hint only. Ten tasks land before this one and every number
> in `App.tsx` and `packages/ui/src/index.ts` drifts as they do. If a quoted anchor and a line
> number disagree, **the anchor is right** — re-grep for the anchor and apply there. Numbers marked
> *(merge-base)* were read off the tree on 2026-09-11 with tasks 1–10 unapplied; numbers marked
> *(≈, post-Task-10)* are projections and must never be applied by number.

**Scope correction, which supersedes the plan's two earlier statements about this task.** The
"Out of scope, deliberately" bullet *"Backend archeology wiring. Not fully wired; Task 11 stops
at the UI affordance"* and D-6's *"Task 11 adds only that"* were written against a stale read of
the tree. Re-verified on 2026-09-11 against the worktree:

| Claimed missing | Actually |
|---|---|
| `getArcheologyPreflight` on the API client | **Exists** — `packages/ui/src/api/client.ts:518` |
| `runArcheology` | **Exists** — `packages/ui/src/api/client.ts:535` |
| `GET /projects/{id}/archeology/preflight` | **Exists** — `src/prep/api/routers/archeology.py:187` |
| `POST /projects/{id}/archeology/run` | **Exists** — `src/prep/api/routers/archeology.py:340` |

So the pass-1 escape hatch ("if the API client has no `getArcheologyPreflight`, stop here") can
never fire. **Delete it from the plan.** Three things *are* genuinely missing, and this task
supplies all three:

1. **No caller.** Nothing in `src/prep/dashboard/src` imports the modal or calls either endpoint.
2. **The two methods are not on the `ApiClient` *interface*.** `export interface ApiClient` opens at
   `client.ts:69` and closes at `:417`; it declares no archeology member. Only the concrete
   `PrepApiClient` (`:425`) has them. `App.tsx` does `const api = useApiClient()`, and
   `useApiClient(): ApiClient` (`packages/ui/src/api/react.tsx:15`) — so `api.getArcheologyPreflight(...)`
   is a **type error today**. `MockApiClient implements ApiClient` (`mock.ts:43`) carries neither,
   so adding them to the interface breaks the mock until it is stubbed. That break is the gate.
3. **`ArcheologyPreflight` and `ArcheologyAuthorizeArgs` are not exported from `@prep/ui`.** They are
   declared at `packages/ui/src/types.ts:1189` and `:1206`; the barrel's type block lists only
   `ArcheologyStatus` (`index.ts:77`) and `ArcheologyClusterStatus` (`:78`), and
   `export * from './api'` (`:364`) re-exports neither.

`onAuthorize` is a **required** prop (`ArcheologyPreflightModal.tsx:15`), so "render the modal with
authorize unwired" was never an available option — the modal cannot be mounted without a handler.
This task therefore wires the pair end to end: pre-flight GET on open, `runArcheology` POST on
authorize. A button that opens a consent screen whose Authorize does nothing is worse than today,
where nothing claims to be able to start a run.

**What stays out** (ADDENDUM §4(2)–(4)): archeology's live-progress waves, its resting state, and
the Subsystem Blueprints panel. Only §4(1) — the launch affordance and its pre-flight fetch — is in
scope. Replace the plan's out-of-scope bullet with exactly that sentence.

### The project this task acts on is `opsProjectId`, and nothing else

Contract §8 is categorical: *"Archeology in Task 11 binds to `opsProjectId` too — never
`selectedProjectId`."* This is not a preference. A **locked project can never be selected**
(`ProjectList.tsx:60-67`), and contract §8 puts the panel's trigger on every row precisely so a
locked row still reaches its lifecycle controls. A selection-bound launcher would therefore either
be unreachable from exactly those rows, or — worse — measure and launch a run against whatever
happens to be selected while the panel is showing a different project. Consent obtained for one
project must never spend another project's tokens.

Three places enforce it, and each is checked mechanically in Step 14:

1. `useArcheologyPreflight(opsProjectId, …)` — Step 13(c). The identifier `selectedProjectId`
   must not appear in that call.
2. `src/prep/dashboard/src/hooks/useArcheologyPreflight.ts` — the string `selectedProjectId` must
   not appear in the file **at all**. Its parameter is named `projectId`.
3. `ArcheologyFreezeBadge.onRerun` stays `undefined`. It reports `archeologyStatus`, which is
   **selected-project** state (`App.tsx:420`, merge-base), so this task's `opsProjectId`-bound
   opener is the wrong opener for it in the opposite direction. Filed as T11-TODO-2.

And inside the hook, `authorizePreflight` posts against `measuredRef.current` — the project the
estimate on screen was measured for — not against the live `projectId`, because the panel's `×` can
null `opsProjectId` while the modal is still up. Step 9 pins that with its own test.

### What this task consumes from the ten frozen tasks before it

- **Task 2** created `src/prep/dashboard/vitest.config.ts` (`environment: 'happy-dom'`,
  `globals: false`, `include: ['src/**/*.test.{ts,tsx}']`, the two `@prep/ui` aliases,
  `@vitejs/plugin-react`) and the `test` script. Contract §3: **Task 11 must not create it.** This
  task's dashboard test just lands under that include glob. There is no
  `// @vitest-environment` docblock anywhere below — the workspace default is already `happy-dom`.
- **Task 4** declared `onLaunchArcheologyPreflight?(): void;` on `ProjectOperationsSectionsProps`
  (contract §2) and performed the single replacement of `packages/ui/src/index.ts:131-132`
  (verified at the merge-base: `:131` is `export { Sidebar, ProjectList, … }` and `:132` is
  `export type { SidebarProps, … }`, both `from './components/navigation';`).
  **This task does not touch those two lines** — its barrel edit is in the
  `export type { … } from './types'` block, ~fifty lines higher, which contract §3 assigns to
  nobody and Task 4's `navigationExports.test.ts` does not read.
- **Task 6** shipped the panel's Escape effect in contract §8's final form, whose guard is
  `document.querySelector('[role="dialog"],[role="alertdialog"]')`. `ArcheologyPreflightModal`
  renders `role="dialog"` (`ArcheologyPreflightModal.tsx:121`), so the collision the review named
  (`docs/Phase150_Dashboard-IA-Redesign/D1a_REVIEW_two-left-panels.md:237-238` — the "**Escape.**
  Closes the panel *and* dismisses the preflight modal launched from it. No stack is specified."
  bullet) is **already closed**. Contract §3: "Tasks 7 and 11 must not rewrite it." This task adds
  no Escape code and no `escapeSuppressed` prop (Task 6 hand-off #4).
- **Task 7** implemented the sections and deliberately left `onLaunchArcheologyPreflight` out of the
  destructuring list, because an unused binding is a `noUnusedLocals` build failure. Its hand-off #3
  is a standing instruction to this task: **add it to the destructure in the same edit that consumes
  it.** Hand-off #4: the new section goes *beside* the three, not inside one.
  Task 7 also supplies two things this task reuses rather than reinventing:
  - `const uid = useId();` in the component body, and the `${uid}-…-desc` id convention its
    scheduler-priority radios already use for `aria-describedby`.
  - `const describedText = (el: Element) => document.getElementById(el.getAttribute('aria-describedby') ?? '')?.textContent ?? '';`
    in the test file — it resolves what a control actually *describes*, and returns `''` when the
    attribute is missing or its IDREF dangles.
- **Task 8** added `opsProjectId` to `App.tsx` and the overlay block that renders
  `<ProjectOperationsPanel>` around `<ProjectOperationsSections>`; it deliberately passed no
  `onLaunchArcheologyPreflight` ("that one is optional on the interface and Task 11 owns the section
  that needs it").
- **Tasks 9 and 10** renumber `App.tsx` upward from its merge-base **1376** lines. Every `App.tsx`
  citation below therefore carries both its verified merge-base number and an approximate
  post-Task-10 one, and every edit is anchored on exact text.

### Where this departs from the pass-3a draft of this task, and why

| # | The draft had | The authority | Resolution |
|---|---|---|---|
| 1 | Steps 5–8 rewrote the panel's Escape effect to add the dialog guard and `stopImmediatePropagation` | Contract §3: "The panel's Escape keydown effect — **sole owner Task 6**. Tasks 7 and 11 must not rewrite it." | **Deleted, all four steps.** Task 6 shipped exactly that code and 7 tests for it, including *yields Escape to an open dialog above it*. Re-landing it here would be a second author on one effect and would duplicate frozen tests. |
| 2 | Step 13 created `src/prep/dashboard/vitest.config.ts` ("Task 2 creates the same file; write it if absent"), with `environment: 'node'` | Contract §3: that file is **Task 2's**, `environment: 'happy-dom'`; Task 11 "must not create it" | **Deleted.** Tasks run in sequence and Task 2 is frozen ahead of this one. The draft's `node` environment also contradicted Task 2's `happy-dom`, and the `// @vitest-environment happy-dom` docblock it needed is therefore gone too. |
| 3 | The hook bound to `selectedProjectId`; Step 18(e) wired `ArcheologyFreezeBadge.onRerun` to the same opener | Contract §8: "Archeology in Task 11 binds to `opsProjectId` too — **never `selectedProjectId`**." | The hook takes `opsProjectId`, and three mechanical checks in Step 14 keep it that way (see "The project this task acts on", above). `onRerun` stays `undefined`; only its stale comment is corrected, and the wiring is filed as T11-TODO-2. |
| 4 | The section's `<Button>` carried `className="border-border text-text hover:bg-surface-raised hover:text-text active:bg-surface-raised"` to work around `variant="outline"` | Frozen Task 7 renders Archive, Unarchive and Delete in the same panel as `variant="outline" size="sm" className="justify-start"` | Matched to its siblings: `className="justify-start"`. The draft's override would have made this one button look unlike the three directly beneath it. The unstyled-`outline` defect is already filed once, as T6-TODO-1 / T7-TODO-1 (contract §10); a fourth bespoke workaround is not a fix. |
| 5 | Step 1's third test anchored on `getByRole('heading', …)`, with the other two on `getByRole('button', …)` | Findings 1, 5 and 9 | **Kept the heading anchor**, and verified it: `Section` renders a real `<section>` wrapping an `<h3>`, so both `getByRole('heading')` and `.closest('section')` resolve; and the four `Section` titles this panel renders are "Background tasks", "Scheduler priority", "Reverse-engineering" and "Lifecycle", so `{ name: /^reverse-engineering$/i }` matches exactly one. |
| 6 | The section's explanatory `<p>` was merely **adjacent** to the launch button | Contract §9: "Every control description in the panel is associated programmatically (`aria-describedby`), not merely adjacent text." | **Fixed.** The `<p>` takes an `id` of ``  `${uid}-archeology-desc` `` and the `<Button>` takes `aria-describedby` pointing at it, following the ``  `${uid}-priority-${level}-desc` `` pattern Task 7 already established in this exact file. A fourth test asserts the button's **accessible description**, resolved through Task 7's `describedText` helper, and Step 14 adds a mechanical two-line grep so a half-applied association cannot ship. |

### Findings dispositions (`findings/task-11.md`, 12 findings)

| # | Finding | Disposition |
|---|---|---|
| 1, 5, 9 | `getByText(/reverse-engineering/i)` matches both the `<h3>` and the `<Button>`, so the third test throws | **Adopted.** Step 1 anchors on `getByRole('heading', { name: /^reverse-engineering$/i })`, which also proves the title is exposed as a heading. |
| 2, 8, 10, 12 | The escape hatch is premised on a client method that already exists; the button can ship dead, or bound to a no-op `onAuthorize` | **Adopted.** The hatch is deleted and replaced by the scope-correction table above. Steps 5–13 wire the GET and the POST end to end. Finding 10's correction that Step 5 *did* contain a code block is noted; it does not change the remedy. |
| 3 | `ArcheologyPreflight` / `ArcheologyAuthorizeArgs` are not exported from `@prep/ui` | **Adopted**, via the barrel rather than the `@prep/ui/types` deep import. Both branches compile (the deep path is aliased at `src/prep/dashboard/tsconfig.json:21`, precedent `useLLMConfig.ts:12`), and the barrel wins because these two types are the props of a **public** exported modal. Step 5 guards it; Step 14's dashboard `tsc` proves it. |
| 4, 6 | The panel's Escape listener has no stack discipline | **Already discharged by frozen Task 6**, in contract §8's form — the panel-side DOM guard, which both findings' own ordering notes concede is the only thing that can work. Finding 6's `escapeSuppressed` prop is **declined**: contract §2 fixes the prop list, and a threaded flag is wrong-by-default for the two overlays the panel did not launch. Finding 4's item 2 (Escape over a half-typed delete confirmation) is structurally moot — contract §8 requires `ConfirmDialog`, which renders `role="alertdialog"`. This task adds **no** Escape code; the by-hand check survives as Step 15 item 2. |
| 7 | Three other archeology launch sites exist and none is wired | **Declined on evidence, and filed.** `ArcheologyWaves` renders only under `{archeology?.enabled && …}` in `GraphEnrichmentPipeline`, and `grep -n archeology src/prep/dashboard/src/hooks/useDashboardPanels.tsx` returns **nothing** — the dashboard never passes the prop, so the wave grid and its `onRerunArcheology` never mount. `grep -rn 'onRerunArcheology\|onRunArcheology' src/prep/dashboard/src` returns **nothing at all**. `subsystem-blueprints` appears only inside the `allPanelDefs.some((p) => p.id === 'subsystem-blueprints')` guard (`App.tsx:1313-1314`, merge-base), which nothing satisfies. Wiring a callback into a component that never renders is ceremony. `ArcheologyFreezeBadge.onRerun` is the one reachable site, and contract §8 forbids binding it here (departure #3). Both are T11-TODO-1 and T11-TODO-2. |
| 11 | The auto-build checkbox is unconditionally enabled but the backend refuses it in `reverse_engineer` mode | **Moot, and half the premise disproved.** Contract §6 removed the checkbox entirely — frozen Task 7 ships a read-only report and there is no `onSetAutoBuild` anywhere. The finding's claim that *this* section "puts the project into the state where it is refused" is false: `grep -c 'pipeline_mode\|reverse_engineer' src/prep/api/routers/archeology.py` returns **0**, so launching archeology does not arm `crud.py:376-383`. The write-side constraint is already recorded once, as Task 7's T7-TODO-2 and Task 8's recorded-not-fixed item 3. Not re-filed. |

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx` (destructure + one new `<Section>`)
- Modify: `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx` (one describe appended)
- Modify: `packages/ui/src/api/client.ts` (the `ApiClient` **interface** only — `PrepApiClient` already has both methods)
- Modify: `packages/ui/src/api/mock.ts` (two stubs, so `implements ApiClient` still holds)
- Modify: `packages/ui/src/index.ts` (**two names in the `export type { … } from './types'` block only** — *not* the two navigation lines, which are Task 4's)
- Create: `packages/ui/src/api/__tests__/archeologyClientSurface.test.ts` (the `__tests__/` dir does not exist under `src/api/` — one `mkdir -p`)
- Create: `src/prep/dashboard/src/hooks/useArcheologyPreflight.ts`
- Create: `src/prep/dashboard/src/hooks/__tests__/useArcheologyPreflight.test.tsx`
- Modify: `src/prep/dashboard/src/App.tsx` — six text-anchored edits (a)–(f)

**Not touched, on purpose:** `packages/ui/src/index.ts`'s two navigation export lines and
`packages/ui/src/components/navigation/index.ts` (Task 4, contract §3);
`ProjectOperationsPanel.tsx` and its Escape effect (Task 6, contract §3);
`src/prep/dashboard/vitest.config.ts` (Task 2, contract §3); every `*.stories.tsx`
(Task 12, contract §3); `ArcheologyPreflightModal.tsx` — its `stopPropagation()` at `:74` is
correct as it stands and defends against `window`-level listeners.

**Nothing is orphaned by this task.** It removes no prop, no parameter and no import from any file;
every change is additive. The two ways it can trip `noUnusedLocals` / `noUnusedParameters`
(`packages/ui/tsconfig.json:15-16` and `src/prep/dashboard/tsconfig.json:15-16` — both re-read at
those exact lines on 2026-09-11) are both real and both caught by Step 14:
`onLaunchArcheologyPreflight` destructured in the sections file without the `<Section>` that reads
it, and an `App.tsx` import added without its JSX.

**Colour and contrast.** This task ships **no new tone**. The one new class pair is
`text-xs text-text-muted` on the panel's `bg-surface` ground, already used four times in this same
file by frozen Task 7 (the auto-build hint and the three priority hints). Computed anyway, because
contract §5a says a tone shipped without a computed ratio has not been verified — this is body text,
so the bar is WCAG 1.4.3 AA, **4.5:1**:

| Ground | Foreground | Ratio |
|---|---|---|
| light `--surface: 0 0% 100%` (`#ffffff`) | `--text-muted: 215 16% 47%` (`#64748b`) | **4.76:1** ✅ |
| dark `--surface: 217 33% 17%` (`#1e293b`) | `--text-muted: 215 20% 65%` (`#94a3b8`) | **5.71:1** ✅ |

Token values read from `packages/ui/src/tokens/index.css:174, 183, 235, 244`. No `opacity-*`
modifier is applied to either, so nothing composites toward the ground. Light is the app's default
theme (contract §5a), and it is the tighter of the two.

---

- [ ] **Step 0: Record the contract §1 baselines, and confirm the frozen facts this task stands on**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output.** Tasks 1–10 are committed; nothing is half-applied.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

**Write down the two numbers this prints.** Every expectation below is a delta against your
recording, never an absolute. For orientation only: contract §1's merge-base reading is
**23 files / 311 tests / 0 failures**, and the frozen tasks ahead of you add `+1 file / +14 tests`
(Task 1), `+1 file / +17 tests` (Task 3), `+2 files / +31 tests` (Task 4), `+1 file / +5 tests`
(Task 5), `+1 file / +20 tests` (Task 6), `+0 files / +18 tests` (Task 7), `+1 file / +9 tests`
(Task 8), `+1 file / +20 tests` (Task 9) and `+1 file / +14 tests` (Task 10). Task 2's tests live in
the dashboard workspace and move nothing here.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "ui tsc exit=$?"
```

Expected — contract §1: **`ui tsc exit=0`, no output.** Re-confirmed on the merge-base 2026-09-11.
This workspace is genuinely clean and has stayed clean through every task; any error here at the end
is yours.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected — contract §1: **`6`**, all `TS2322: Type 'string | null | undefined' is not assignable to
type 'string | undefined'` in `src/hooks/useEnrichment.ts` at 110, 111, 285, 286, 657 and 658 — the
full six re-read on the merge-base 2026-09-11. **"No errors" is false for this workspace.** The gate
is "exactly those six".

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm test -w code-index-dashboard 2>&1 | tail -4
```

Expected: **0 failures.** Write down the file and test counts — Task 2 added the runner plus two
test files to this workspace, so the number is not zero and is not the merge-base's.
(`code-index-dashboard` is the workspace name, `src/prep/dashboard/package.json:2`.)

Now the frozen facts. Each is one line; a failure means an earlier task regressed and the
repair belongs *there*.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
grep -c 'onLaunchArcheologyPreflight' packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx
grep -n 'role="dialog"' packages/ui/src/components/navigation/ProjectOperationsPanel.tsx
ls src/prep/dashboard/vitest.config.ts
grep -c 'getArcheologyPreflight' packages/ui/src/api/client.ts
grep -c 'opsProjectId' src/prep/dashboard/src/App.tsx
grep -n 'const uid = useId' packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx
grep -n 'const describedText' packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
(cd src/prep/dashboard && node -e "require.resolve('@testing-library/react'); require.resolve('happy-dom/package.json'); console.log('RTL+happy-dom resolve')")
```

Expected, in order:

1. **`1`** — Task 4's optional member on `ProjectOperationsSectionsProps`, still undestructured by
   Task 7. If it prints `2`, someone already consumed it; if `0`, Task 4 regressed.
2. **one line** — Task 6's Escape guard,
   `if (document.querySelector('[role="dialog"],[role="alertdialog"]')) return;`.
   `ArcheologyPreflightModal.tsx:121` is `role="dialog"`, so the modal this task mounts is already
   covered. **Do not edit that effect** (contract §3).
3. the path, no error — Task 2's runner config. **Do not create or overwrite it** (contract §3).
4. **`2`** — the declaration on `PrepApiClient` (`:518`) and its one internal use (`:522`). It is
   **not** on the `ApiClient` interface; Step 7 is what puts it there.
5. **at least `6`** — Task 8's state, its reset effect and the overlay block. The hook added in
   Step 11 binds to this, never to `selectedProjectId` (contract §8).
6. **one line** — Task 7's `const uid = useId();`. Step 3(b) derives the description id from it
   rather than adding a second `useId()` call or a static string. If this is missing, Task 7
   regressed; do **not** work around it with a literal id — two panel instances in one document
   would then point their `aria-describedby` at each other's prose.
7. **one line** — Task 7's `describedText` helper in the panel test file. Step 1's fourth test uses
   it. If it is missing, inline those same two lines inside this task's describe block rather than
   editing Task 7's header — and in particular do **not** add
   `import '@testing-library/jest-dom/vitest'` to reach `toHaveAccessibleDescription`; that import
   may or may not already be present, and a duplicate is a needless conflict in a frozen file.
8. **`RTL+happy-dom resolve`** — both hoist to the checkout-root `node_modules` (verified
   2026-09-11), so the dashboard hook test in Step 9 can import them even though
   `src/prep/dashboard/package.json` lists neither in its own `devDependencies`.

---

- [ ] **Step 1: Write the failing tests for the panel section**

Append one describe block to the end of
`packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`. **No new imports
are needed:** `describe`, `it`, `expect`, `vi`, `afterEach`, `render`, `screen`, `fireEvent`,
`cleanup` and `ProjectSummary` come from Task 6's header, `ProjectOperationsSections` and
`ProjectOperationsSectionsProps` from Task 7's, and `renderSections` and `describedText` are Task 7's
helpers. `packages/ui/vitest.config.ts:14` sets `globals: false`, which is why none of them is
ambient.

```tsx
describe('ProjectOperationsSections — archeology launch affordance', () => {
  it('is absent when no handler is supplied', () => {
    renderSections();
    expect(screen.queryByRole('button', { name: /reverse-engineering/i })).toBeNull();
  });

  it('opens the pre-flight when invoked', () => {
    const onLaunchArcheologyPreflight = vi.fn();
    renderSections({ onLaunchArcheologyPreflight });
    fireEvent.click(screen.getByRole('button', { name: /reverse-engineering/i }));
    expect(onLaunchArcheologyPreflight).toHaveBeenCalledTimes(1);
  });

  it('says consent is required and names no model', () => {
    renderSections({ onLaunchArcheologyPreflight: vi.fn() });
    // Anchored on the heading's ROLE, not on its text. A bare
    // getByText(/reverse-engineering/i) matches BOTH the Section's <h3> and the
    // Button's own text node — Button renders `children` as a direct text node
    // (primitives/Button.tsx:69-76) — and getBy* throws on two matches. The four
    // Section titles this panel renders are "Background tasks", "Scheduler
    // priority", "Reverse-engineering" and "Lifecycle", so the anchored regex
    // resolves to exactly one heading.
    const section = screen
      .getByRole('heading', { name: /^reverse-engineering$/i })
      .closest('section')!;
    // A1: the panel says a run needs consent and never names a model or a tier.
    // The estimate itself belongs to the modal, which can refuse three separate
    // ways (`fits`, `locality.satisfied`, `gate.allowed`); a copy of it here
    // would go stale and misreport all three.
    expect(section.textContent).toMatch(/consent/i);
    expect(section.textContent).not.toMatch(/claude|gpt|gemini|opus|sonnet|llama/i);
  });

  it('exposes the explanation as the button’s description, not as text that merely sits nearby', () => {
    renderSections({ onLaunchArcheologyPreflight: vi.fn() });
    const launch = screen.getByRole('button', { name: /reverse-engineering/i });
    // Contract §9: "Every control description in the panel is associated
    // programmatically (aria-describedby), not merely adjacent text." What this
    // button consents to — the WHOLE SOURCE TREE leaving the machine — is
    // exactly the sentence a reader must not have to go hunting for. Reached by
    // Tab, or from a screen reader's element list, an unassociated paragraph is
    // simply not there.
    //
    // describedText (Task 7's helper) resolves aria-describedby -> the
    // referenced element's text, and returns '' when the attribute is absent or
    // its IDREF dangles. Both failure modes therefore fail these assertions —
    // which is why the description is COMPUTED here rather than asserted as a
    // bare attribute, and why this needs no jest-dom matcher import.
    expect(launch.getAttribute('aria-describedby')).toBeTruthy();
    expect(describedText(launch)).toMatch(/consent/i);
    expect(describedText(launch)).toMatch(/whole source tree/i);
  });
});
```

**The launch button is the only control this task adds, and it is the only one that needed this.**
The other controls in this panel (the Active checkbox, the priority radios, the lifecycle buttons)
are frozen Task 7's and already carry `aria-describedby` wherever they have prose of their own. The
only other thing this task mounts is `ArcheologyPreflightModal`, which is pre-existing, is not "in
the panel", and associates its own inputs by wrapping them in `<label>`
(`ArcheologyPreflightModal.tsx:237, 297, 323`) with an explicit `aria-label` on the acknowledgement
checkbox (`:340`) — so contract §9 has nothing outstanding there either. Confirm the count before
and after Step 3:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
grep -c '<Button\|<input' packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx
```

This task adds exactly **one** to that count, and Step 14's `archeology-desc` grep proves that one
is described.

---

- [ ] **Step 2: Run them and watch them fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx 2>&1 | tail -4
```

Expected — the file collects (both modules exist), so these are assertion failures. **+4 tests in
this file, 3 of them red:**

```
 Test Files  1 failed (1)
      Tests  3 failed | 39 passed (42)
```

`opens the pre-flight when invoked` and `exposes the explanation…` report
`Unable to find an accessible element with the role "button"`; `says consent is required…` reports
the same for `"heading"`. The 39 green are Task 6's 20, Task 7's 18, and this block's first test
passing **vacuously** against a section that does not exist yet — it becomes real in Step 4.

---

- [ ] **Step 3: Add the section**

Two edits to `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx`. The
`ProjectOperationsSectionsProps` block is **not** touched — `onLaunchArcheologyPreflight?(): void;`
is already the last member (Task 4, contract §2). No import changes either: `Button`, `Section` and
`useId` are all already in the file (Task 7), so nothing here can orphan an import.

**(a) Destructure it.** Replace

```tsx
export function ProjectOperationsSections({
  project,
  isPro,
  onSetActive,
  onSetPriority,
  onArchive,
  onUnarchive,
  onDelete,
}: ProjectOperationsSectionsProps) {
```

with

```tsx
export function ProjectOperationsSections({
  project,
  isPro,
  onSetActive,
  onSetPriority,
  onArchive,
  onUnarchive,
  onDelete,
  onLaunchArcheologyPreflight,
}: ProjectOperationsSectionsProps) {
```

Task 7 left this name out on purpose: a destructured binding with no reader is a `noUnusedLocals`
build failure, not a warning. It is added here, in the same edit that consumes it.

**(b) Render the section, beside the other three and inside none of them** (Task 7 hand-off #4).
Replace the two lines that close the Scheduler-priority section and open Lifecycle — this exact
three-line sequence occurs once in the file:

```tsx
      </Section>

      <Section title="Lifecycle">
```

with

```tsx
      </Section>

      {/*
        Rendered only when a launcher is supplied, so `packages/ui` consumers
        that have no API client — Storybook, the docs site — get no dead button.
        The copy names no model, no tier and no estimate (A1): the endpoint's
        display name, its context window and the computed cost all come from
        ArcheologyPreflight and belong to the modal, which already renders them
        and can refuse three separate ways. A second copy in a side panel would
        go stale and misreport all three.

        The <p> is the button's DESCRIPTION, not decoration placed next to it.
        Its id is derived from `uid` — the same useId() scoping the priority
        radios use for `${uid}-priority-${level}-desc` — so two panels in one
        document (a Storybook docs page, a future split view) cannot point their
        aria-describedby at each other's prose.
      */}
      {onLaunchArcheologyPreflight && (
        <Section title="Reverse-engineering">
          <p id={`${uid}-archeology-desc`} className="text-xs text-text-muted mb-3">
            Decomposes the codebase into architectural clusters and synthesises state
            machines and protocol boundaries. The whole source tree is sent to the
            assigned endpoint, so the run needs your consent first — the pre-flight
            shows what will be sent, where it goes, and what it is estimated to cost.
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={onLaunchArcheologyPreflight}
            aria-describedby={`${uid}-archeology-desc`}
            className="justify-start"
          >
            Reverse-engineering pre-flight…
          </Button>
        </Section>
      )}

      <Section title="Lifecycle">
```

Four details that are not style:

- **`aria-describedby` is the requirement, not a nicety** (contract §9). `Button` spreads
  `{...props}` onto the underlying element (`primitives/Button.tsx:67`), so the attribute lands on
  the real `<button>` and is not swallowed. A description does not participate in the accessible
  **name**, so `getByRole('button', { name: /reverse-engineering/i })` still resolves to this button
  and never to the `<h3>`, and the `<p>` — which contains no occurrence of "reverse-engineering" —
  adds no second match.
- **`variant="outline" size="sm" className="justify-start"` matches Task 7's Archive, Unarchive and
  Delete buttons exactly.** `outline` compiles to
  `border border-input bg-background hover:bg-accent hover:text-accent-foreground active:bg-accent/80`
  (`primitives/Button.tsx:14`), and `src/prep/dashboard/tailwind.config.js` maps no `input` and no
  `accent` (its semantic colour block runs `:79-119` and ends at `info`), so three of those five
  classes compile to nothing in the shipped app. That is a real defect — and it is already filed
  once, as T6-TODO-1 / T7-TODO-1, because it is a shared primitive (contract §10). Making *this*
  button the one styled exception would leave four buttons in one panel with two treatments.
- **`Button`, `Section` and `useId` are already in the file** (Task 7's
  `import { useEffect, useId, useRef, useState, type ReactNode } from 'react';` and
  `import { Button } from '../primitives/Button';`, plus its module-private `Section` helper). No
  import changes, so nothing can be orphaned. `uid` is read, never reassigned.
- **`text-text-muted` is in contract §10's safe set** and is mapped in both Tailwind configs
  (`src/prep/dashboard/tailwind.config.js:95-99`). Its ratios are computed in the Colour and
  contrast table above: 4.76:1 light, 5.71:1 dark.

---

- [ ] **Step 4: Run them and watch them pass**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx 2>&1 | tail -3
```

Expected — **+4 tests in this file**, all green, on top of Task 6's 20 and Task 7's 18:

```
 Test Files  1 passed (1)
      Tests  42 passed (42)
```

Task 7's *scopes its control ids so two instances cannot cross-wire* and its two `ConfirmDialog`
tests must still be green: this task adds a sibling `<Section>`, reads `uid` without changing it,
and touches neither the confirmation state nor any other control's `aria-describedby`.

---

- [ ] **Step 5: Write the failing test for the client surface**

```bash
mkdir -p /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui/src/api/__tests__
```

Create `packages/ui/src/api/__tests__/archeologyClientSurface.test.ts`:

```ts
/**
 * Task 11 guard — the two seams between a finished API client and a dashboard
 * that cannot reach it.
 *
 * 1. The dashboard reaches the API through `useApiClient(): ApiClient`
 *    (api/react.tsx:15), not through the concrete PrepApiClient, so a method
 *    that exists only on the class is unreachable from App.tsx. MockApiClient
 *    `implements ApiClient` (mock.ts:43), so it has to carry them too or the
 *    package stops typechecking — which is why the runtime assertions below are
 *    on the mock rather than on the interface (an interface has no runtime).
 *
 * 2. `ArcheologyPreflight` and `ArcheologyAuthorizeArgs` are erased at runtime,
 *    so their export is checked by reading the barrel's source — the same
 *    technique Task 4 uses in navigationExports.test.ts, and for the same
 *    reason: importing src/index.ts pulls the whole package (@xyflow, @tremor,
 *    react-grid-layout) into a test asking a question about two lines of text.
 *    Step 14's dashboard `tsc` is the real proof that they resolve; this is the
 *    guard that says *why* when it breaks.
 *
 * vitest.config.ts:14 sets `globals: false`, so describe/it/expect are imported.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { MockApiClient } from '../mock';

/** `__dirname` here is …/packages/ui/src/api/__tests__. */
const BARREL_LINES = readFileSync(resolve(__dirname, '..', '..', 'index.ts'), 'utf-8')
  .split('\n')
  .map((line) => line.trim());

/** The mock is typed by `implements ApiClient`; this reads it as plain data. */
const mockMembers = () => new MockApiClient() as unknown as Record<string, unknown>;

describe('archeology client surface', () => {
  it('MockApiClient answers getArcheologyPreflight', () => {
    expect(typeof mockMembers().getArcheologyPreflight).toBe('function');
  });

  it('MockApiClient answers runArcheology', () => {
    expect(typeof mockMembers().runArcheology).toBe('function');
  });

  it('the barrel exports ArcheologyPreflight', () => {
    // An exact trimmed-line match, not a substring: `ArcheologyPreflightCluster,`
    // would satisfy a `toContain('ArcheologyPreflight')` and mean nothing. That
    // type really does exist (types.ts:1179), so this is not hypothetical.
    expect(BARREL_LINES).toContain('ArcheologyPreflight,');
  });

  it('the barrel exports ArcheologyAuthorizeArgs', () => {
    expect(BARREL_LINES).toContain('ArcheologyAuthorizeArgs,');
  });
});
```

---

- [ ] **Step 6: Run it and watch it fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/api/__tests__/archeologyClientSurface.test.ts 2>&1 | tail -4
```

Expected — the file collects, and **all 4 fail**:

```
 Test Files  1 failed (1)
      Tests  4 failed (4)
```

The two mock assertions report `expected "undefined" to be "function"`; the two barrel assertions
report the array does not contain the string.

---

- [ ] **Step 7: Declare the two methods, stub the mock, export the two types**

Three edits, one commit's worth.

**(a) `packages/ui/src/api/client.ts` — the `ApiClient` *interface*.** Insert after the Team Sync
block's `syncNow(projectId: string): Promise<SyncStatus>;` (`:91`) and before the
`// Search & context` comment (`:93`):

```ts

  // Archeology (Plan 2026-09-08)
  /** Pre-flight estimate for an archeology run. Never cached — the estimate is
   *  the consent surface's evidence, and a stale one misstates the cost. */
  getArcheologyPreflight(
    projectId: string,
    opts?: { resolution?: number; windowTokens?: number },
  ): Promise<ArcheologyPreflight>;
  /** Authorize and launch. The server refuses without the consent block. */
  runArcheology(
    projectId: string,
    args: ArcheologyAuthorizeArgs,
  ): Promise<{ started: boolean; clusters: number; token_ceiling: number; estimated_input_tokens: number }>;
```

Both type names are already imported at `client.ts:22`, so **no import changes** — adding one would
be a duplicate identifier. The signatures match `PrepApiClient`'s existing implementations
(`:518-521` and `:535-538`) so the class satisfies them unchanged; the concrete method writes
`opts: { … } = {}` where the interface writes `opts?: { … }`, which is exactly the assignable
direction. `getArcheologySnapshot` (`:551`) and `discardArcheology` (`:563`) stay **off** the
interface deliberately: nothing in this task calls them, and each one added is another stub the mock
has to carry. Filed as T11-TODO-3.

**(b) `packages/ui/src/api/mock.ts` — two stubs.** Insert after the `buildProject` method
(`:102-104`) and before `async search(): Promise<any> {` (`:106`), matching the file's
`Promise<any>` house style (`getProjectStatus` `:85`, `syncNow` `:500`-equivalent and `buildProject`
all use it):

```ts

  // ── Archeology (Plan 2026-09-08) ───────────────────────────

  async getArcheologyPreflight(): Promise<any> {
    return {
      clusters: [],
      largest_prompt_tokens: 0,
      total_input_tokens: 0,
      total_output_tokens: 0,
      window_tokens: null,
      fits: false,
      reason: 'Mock client: no tree measured.',
      resolution: 1,
      locality: { required: false, satisfied: true, detail: '', tasks: [] },
      endpoint: null,
      gate: { allowed: false, tier: 'pro', current_tier: 'free' },
    };
  }

  async runArcheology(): Promise<any> {
    return { started: false, clusters: 0, token_ceiling: 0, estimated_input_tokens: 0 };
  }
```

Every key above is a real member of `ArcheologyPreflight` (`types.ts:1189-1202`), so this is a valid
refusal rather than an invented shape. The mock **refuses** rather than pretends: `fits: false` and
`gate.allowed: false` mean a Storybook or docs-site consumer sees the modal's refusal paths, not a
fake green light on a consent surface for an expensive irreversible run.

**(c) `packages/ui/src/index.ts` — two names in the types block.** Insert immediately after the line
`  ArcheologyClusterStatus,` (`:78`), inside the single `export type { … } from './types'` block
that opens at `:10`:

```ts
  ArcheologyPreflight,
  ArcheologyAuthorizeArgs,
```

> **This is not the barrel's navigation pair.** Contract §3 gives
> `packages/ui/src/index.ts:131-132` — `export { Sidebar, ProjectList, … } from './components/navigation';`
> and `export type { SidebarProps, … } from './components/navigation';` — to Task 4 and forbids
> every other task from re-editing them. This edit is in the types block ~fifty lines above, which
> Task 4 does not claim and whose content Task 4's `navigationExports.test.ts` does not read (its
> two regexes both end `from './components/navigation';`). The insertion shifts the navigation lines
> down by two; their **content** is untouched, which is what both the contract and that test are
> about. Do not "helpfully" also touch them.

---

- [ ] **Step 8: Run the test and the package typecheck, and watch both pass**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run src/api/__tests__/archeologyClientSurface.test.ts 2>&1 | tail -3
```

Expected — **+4 tests in this file**, all green:

```
 Test Files  1 passed (1)
      Tests  4 passed (4)
```

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "ui tsc exit=$?"
```

Expected — contract §1, unchanged: **`ui tsc exit=0`, no output.** This is the gate vitest cannot
be. If (a) landed without (b) it reports
`TS2420: Class 'MockApiClient' incorrectly implements interface 'ApiClient'. Property 'getArcheologyPreflight' is missing`
— `MockApiClient implements ApiClient` (`mock.ts:43`) and
`createMockApiClient = (): ApiClient => new MockApiClient()` (`mock.ts:1317`) are the only two other
bindings of that interface in the tree, and `PrepApiClient` (`:425`) already satisfies both new
members.

---

- [ ] **Step 9: Write the failing test for the dashboard's pre-flight state**

The state belongs in a hook, not inline in a ~1400-line `App.tsx`, so it can be tested at all.
Task 2 gave this workspace a runner whose `environment` is already `happy-dom` and whose include
glob is `src/**/*.test.{ts,tsx}`, so this file needs no config change and **no
`// @vitest-environment` docblock**.

```bash
mkdir -p /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard/src/hooks/__tests__
```

(Task 2 already created that directory for `toProjectSummary.test.ts`; `mkdir -p` is a no-op if so.)

Create `src/prep/dashboard/src/hooks/__tests__/useArcheologyPreflight.test.tsx`:

```tsx
/**
 * Task 11 guard — the archeology consent surface's state.
 *
 * Four rules are pinned here, each of which the modal depends on:
 *
 *   - The estimate is never cached. Every open clears the previous one and
 *     refetches. A stale estimate on a consent surface misstates what the run
 *     will cost, and it can be refused three separate ways (`fits`,
 *     `locality.satisfied`, `gate.allowed`) that all move.
 *   - A failed estimate closes the modal. There is nothing to consent to
 *     without one, and a modal left spinning forever is worse than an error the
 *     user can read.
 *   - A refused launch leaves it open. The user typed an origin and ticked an
 *     acknowledgement; throwing that away on a server-side refusal makes them
 *     do it all again.
 *   - Authorize posts against the project the estimate was MEASURED for, not
 *     against whatever the panel is pointing at by then.
 *
 * vitest.config.ts (Task 2) sets `globals: false` and `environment: 'happy-dom'`,
 * so every helper is imported and no docblock is needed. `cleanup` is called by
 * hand: @testing-library/react only auto-registers an afterEach when a global
 * one exists. Both @testing-library/react and happy-dom resolve from the
 * checkout-root node_modules, so neither needs a dashboard-local dependency.
 */
import type { ReactNode } from 'react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { renderHook, act, waitFor, cleanup } from '@testing-library/react'
import { ApiClientProvider, type ApiClient, type ArcheologyPreflight } from '@prep/ui'
import { useArcheologyPreflight } from '../useArcheologyPreflight'

afterEach(cleanup)

const PREFLIGHT: ArcheologyPreflight = {
  clusters: [],
  largest_prompt_tokens: 1_000,
  total_input_tokens: 5_000,
  total_output_tokens: 500,
  window_tokens: 200_000,
  fits: true,
  reason: '',
  resolution: 1,
  locality: { required: false, satisfied: true, detail: '', tasks: [] },
  endpoint: { id: 'e1', display_name: 'Local endpoint', context_window: 200_000 },
  gate: { allowed: true, tier: 'pro', current_tier: 'pro' },
}

/**
 * `Record<string, unknown>` plus one cast, matching Task 2's
 * saveConfigRefresh.test.tsx. A `Partial<ApiClient>` parameter would demand that
 * each vi.fn() satisfy its real signature, which buys nothing here and makes the
 * stubs unreadable.
 */
function wrapperFor(client: Record<string, unknown>) {
  return ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={client as unknown as ApiClient}>{children}</ApiClientProvider>
  )
}

describe('useArcheologyPreflight', () => {
  it('starts closed and fetches nothing', () => {
    const getArcheologyPreflight = vi.fn()
    const { result } = renderHook(() => useArcheologyPreflight('p1'), {
      wrapper: wrapperFor({ getArcheologyPreflight }),
    })
    expect(result.current.preflightOpen).toBe(false)
    expect(result.current.preflight).toBeNull()
    expect(result.current.preflightLoading).toBe(false)
    expect(getArcheologyPreflight).not.toHaveBeenCalled()
  })

  it('opens in the loading state and resolves to the estimate', async () => {
    let settle: (v: ArcheologyPreflight) => void = () => {}
    const getArcheologyPreflight = vi.fn(
      () => new Promise<ArcheologyPreflight>((res) => { settle = res }),
    )
    const { result } = renderHook(() => useArcheologyPreflight('p1'), {
      wrapper: wrapperFor({ getArcheologyPreflight }),
    })

    // The modal must be on screen, showing data-testid="archeology-preflight-loading"
    // (ArcheologyPreflightModal.tsx:84-87), before the fetch settles — otherwise
    // the button appears to do nothing for the length of a whole-tree measure.
    act(() => { void result.current.openPreflight() })
    expect(result.current.preflightOpen).toBe(true)
    expect(result.current.preflightLoading).toBe(true)
    expect(result.current.preflight).toBeNull()

    await act(async () => { settle(PREFLIGHT) })
    await waitFor(() => expect(result.current.preflightLoading).toBe(false))
    expect(result.current.preflight).toEqual(PREFLIGHT)
    expect(getArcheologyPreflight).toHaveBeenCalledWith('p1')
  })

  it('refetches on every open — a consent surface never shows a cached estimate', async () => {
    const getArcheologyPreflight = vi.fn().mockResolvedValue(PREFLIGHT)
    const { result } = renderHook(() => useArcheologyPreflight('p1'), {
      wrapper: wrapperFor({ getArcheologyPreflight }),
    })
    await act(async () => { await result.current.openPreflight() })
    expect(result.current.preflight).toEqual(PREFLIGHT)
    act(() => { result.current.closePreflight() })
    expect(result.current.preflight).toBeNull()
    expect(result.current.preflightOpen).toBe(false)
    await act(async () => { await result.current.openPreflight() })
    expect(getArcheologyPreflight).toHaveBeenCalledTimes(2)
  })

  it('surfaces a failed estimate and closes, rather than spinning forever', async () => {
    const onError = vi.fn()
    const getArcheologyPreflight = vi.fn().mockRejectedValue(new Error('preflight exploded'))
    const { result } = renderHook(() => useArcheologyPreflight('p1', { onError }), {
      wrapper: wrapperFor({ getArcheologyPreflight }),
    })
    await act(async () => { await result.current.openPreflight() })
    expect(onError).toHaveBeenCalledWith('preflight exploded', 'warning')
    expect(result.current.preflightOpen).toBe(false)
    expect(result.current.preflightLoading).toBe(false)
  })

  it('authorize posts the consent args and closes on success', async () => {
    const getArcheologyPreflight = vi.fn().mockResolvedValue(PREFLIGHT)
    const runArcheology = vi.fn().mockResolvedValue({ started: true })
    const { result } = renderHook(() => useArcheologyPreflight('p1'), {
      wrapper: wrapperFor({ getArcheologyPreflight, runArcheology }),
    })
    await act(async () => { await result.current.openPreflight() })
    await act(async () => {
      await result.current.authorizePreflight({
        origin: 'public GitHub repo', token_ceiling: 7_500, resolution: 1,
      })
    })
    expect(runArcheology).toHaveBeenCalledWith('p1', {
      origin: 'public GitHub repo', token_ceiling: 7_500, resolution: 1,
    })
    expect(result.current.preflightOpen).toBe(false)
  })

  it('a refused launch keeps the modal open so the consent is not lost', async () => {
    const onError = vi.fn()
    const getArcheologyPreflight = vi.fn().mockResolvedValue(PREFLIGHT)
    const runArcheology = vi.fn().mockRejectedValue(new Error('gate refused'))
    const { result } = renderHook(() => useArcheologyPreflight('p1', { onError }), {
      wrapper: wrapperFor({ getArcheologyPreflight, runArcheology }),
    })
    await act(async () => { await result.current.openPreflight() })
    await act(async () => {
      await result.current.authorizePreflight({ origin: 'here', token_ceiling: 1, resolution: 1 })
    })
    expect(onError).toHaveBeenCalledWith('gate refused', 'error')
    expect(result.current.preflightOpen).toBe(true)
  })

  it('posts against the project the estimate was measured for, not a later one', async () => {
    // Contract §8: the panel — and therefore this hook — follows opsProjectId,
    // and opsProjectId can change or go null (the panel's ×) while the modal is
    // still up. Consent was given for the tree that was MEASURED; re-targeting
    // it would spend a different project's tokens on an acknowledgement that
    // never covered them.
    const getArcheologyPreflight = vi.fn().mockResolvedValue(PREFLIGHT)
    const runArcheology = vi.fn().mockResolvedValue({ started: true })
    const { result, rerender } = renderHook(
      ({ pid }: { pid: string | null }) => useArcheologyPreflight(pid),
      {
        wrapper: wrapperFor({ getArcheologyPreflight, runArcheology }),
        initialProps: { pid: 'p1' as string | null },
      },
    )
    await act(async () => { await result.current.openPreflight() })
    rerender({ pid: 'p2' })
    await act(async () => {
      await result.current.authorizePreflight({ origin: 'x', token_ceiling: 1, resolution: 1 })
    })
    expect(runArcheology).toHaveBeenCalledWith('p1', expect.anything())
  })

  it('does nothing without a project to measure', async () => {
    const getArcheologyPreflight = vi.fn()
    const runArcheology = vi.fn()
    const { result } = renderHook(() => useArcheologyPreflight(null), {
      wrapper: wrapperFor({ getArcheologyPreflight, runArcheology }),
    })
    await act(async () => { await result.current.openPreflight() })
    expect(getArcheologyPreflight).not.toHaveBeenCalled()
    expect(result.current.preflightOpen).toBe(false)
    // Authorize without a measured project must not POST either.
    await act(async () => {
      await result.current.authorizePreflight({ origin: 'x', token_ceiling: 1, resolution: 1 })
    })
    expect(runArcheology).not.toHaveBeenCalled()
  })
})
```

Three things in that file are load-bearing and easy to "tidy" into a failure:

- **`act(() => { void result.current.openPreflight() })` is the *sync* `act`.** The callback returns
  `void`, so `act` flushes the synchronous prefix of `openPreflight` — the three state setters
  before its first `await` — and the loading assertions that follow are what prove the modal opens
  *before* the fetch resolves. Wrapping it in `await act(async () => { await … })` instead would
  settle the promise first and make those three assertions vacuous.
- **`.tsx`, not `.ts`.** The wrapper is JSX. Task 2's config carries `@vitejs/plugin-react` and the
  workspace tsconfig sets `"jsx": "react-jsx"` (`src/prep/dashboard/tsconfig.json:13`), so no
  `React` import is needed and none is added — `noUnusedLocals` would reject one.
- **`import type { ReactNode }`, not a value import.** `src/prep/dashboard/tsconfig.json:15-16` has
  `noUnusedLocals`/`noUnusedParameters` on, and this file is inside `"include": ["src"]` (`:24`), so
  it is typechecked by the Step 14 gate exactly like production code.

---

- [ ] **Step 10: Run it and watch it fail**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx vitest run src/hooks/__tests__/useArcheologyPreflight.test.tsx 2>&1 | tail -6
```

Expected — a **collection** failure, not assertion failures; the module under test does not exist:

```
 FAIL  src/hooks/__tests__/useArcheologyPreflight.test.tsx [ src/hooks/__tests__/useArcheologyPreflight.test.tsx ]
Error: Failed to resolve import "../useArcheologyPreflight" from "src/hooks/__tests__/useArcheologyPreflight.test.tsx". Does the file exist?

 Test Files  1 failed (1)
      Tests  no tests
```

A `Browserslist: browsers data (caniuse-lite) is 8 months old` notice prints alongside it. That is
pre-existing repo noise, not a failure — Task 2 records the same thing.

---

- [ ] **Step 11: Implement the hook**

Create `src/prep/dashboard/src/hooks/useArcheologyPreflight.ts`. The shape is copied from
`useWatchSystem.ts:1-12` — the same `UseXOptions { onError }` interface, `useApiClient()` called
inside, and an `onErrorRef` so the caller's callback identity never re-creates the handlers:

```ts
import { useCallback, useRef, useState } from 'react'
import { useApiClient, type ArcheologyAuthorizeArgs, type ArcheologyPreflight } from '@prep/ui'

interface UseArcheologyPreflightOptions {
  onError?: (msg: string, variant?: 'error' | 'warning' | 'info' | 'success') => void
}

/**
 * State for the archeology consent surface: the pre-flight estimate, and the
 * authorization that spends it.
 *
 * `projectId` is the OPERATIONS panel's project, never the selected one. The
 * launcher lives in that panel, and the panel deliberately follows its own
 * project so a locked or unselected row can still reach its controls. The
 * identifier `selectedProjectId` must not appear anywhere in this file.
 */
export function useArcheologyPreflight(
  projectId: string | null,
  { onError }: UseArcheologyPreflightOptions = {},
) {
  const api = useApiClient()
  const onErrorRef = useRef(onError)
  onErrorRef.current = onError

  // Discards a response whose request has since been superseded, so a slow
  // first fetch cannot overwrite a fast second one — the same reason the
  // estimate is never cached.
  const requestRef = useRef(0)
  // The project the CURRENT estimate was measured for. Authorize posts against
  // this, not against `projectId`: the panel's × can close the panel (and null
  // `opsProjectId`) while the modal is still up, and consent given for one
  // project must never launch a run on another.
  const measuredRef = useRef<string | null>(null)

  const [preflightOpen, setPreflightOpen] = useState(false)
  const [preflight, setPreflight] = useState<ArcheologyPreflight | null>(null)
  const [preflightLoading, setPreflightLoading] = useState(false)

  const closePreflight = useCallback(() => {
    requestRef.current += 1
    measuredRef.current = null
    setPreflightOpen(false)
    setPreflightLoading(false)
    setPreflight(null)
  }, [])

  /**
   * Opens the modal and refetches. The estimate is never reused: it can be
   * refused three separate ways (`fits`, `locality.satisfied`, `gate.allowed`),
   * all of which move, and api/client.ts:516-517 says the same at the source.
   * A failed measure closes the modal rather than leaving it spinning — there
   * is nothing to consent to without an estimate.
   */
  const openPreflight = useCallback(async () => {
    if (!projectId) return
    const token = ++requestRef.current
    measuredRef.current = projectId
    setPreflight(null)
    setPreflightOpen(true)
    setPreflightLoading(true)
    try {
      const data = await api.getArcheologyPreflight(projectId)
      if (requestRef.current !== token) return
      setPreflight(data)
      setPreflightLoading(false)
    } catch (e) {
      if (requestRef.current !== token) return
      measuredRef.current = null
      onErrorRef.current?.(
        e instanceof Error ? e.message : 'Couldn’t measure the tree.',
        'warning',
      )
      setPreflightLoading(false)
      setPreflightOpen(false)
    }
  }, [api, projectId])

  /**
   * Posts the consent block. A refusal leaves the modal open: the user typed an
   * origin and ticked an acknowledgement, and making them do it again because
   * the server said no is punishing them for the server's answer.
   */
  const authorizePreflight = useCallback(async (args: ArcheologyAuthorizeArgs) => {
    const target = measuredRef.current
    if (!target) return
    try {
      await api.runArcheology(target, args)
      requestRef.current += 1
      measuredRef.current = null
      setPreflightOpen(false)
      setPreflight(null)
    } catch (e) {
      onErrorRef.current?.(
        e instanceof Error ? e.message : 'Couldn’t start the run.',
        'error',
      )
    }
  }, [api])

  return {
    preflightOpen,
    preflight,
    preflightLoading,
    openPreflight,
    closePreflight,
    authorizePreflight,
  }
}
```

Two details that are not style:

- **`'Couldn’t …'` is written as the escape, not as a literal `’`** — the convention Task 8
  documented for this workspace (`useProjectManager.ts` spells all nine of its error strings that
  way).
- **Neither handler can reject.** Every `await` is inside a `try`, and the `catch` only calls
  `onErrorRef.current?.(…)`. That is what makes it safe for `App.tsx` to hand both straight to props
  typed `(): void` — a `() => Promise<void>` is assignable to a `void`-returning signature in
  TypeScript, and with no rejection path there is no floating rejection to swallow. Both consumers
  need it: `onLaunchArcheologyPreflight?(): void` (contract §2) and
  `onAuthorize(args: ArcheologyAuthorizeArgs): void` (`ArcheologyPreflightModal.tsx:15`).

---

- [ ] **Step 12: Run it and watch it pass**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx vitest run src/hooks/__tests__/useArcheologyPreflight.test.tsx 2>&1 | tail -3
```

Expected — **+8 tests in this file**, all green:

```
 Test Files  1 passed (1)
      Tests  8 passed (8)
```

---

- [ ] **Step 13: Wire `App.tsx`**

Six edits in `src/prep/dashboard/src/App.tsx`. **Every one is anchored on quoted text; the line
numbers are hints only.** Merge-base numbers were read on 2026-09-11 (file: 1376 lines); the
post-Task-10 figures are estimates, because tasks 8, 9 and 10 all insert above these points and
none of those insertions is measurable from here. Apply **bottom-up** — (f), (e), (d), (c), (b),
(a) — or re-grep the anchor after each edit.

**(a) The modal, in the `@prep/ui` value import** *(merge-base `:18`; ≈`:20` post-Task-10)*. Find

```tsx
  // Archeology (Plan 2026-09-08)
  ArcheologyFreezeBadge,
```

and insert below `ArcheologyFreezeBadge,`, under that same comment:

```tsx
  ArcheologyPreflightModal,
```

No change to the **type** import at `:3`: `App.tsx` holds no archeology type of its own — the hook
owns `ArcheologyPreflight` and `ArcheologyAuthorizeArgs`, and the modal's props are contextually
typed from `ArcheologyPreflightModalProps`.

**(b) The hook import** *(merge-base `:42`; ≈`:44`)*. Insert after

```tsx
import { useWatchSystem } from './hooks/useWatchSystem'
```

this line:

```tsx
import { useArcheologyPreflight } from './hooks/useArcheologyPreflight'
```

**(c) Call the hook** *(≈`:287`; no merge-base equivalent — the anchor is Task 8's own code)*.
Insert immediately after Task 8's panel-reset effect, which ends:

```tsx
  useEffect(() => {
    if (opsProjectId && !projectSummaries.some((p) => p.id === opsProjectId)) {
      setOpsProjectId(null)
    }
  }, [projectSummaries, opsProjectId])
```

Append below it:

```tsx

  // ── Archeology pre-flight (hook) ─────────────────────────────
  // Bound to `opsProjectId`, never `selectedProjectId` (contract §8). The
  // launcher lives in the operations panel, and that panel follows its own
  // project, so a locked row — which can never be selected — can still start
  // a run. `showToast` and `opsProjectId` are both declared above this line;
  // contract §12 is about exactly that ordering.
  const {
    preflightOpen, preflight, preflightLoading,
    openPreflight, closePreflight, authorizePreflight,
  } = useArcheologyPreflight(opsProjectId, {
    onError: (msg, variant) => showToast(msg, variant),
  })
```

This position is load-bearing. It must sit **after** the `useProjectManager` destructure — the block
whose first line is
`selectedProjectId, selectedProject, projectStatus, projectStatusUnreachable, projectSummaries,`
(merge-base `:238`) — and after Task 8's `opsProjectId` `useState`; **not** beside the earlier
`useState` group near `const [addModalOpen, setAddModalOpen] = useState(false)` (merge-base `:128`).
`opsProjectId` is a `const` in the same `function App()` scope, and a hook argument written above
its declaration is `TS2448` and a blank dashboard on first paint (contract §12).
`showToast(msg, variant)` typechecks with `variant` possibly `undefined` — `showToast`'s second
parameter has a default
(`const showToast = useCallback((text: string, variant: ToastVariant = 'error', duration?: number) => {`,
merge-base `:125`), and `useSearchContext` (merge-base `:307`) already passes it exactly this way.

**(d) Pass the launcher into the sections** *(≈`:1323`)*. Inside Task 8's `overlay` block, insert
after this line:

```tsx
                onDelete={(purge) => handleDeleteProject(projectId, purge)}
```

this line:

```tsx
                onLaunchArcheologyPreflight={openPreflight}
```

`openPreflight` is passed directly rather than through a `useCallback` wrapper: it returns
`Promise<void>`, which TypeScript accepts for `onLaunchArcheologyPreflight?(): void`, and it cannot
reject (Step 11). **Nothing is added to `<ProjectOperationsPanel>`** — contract §2: "The shell
declares ONLY what it reads. No operation callbacks on the shell." The panel's props stay `open`,
`project`, `onClose` and `children`, exactly as Task 8 left them.

**(e) Correct the stale comment on the freeze badge, and leave the prop alone**
*(merge-base `:1327`; ≈`:1384`)*. Replace

```tsx
                    onRerun={undefined /* T4.1 pre-flight modal opens this — not yet built */}
```

with

```tsx
                    /* The pre-flight modal is built and wired (Task 11) — but from the
                       operations panel, which binds to opsProjectId. This badge reports
                       archeologyStatus for the SELECTED project, so handing it that
                       opener would launch a run on a different project than the badge
                       describes. Re-run needs its own selected-project-bound opener. */
                    onRerun={undefined}
```

No behaviour changes: the badge returns `null` unless `status?.enabled`
(`ArcheologyFreezeBadge.tsx:56`) and its "Re-Run Archeology Snapshot…" item is already inert while
`onRerun` is undefined (`:83`). The comment is corrected because "not yet built" becomes false in
this commit and the next reader would otherwise go looking for work that is done. Filed as
T11-TODO-2.

**(f) Render the modal** *(merge-base: the `/>` at `:1371` that closes the `<AddProjectModal` opened
at `:1360`; ≈`:1428`)*. The anchor is this exact three-line tail at the end of the component:

```tsx
        onUpgrade={() => { setAddModalOpen(false); openSettingsAt('license') }}
      />
    </>
```

which becomes:

```tsx
        onUpgrade={() => { setAddModalOpen(false); openSettingsAt('license') }}
      />

      <ArcheologyPreflightModal
        open={preflightOpen}
        data={preflight}
        loading={preflightLoading}
        onClose={closePreflight}
        onAuthorize={authorizePreflight}
      />
    </>
```

Rendering it unconditionally is correct: it returns `null` when `!open`
(`ArcheologyPreflightModal.tsx:82`) and otherwise portals to `document.body` (`:109`) at `z-[9999]`
(`:112`), above the panel's `z-[45]` (contract §11). Those five props are exactly
`ArcheologyPreflightModalProps` minus its optional `className` (`ArcheologyPreflightModal.tsx:8-16`),
and `ArcheologyAuthorizeArgs` is exactly what `runArcheology` takes (`client.ts:535-538`), so no
adapter sits between the consent form and the POST.

These six edits add roughly **+29 lines** to `App.tsx`. **Do not assert an absolute line total** —
it depends entirely on what tasks 8–10 inserted, and an absolute is a gate that goes stale rather
than a gate that catches anything.

---

- [ ] **Step 14: Verify every gate against the Step 0 recording**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

Expected: **`0 failed`**, with **+1 test file** (`src/api/__tests__/archeologyClientSurface.test.ts`)
and **+8 tests** (4 in Step 1, 4 in Step 5) over your Step 0 recording. Every test written by an
earlier task must still pass — in particular Task 4's `navigationExports.test.ts`, which reads the
root barrel this task edits and would go red if the navigation export lists had been touched, and
Task 6's and Task 7's `ProjectOperationsPanel.test.tsx`, now reporting 42.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "ui tsc exit=$?"
```

Expected — contract §1, unchanged: **`ui tsc exit=0`, no output.** Three hazards this catches that
vitest cannot:

1. `TS2420` — the interface gained a member the mock does not implement (Step 7a without 7b).
2. `TS6133` — `onLaunchArcheologyPreflight` destructured in Step 3(a) without the `<Section>` from
   3(b) that reads it. `noUnusedLocals` is on at `packages/ui/tsconfig.json:15`.
3. `TS2305` — `ArcheologyPreflight` re-exported from the barrel under a misspelling.
   `"include": ["src"]` (`packages/ui/tsconfig.json:25`) also covers the new `src/api/__tests__/`
   file; no story file needs an edit, because this task removes nothing.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -E 'error TS' | grep -v '^src/hooks/useEnrichment\.ts' || echo "OK: nothing outside the contract §1 baseline"
```

Expected: **`OK: nothing outside the contract §1 baseline`**. Any line naming `src/App.tsx`,
`src/hooks/useArcheologyPreflight.ts` or `src/hooks/__tests__/useArcheologyPreflight.test.tsx` is
this task's. The three most likely:

- `TS2339: Property 'getArcheologyPreflight' does not exist on type 'ApiClient'` — Step 7(a) was
  skipped, and the hook is calling a method only the concrete class has.
- `TS2305: Module '"@prep/ui"' has no exported member 'ArcheologyPreflight'` — Step 7(c) was skipped.
- `TS2448: Block-scoped variable 'opsProjectId' used before its declaration` — Step 13(c) landed
  above Task 8's `useState` instead of after its reset effect (contract §12).

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected: **`6`** — contract §1's six `TS2322`s in `src/hooks/useEnrichment.ts` at 110, 111, 285,
286, 657 and 658. They predate this branch, no task in this plan edits that file, and **they are not
yours — do not fix them.** Both commands are needed: the first proves nothing new appeared, the
second proves nothing old was "helpfully" cleaned up.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm test -w code-index-dashboard 2>&1 | tail -4
```

Expected: **`0 failed`**, with **+1 file and +8 tests** over your Step 0 recording. Task 2's
`toProjectSummary.test.ts` and `saveConfigRefresh.test.tsx` must both still be green; this task adds
a sibling file and edits neither the hook they exercise nor the config that runs them.

**The three binding checks — contract §8, mechanically.**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
grep -n 'useArcheologyPreflight(' src/prep/dashboard/src/App.tsx
grep -c 'selectedProjectId' src/prep/dashboard/src/hooks/useArcheologyPreflight.ts
grep -n 'onRerun=' src/prep/dashboard/src/App.tsx
```

Expected:

1. one call site, reading `useArcheologyPreflight(opsProjectId, {` — **if it says
   `selectedProjectId`, stop and fix it.** The panel would then be showing one project's controls
   while measuring and launching another's, and a locked row could not start a run at all.
2. **`0`** — the hook never names the selection.
3. `onRerun={undefined}` only. The freeze badge stays unwired (T11-TODO-2).

**The accessibility check — contract §9, mechanically.**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
grep -n 'archeology-desc' packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx
```

Expected: **exactly two lines** — the `<p id=…>` and the `<Button aria-describedby=…>`, both
`` `${uid}-archeology-desc` ``. One line means the association is half-applied: a dangling IDREF is
worse than no attribute, because it announces nothing while looking wired. The fourth test in Step 1
fails in both directions.

---

- [ ] **Step 15: Walk it in the running app**

Six things here cannot be seen from a happy-dom test, and three of them are the reason this task
exists.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && npm run dev
```

1. Open any project's operations panel. Below *Scheduler priority* there is a
   **Reverse-engineering** section whose button reads "Reverse-engineering pre-flight…". Click it:
   the modal opens **immediately** in its loading state ("Measuring the tree…"), then resolves to
   the estimate table. It never sits blank while the tree is measured.
2. With the modal open, press **Escape once**: only the modal closes, and the operations panel is
   still there behind it. Press Escape again: the panel closes. (Task 6's guard; this task is the
   first thing that can actually exercise it, and it is Task 6's hand-off #5(a).)
3. Stop the daemon and click the button: a warning toast appears and the modal does **not** stay
   spinning.
4. Open the pre-flight, type an origin, tick the acknowledgement, and authorize against a project
   the gate refuses. The error is shown and **the modal stays open with your typed consent intact**.
5. The button sits in the same visual family as *Archive project* / *Delete project…* directly
   below it — same outline treatment, same left alignment. (All four are under-styled in the
   shipped app for the `border-input` / `hover:bg-accent` reason in contract §10; that is
   T6-TODO-1 / T7-TODO-1, and this task must not fix it for one button only.)
6. **Tab to the launch button with a screen reader running** (VoiceOver: ⌘F5). It must announce the
   button's name *and then* the explanation — "…the whole source tree is sent to the assigned
   endpoint, so the run needs your consent first…". If you hear only the name, the
   `aria-describedby` is missing or its IDREF dangles. Repeat from the rotor's button list, where
   the prose is not on screen beside the control at all — that is the case this wiring exists for.
   Then **open the panel on a locked (archived) row and repeat items 1 and 6 there**: locked rows can
   never be selected, so they are exactly the rows a selection-bound launcher would strand.

---

- [ ] **Step 16: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx \
        packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx \
        packages/ui/src/api/client.ts \
        packages/ui/src/api/mock.ts \
        packages/ui/src/api/__tests__/archeologyClientSurface.test.ts \
        packages/ui/src/index.ts \
        src/prep/dashboard/src/hooks/useArcheologyPreflight.ts \
        src/prep/dashboard/src/hooks/__tests__/useArcheologyPreflight.test.tsx \
        src/prep/dashboard/src/App.tsx
git commit -m "feat(ui): the archeology pre-flight affordance, wired end to end

ArcheologyPreflightModal was finished, tested, exported and imported nowhere, so
nothing in the running app could start a reverse-engineering run. The operations
panel now launches it, and the modal's Authorize reaches the endpoint that runs
it.

Three things were actually missing, none of them the client methods the plan
assumed. getArcheologyPreflight and runArcheology existed on PrepApiClient but
not on the ApiClient interface that useApiClient() returns, so App.tsx could not
call them; ArcheologyPreflight and ArcheologyAuthorizeArgs were not exported from
the barrel, so the dashboard could not name them; and nothing called either
endpoint. All three are closed here, with MockApiClient stubbed to refuse rather
than fake a green light on a consent surface for an expensive irreversible run.

The state lives in a hook rather than inline in a 1400-line component, so the
rules the consent surface depends on are testable. The estimate is refetched on
every open, because it can be refused three separate ways that all move and a
stale one misstates the cost. A failed measure closes the modal instead of
leaving it spinning. A refused launch leaves it open, because the user typed an
origin and ticked an acknowledgement and the server's answer is not their
mistake. Authorize posts against the project the estimate was measured for, not
against whatever the panel points at by then.

The hook binds to opsProjectId, never to the selection, so a locked row - which
can never become the selected row - can still start a run. The freeze badge's
Re-run stays unwired for the same reason in reverse: it reports the selected
project's status, and an opsProjectId-bound opener would launch a run on a
different project than the badge describes.

What the button consents to is its accessible description, not prose that
happens to sit above it: the explanation carries a useId-scoped id and the
button references it with aria-describedby, so a reader arriving by Tab or from
a screen reader's element list hears that the whole source tree leaves the
machine.

The panel section names no model, no tier and no estimate. Those belong to the
modal, which already renders them and can refuse on any of them.

+4 tests in the panel's test file: the section is absent without a launcher,
fires it once when present, says consent is required while naming no model, and
exposes that explanation as the button's accessible description. +4 in a new api
guard: both methods answer on the mock, both types are named in the barrel. +8
in a new dashboard hook test: the loading state precedes the estimate, every
open refetches, a failed measure closes, a refused launch does not, authorize
posts the consent args against the project that was measured even after the
panel moves on, and nothing fires without a project."
```

---

### TODO rows this task files rather than fixes

| id | row |
|---|---|
| **T11-TODO-1** | **ADDENDUM §4(2)/(4): archeology's progress and blueprints are unreachable.** `grep -n archeology src/prep/dashboard/src/hooks/useDashboardPanels.tsx` returns nothing, so `GraphEnrichmentPipeline` never receives the `archeology` prop, `ArcheologyWaves` never mounts, and `onRerunArcheology` / `onCancelArcheology` / `onDiscardArcheology` are dead props — `grep -rn 'onRerunArcheology\|onRunArcheology' src/prep/dashboard/src` returns nothing at all. `subsystem-blueprints` is never registered as a panel; its only mention in the dashboard is the `allPanelDefs.some((p) => p.id === 'subsystem-blueprints')` guard (`App.tsx:1313-1314`, merge-base), which nothing satisfies, so `SubsystemBlueprintsPanel` and its `onRunArcheology` empty state never render and the "View blueprints" menu item is permanently hidden. Both components are finished and tested in `packages/ui` (`ArcheologyWaves.test.tsx`, `SubsystemBlueprintsPanel.test.tsx`); what is missing is the dashboard-side status thread and the panel registration. |
| **T11-TODO-2** | **`ArcheologyFreezeBadge.onRerun` is still undefined.** It is the one *reachable* second launch site, and it cannot use this task's opener: contract §8 binds archeology to `opsProjectId`, while the badge reports `archeologyStatus` for the **selected** project (`App.tsx:420`, merge-base). Wiring it needs a second, selection-bound instance of `useArcheologyPreflight` — or a decision that one pre-flight surface serves both bindings. Not a refactor; a product decision about what "re-run" means when two projects are on screen. |
| **T11-TODO-3** | **`getArcheologySnapshot` and `discardArcheology` are on `PrepApiClient` (`client.ts:551`, `:563`) but not on the `ApiClient` interface**, so they are unreachable from the dashboard for the same reason the other two were. They are the Subsystem Blueprints panel's and the discard action's inputs, i.e. T11-TODO-1's dependencies. Add them together with that work, and stub them on `MockApiClient` in the same commit — `implements ApiClient` makes that mandatory, which is the whole value of putting them on the interface. |

### Hand-off to Task 12

1. **A story for the new section, or none.** Contract §3 makes Task 12 the sole owner of every
   `*.stories.tsx`; this task adds none. If `ProjectOperationsSections` gets a story, give it one
   with `onLaunchArcheologyPreflight` supplied and one without, because the section's presence *is*
   the prop. `MockApiClient.getArcheologyPreflight` now returns `fits: false` and
   `gate.allowed: false`, so a story that also mounts `ArcheologyPreflightModal` shows the refusal
   path rather than an invented green estimate — keep it that way.
2. **Nothing in this task's JSDoc is unsafe for the public Storybook bundle.** Every block added
   above is free of `file:line` citations and design-review history; the citations live in `//` and
   `{/* */}` comments inside function bodies, which Storybook does not render. Task 12's
   verification must still run `STORYBOOK_PUBLIC=true npx storybook build`.
3. **Final verification gains two lines.** Add to the manual list: *with the pre-flight modal open,
   Escape closes only the modal; the operations panel is still there behind it, and a second Escape
   closes the panel* (Task 6's hand-off #5(a), first performable at Step 15 item 2); and *the
   Reverse-engineering launch button announces its explanation as a description, including from a
   screen reader's button list where that prose is not on screen* (contract §9, Step 15 item 6). If
   Task 12 runs axe over the panel, this association has nothing for `aria-valid-attr-value` to
   complain about: the `<p>` is a sibling inside the same `<section>` as the button and is never
   portalled, so the IDREF always resolves in the same document.

---

## Task 12: Storybook — the spec home for everything this plan changed

S8 (README decision log, 2026-09-08) makes Storybook the spec home for new
components. Contract §3 makes this task the **sole owner of every Storybook story
file**, so this is where all six story surfaces the plan touched get reconciled at
once: the two components it creates, the three it changes, and the one composition
story that still renders the pre-inversion sidebar.

**What the eleven frozen tasks handed here.** Each of these is an explicit
hand-off, not an inference:

| From | Hand-off |
|---|---|
| Task 4 (#7) | `ProjectRowIndicators.stories.tsx`, with the story names `AutoBuildConfigured` (**never** `AutoBuildArmed`, contract §6), `LockedOnFree`, `LockedNormalisedOnPro`, `QueuedBehindExclusive`, `BuildingUnselected`, `StatusUnknown`, `CollapsedRail`; and a `STORYBOOK_PUBLIC=true` build in this task's verification. |
| Task 5 | `WithOverlay` on `AppShell.stories.tsx`, appended after `CollapsedSidebar` (`:87-109`), passing **both** `tabs` and `overlay`, the overlay carrying Task 6's exact positioning classes so the story *is* the spec for the slot's vertical extent. |
| Task 9 (#3) | `ProjectList` stories, including the locked row in both themes — Task 1 repaired that treatment and nothing renders it yet. |
| Task 9 (#4) | The completeness grep: after Task 9 exactly one hit survives for the five removed props, and it is the `REMOVED` guard array in `ProjectList.row.test.tsx`. |
| Task 10 (#2) | `CollapsedSidebar` still renders `<div className="p-2 text-center text-gray-400">...</div>` instead of the real rail; `FullDashboard.stories.tsx` still carries the `{!sidebarCollapsed && (<ProjectList …>)}` wrapper the app dropped; and the rail deserves a story of its own, with a locked row in both themes. |
| Contract §3 | Tasks 3 and 5 add **no** stories — `StatusBadge`'s new `dot` variant and `AppShell`'s new `overlay` slot are undocumented until this task runs. |

> **Storybook is 7.6.21 here, not 8.** `packages/ui/package.json` pins
> `storybook` (`:79`), `@storybook/react` (`:60`), `@storybook/react-vite`
> (`:61`) and every addon (`:56-58`) at `^7.6.10`; the installed resolution is
> 7.6.21. `@storybook/testing-library@0.2.2` (`:62`) is the interaction library
> and **`@storybook/test` does not exist in this tree** — nor does
> `@storybook/jest`, so a play function here performs interactions and asserts
> nothing. Use CSF3 with `Meta`/`StoryObj` imported from `@storybook/react`. The
> plan header's "Tech Stack: … Storybook 8" line is wrong; this task overrides it
> and the header should be corrected to "Storybook 7.6" when the plan is next
> touched.

> **A Storybook build is not a typecheck.** `.storybook/main.ts:55-58` uses
> `@storybook/react-vite` (esbuild, transpile-only) with no `typescript.check`
> option set, so `storybook build` bundles a file with type errors without
> complaint. The gate that catches prop drift is
> `npx tsc --noEmit -p tsconfig.json`, whose `include` is `["src"]` and therefore
> covers `src/stories/**`. Every step below relies on `tsc` for correctness and on
> the build only for module resolution and for the public/private story split.

> **A green story does not prove a class ships.** Storybook compiles with
> `packages/ui/tailwind.config.js`, which *does* define `destructive`
> (`:127-129`); the shipped dashboard compiles the same source with
> `src/prep/dashboard/tailwind.config.js`, which does not (contract §10). A
> `text-destructive` that looks right in Storybook is invisible in the app. Every
> class written in this task is from contract §10's both-configs-safe set:
> `background`, `surface`, `surface-raised`, `border`, `text`, `text-muted`,
> `text-subtle`, `primary`, `error`, plus Tailwind core.

> **There is no light-mode override selector.** `src/tokens/index.css` declares
> the light values on bare `:root` (`:24`, `:42`, `:73`, `:102`, `:117`, `:131`,
> `:149`, `:168`) and the dark values under `.dark, [data-theme="dark"]`
> (`:228-229`). A subtree can therefore be **forced dark** with
> `<div className="dark">`, but it cannot be forced light — nothing restores
> `:root`'s values inside a dark document. Every "both themes" story below is
> built on that asymmetry: one half follows the Mode toolbar, the other half is
> always dark, and the reviewer sets Mode to Light to see the pair. Do not
> "fix" this with a `light` class; it would silently do nothing.

**Files:**
- Create: `packages/ui/src/stories/navigation/ProjectRowIndicators.stories.tsx` (+14 stories)
- Create: `packages/ui/src/stories/navigation/ProjectOperationsPanel.stories.tsx` (+7 stories)
- Create: `packages/ui/src/stories/navigation/ProjectList.stories.tsx` (+5 stories)
- Modify: `packages/ui/src/stories/navigation/AppShell.stories.tsx` (+1 story; fixture fields; `CollapsedSidebar` renders the real rail)
- Modify: `packages/ui/src/stories/status/StatusBadge.stories.tsx` (+1 story; `variant` in `argTypes`)
- Modify: `packages/ui/src/stories/dashboard/FullDashboard.stories.tsx` (no new story; the composition catches up with Tasks 5, 8, 9 and 10)

**Not touched, on purpose.** `packages/ui/src/index.ts` and
`packages/ui/src/components/navigation/index.ts` (Task 4, contract §3 — this task
exports nothing). `ProjectRowIndicators.tsx`, `ProjectOperationsPanel.tsx`,
`ProjectOperationsPanel.sections.tsx`, `ProjectList.tsx`, `AppShell.tsx`,
`StatusBadge.tsx` — **no component source is edited here, not even a comment.**
The pass-3a draft reserved the right to rewrite JSDoc in three component files if
a leak gate tripped; Step 7 below establishes that the gate passes for every
component whose props a new story exposes, and routes the one file that *would*
leak around the docgen instead of re-editing a frozen task's prose. Also not
touched: `.storybook/main.ts` — see Step 7.

**Nothing is orphaned by this task.** It removes no prop and no import from any
component. The three ways it can trip `noUnusedLocals` / `noUnusedParameters`
(`packages/ui/tsconfig.json:15-16`) are all inside story files and all caught by
Step 8's `tsc`: an import added to a story without a reader, the
`handleCyclePriority`-shaped hazard of adding a handler and forgetting its JSX,
and `setProjects` re-introduced in `FullDashboard.stories.tsx` without the
handlers that write it.

---

### Where this departs from the pass-3a draft of this task, and why

| # | The draft had | The authority | Resolution |
|---|---|---|---|
| 1 | `ProjectRowIndicatorsProps` as `{ project; isPro; className? }` | Contract §2 lists **five** members: `project`, required `isPro`, `deprioritized?`, `collapsed?`, `className?` | Both missing props are used. `deprioritized` drives `QueuedBehindExclusive`; `collapsed` drives `CollapsedRail`, which Task 4's hand-off names and the draft explicitly refused to write. |
| 2 | `<ProjectOperationsPanel … isPro={false} …>` | Contract §2: the shell's props are `open / project / onClose / className? / children?` — "**No operation callbacks on the shell**" | `isPro` removed from every panel call. It stays on `ProjectOperationsSections`, where §2 puts it. Passing it to the shell is `TS2322`. |
| 3 | `<ProjectOperationsSections … onSetAutoBuild={noop} />`, and no `onUnarchive` | Contract §2 + §6: **"NO `onSetAutoBuild`. Auto-build is READ-ONLY here"**; `onUnarchive(): void` is **required** | `onSetAutoBuild` removed (it is not on the interface — `TS2322`), `onUnarchive` added (omitting a required member is `TS2741`). |
| 4 | Story name `AutoBuildArmed`, caption "Auto-build configured **on**" | Contract §6: the wording is **`Auto-build configured`** — never "on", "armed", or "watcher running" | Renamed `AutoBuildConfigured`; every caption says *configured*. Task 4's hand-off #7 names the same rename in terms. |
| 5 | `BuildStatusKnown` / `BuildStatusUnknown`, no `BuildingUnselected`, no `LockedOnFree` | Task 4 hand-off #7 fixes seven story names | The mandated seven are present under their mandated names. |
| 6 | "The collapsed-rail row (D-11) gets no story: Task 10 owns what a 64px rail renders" | Task 10 is **frozen and landed**; its hand-off #2 asks this task for exactly that story | Written. The rail's layout is no longer a guess — Task 10's implementation is on disk and this story renders against it. |
| 7 | Each case drawn on **two** grounds | Contract §4 adds a third: a locked row is `bg-background`, not `bg-muted` | Three grounds. A dot that vanishes on a *locked* row is as broken as one that vanishes on the selected row, and Task 1's repair is what made `bg-background` the locked ground. |
| 8 | `DeleteConfirmation` carried `docs: { disable: true }`, justified as "the dialog would cover the docs page" | Measured: `@storybook/blocks` computes `autoplay = props.autoplay ?? storyParameters.autoplay ?? !1` — **play functions do not autoplay in docs** | The parameter is dropped. The story stays on the docs page, where it renders the un-actioned panel; the dialog appears only in canvas, where the play function runs. |
| 9 | `Step 8: Commit` after Step 4 — three step numbers missing | Audit findings 5 and 7 | Steps run **0 through 9**, contiguous. |
| 10 | Silent on `ProjectList`'s own prop JSDoc | Contract §3 gives `ProjectList.tsx` prose to Tasks 9/10, and both wrote `file:line` and `contract §` into **prop** JSDoc | Step 7 routes around it: `ProjectList.stories.tsx`'s meta declares no `component`, so no docgen table is generated and nothing leaks — in the Controls panel or in docs. The prose fix is a TODO row, not a re-edit of frozen text. |

### Findings dispositions (`findings/task-12.md`, 8 findings; `findings/task-global.md`, 4)

- **1 — [HIGH] the prop removal breaks `FullDashboard.stories.tsx`.**
  **Already discharged by frozen Task 9**, which made the minimum call-site repair
  in the same commit as the removal (four JSX attributes at `:1432-1436` and the
  two handlers at `:1022-1039`; 1500 → 1481 lines). Task 9's hand-off #4 supplies
  the completeness check and Step 0 below runs it. The finding's own two
  corrections are adopted verbatim: the failing gate is `tsc` in `packages/ui`
  (`"include": ["src"]`), **not** `storybook build`, which is esbuild and
  transpile-only; and `src/stories/navigation/AppShell.stories.tsx` passes none of
  the removed props (`:37-42`, `:67-72`), so Step 4's edit is unaffected. What is
  *not* discharged is everything Task 9 deliberately left — the rail, the
  operations trigger, the overlay — and Step 6 does that.
- **2 — [HIGH] the cold state is a story with no implementation, and the one
  state that matters is an invisible dot.** **Discharged in substance by frozen
  Tasks 2, 3 and 4, and recorded here.** Contract §5 replaced the premise: the
  build dot renders iff `status_known`, so a never-polled project shows **no**
  build mark at all rather than a `bg-surface-raised` "Pending" on a
  `bg-surface-raised` row. Task 3 additionally gave the dot its own solid-fill map
  with a non-colour axis and proved eight distinct strings. This task keeps
  `FreshProject` and says what it is — a record of behaviour decided in contract
  §5 and tested in Task 4, not the place the empty case is decided — and adds the
  three-ground `Vocabulary` screen that makes the D-10 judgement possible by eye.
- **3 — [MEDIUM] D-1's premise is wrong; gating on `selected` hides truthful
  Building state.** **Discharged by contract §5** — there is no `selected` prop on
  `ProjectRowIndicators` at all. The finding's requested `BuildingUnselected`
  story is written, under that name (Task 4 hand-off #7), with a caption that
  states the surviving reason: `building` is truthful on any row because it comes
  from a per-id Set, not from the polled status of one project.
- **4 and 7(4) — [MEDIUM/LOW] the new stories ship into the public bundle
  carrying internal prose.** **Adopted, both halves.** Step 7 is a JSDoc-scoped
  leak gate over every component whose props a new story exposes, plus the story
  files themselves; Step 8 builds `STORYBOOK_PUBLIC=true` and asserts the new
  stories are **present** in it. The stories are deliberately *not* added to
  `internalStoryFilter`: a project row and its operations panel are core product
  surface, and the filter's two stated criteria (`.storybook/main.ts:16-21`) are
  internal-only surfaces and internal prose — the second of which Step 7 removes
  at the source. The two specific lines the finding quoted are already gone:
  contract §5 deleted the `selected` prop whose JSDoc cited
  `useProjectManager.ts:185`, and frozen Task 6 shipped a component JSDoc with no
  "the first proposal got wrong" and no `z-30`.
- **5 and 7 — [LOW] Storybook major, step numbering, and the Step 1 pointer.**
  **Adopted.** 7.6.21 throughout; steps 0-9 contiguous; the "read the house
  pattern" pointer at `src/components/navigation/SidebarPipelineQueue.stories.tsx`
  is gone — that file is a Phase-119 old-vs-new comparison whose `meta` is at
  `:149` over a locally-inlined component, so `sed -n '1,40p'` on it prints no
  `Meta` at all, and it is on the public-build exclusion list. The house shape is
  stated inline and matches `src/stories/navigation/AppShell.stories.tsx`, which
  Step 4 edits anyway.
- **6 — [LOW] static ids and a global radio `name` break the autodocs page.**
  **Discharged by frozen Task 7**, which derives every `<label htmlFor>` target
  and the radio `name` from `useId()`. `TwoInstances` is the story that makes a
  regression visible, and Step 9's by-eye list carries the check. Per the
  finding, `id="project-operations-panel"` is left alone — and contract §8 went
  further and dropped `aria-controls` entirely, so the id has no cross-story
  consumer at all.
- **8 — [LOW] `AppShell.stories.tsx` never renders the slot Task 5 adds.**
  **Adopted**, as Step 4. The plan's File Structure row for
  `packages/ui/src/stories/navigation/*.stories.tsx` should read **Create +
  Modify**, naming `AppShell.stories.tsx` and `StatusBadge.stories.tsx` as the
  modified files and `FullDashboard.stories.tsx` beside them.
- **global 2, 3, 4 — [MEDIUM/LOW] D-4's z-index table is wrong.** **Declined as
  out of boundary**, three ways to the same end: D-4 lives in the plan's
  "Decisions locked" section, and contract §11 has already restated the scale
  correctly (z-40 catchers · z-50 dropdowns/popovers/sticky · z-[90] UpdateBanner
  · z-[95]/z-[100] banners + toasts · z-[110] SettingsOverlay · z-[9999] modals).
  Nothing in this task restates the scale; the one `z-[45]` this task writes is
  quoted from contract §8 as a positioning class, not as an argument.
- **global 1 — [MEDIUM] "Active MCP" is scoped out in a half-line.** **Declined
  as out of boundary.** Part A (the false "Serve this project's index to connected
  tools" copy) is already fixed in frozen Task 7, whose `ControlRow` description
  reads "Run builds and keep this project's index in sync." Part B is an edit to
  the plan's *Out of scope* section, which this task does not own.

---

- [ ] **Step 0: Record the three contract §1 baselines, then gate on the frozen interfaces**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && git status --porcelain
```

Expected: **no output.** Tasks 1-11 are committed and nothing is half-applied.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx vitest run 2>&1 | tail -4
```

**Write both numbers down.** This task adds **no test file and changes no
component**, so its delta is **+0 files / +0 tests** — Step 8 compares against
exactly this reading. For orientation only, contract §1's merge-base is 23 files /
311 tests and Tasks 1, 3, 4, 5, 6, 7, 8, 9, 10 and 11 have added files since. The
gate is your recording, never an absolute.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1: **`exit=0`, no output.**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep -c 'error TS'
```

Expected — contract §1: **`6`**, all `TS2322` in `src/hooks/useEnrichment.ts` at
110, 111, 285, 286, 657 and 658. "No errors" is false for this workspace.

Now record the story-file counts this task moves, and prove the split logic on the
untouched tree:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && node -e "
const {readdirSync}=require('fs'); const {join}=require('path');
const STORY=/\.(stories\.(js|jsx|mjs|ts|tsx)|mdx)\$/;
const internal=/(BugReportModal|EnterpriseAdminPanel|ConcurrencyHealth|CapacityHealth|RecentSwarmLogs|ProbeButton|PlanDropdown|SidebarPipelineQueue|RoadmapPanel|AuditPanel|OpportunitiesPanel|GraphEnrichmentPipeline|LogConsole|SwarmActivityPanel|SidebarAIGateway|AIModelsSettings|ProvenanceChip|RebuildDropdown|RebuildingRow|RecoverStagePanel|StageProgressBar|TraceCoveragePanel|GraphStructurePanel|TraceExplorer)\.stories\.[a-z]+\$/;
const walk=(d,r=[])=>{for(const e of readdirSync(d,{withFileTypes:true})){const p=join(d,e.name); e.isDirectory()?walk(p,r):STORY.test(e.name)&&r.push(p);} return r;};
const all=walk('src');
console.log('story files', all.length, '| public', all.filter(p=>!internal.test(p)).length);
for (const n of ['ProjectRowIndicators','ProjectOperationsPanel','ProjectList'])
  console.log(n, 'would be excluded from public:', internal.test('src/stories/navigation/'+n+'.stories.tsx'));
"
```

Expected, measured on this worktree:

```
story files 96 | public 71
ProjectRowIndicators would be excluded from public: false
ProjectOperationsPanel would be excluded from public: false
ProjectList would be excluded from public: false
```

The three `false`s matter: `internalStoryFilter` (`.storybook/main.ts:22-23`) is
unanchored at the start, so a new filename that happens to end with an excluded
name would be silently dropped from the shipping bundle. None of these three does.
Step 8 re-runs the count and expects **99 / 74**.

Now print the four frozen interfaces these stories are written against. **If any
of them differs from the block below, stop** — a story written to the loser's
shape is a lie that typechecks only until the next task.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui
sed -n '/export interface ProjectRowIndicatorsProps/,/^}/p' src/components/navigation/ProjectRowIndicators.tsx
sed -n '/export interface ProjectOperationsPanelProps/,/^}/p' src/components/navigation/ProjectOperationsPanel.tsx
sed -n '/export interface ProjectOperationsSectionsProps/,/^}/p' src/components/navigation/ProjectOperationsPanel.sections.tsx
sed -n '/export interface ProjectListProps/,/^}/p' src/components/navigation/ProjectList.tsx
grep -n 'auto_rebuild_enabled\|status_known' src/types.ts
grep -n "variant?: 'badge' | 'dot'" src/components/status/StatusBadge.tsx
grep -n 'overlay?: ReactNode' src/components/navigation/AppShell.tsx
```

The contract §2 surface these stories consume, with the only three departures from
the pass-3a draft marked:

```ts
export interface ProjectRowIndicatorsProps {
  project: ProjectSummary;
  isPro: boolean;                 // required
  deprioritized?: boolean;        // ← draft omitted it
  collapsed?: boolean;            // ← draft omitted it
  className?: string;
}

export interface ProjectOperationsPanelProps {
  open: boolean; project: ProjectSummary; onClose(): void;
  className?: string; children?: ReactNode;   // ← no isPro. The shell reads what it declares.
}

export interface ProjectOperationsSectionsProps {
  project: ProjectSummary;
  isPro: boolean;
  onSetActive(active: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  onArchive(): void;
  onUnarchive(): void;            // ← draft omitted it; it is required
  onDelete(purge: boolean): void;
  onLaunchArcheologyPreflight?(): void;
}
// No onSetAutoBuild anywhere. Contract §6: the panel reports auto-build, never edits it.
```

`ProjectListProps` after Tasks 8, 9 and 10: `projects`, `selectedProjectId?`,
`onProjectSelect`, `onAddProject`, `onUnarchiveProject?`, `exclusiveProjectId?`,
`isPro?`, `onToggleOperations?`, `operationsProjectId?`, `collapsed?`,
`extraActions?`, `beforeActions?`, `className?`. The five props Task 9 removed
must be gone; confirm with Task 9's own completeness check:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel && grep -rn 'onDeleteProject\|onArchiveProject\|onToggleActive\|onToggleStar\|onCyclePriority\|isDeprioritized' packages/ui/src src/prep/dashboard/src
```

Expected — Task 9 hand-off #4: **exactly one hit**, the `REMOVED` guard array
inside `packages/ui/src/components/navigation/__tests__/ProjectList.row.test.tsx`.

Finally, the two prose facts Step 4 and Step 6 depend on:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui
grep -n 'text-gray-400' src/stories/navigation/AppShell.stories.tsx
grep -n 'const \[projects\]\|{!sidebarCollapsed && (' src/stories/dashboard/FullDashboard.stories.tsx
wc -l src/stories/navigation/AppShell.stories.tsx src/stories/dashboard/FullDashboard.stories.tsx
```

Expected: one hit at `AppShell.stories.tsx:92` (the placeholder Task 10 hand-off
#2 names); `FullDashboard.stories.tsx:1024` `const [projects] = useState…` and
`:1411` `{!sidebarCollapsed && (`; and **109** / **1481** lines.

> **Why there is no red-then-green loop in this task.** Stories are not tests. The
> behaviour they specify was driven red-to-green in Tasks 1-11, whose tests are on
> disk and which Step 8 re-runs unchanged. This task's substitutes for the red are
> the interface gate above — which fails loudly if a story is about to be written
> against a shape no component has — and the per-step `tsc`, which fails on the
> first prop that drifted. **Do not write a line of story code before Step 0
> passes.**

---

- [ ] **Step 1: `ProjectRowIndicators.stories.tsx` — the vocabulary, on all three grounds**

Create `packages/ui/src/stories/navigation/ProjectRowIndicators.stories.tsx`.

Every case is drawn on the three grounds a project row can paint, because per
D-10 an indicator that resolves to its own background on one of them is not an
indicator: the unselected row is the list's `bg-surface` (contract §4), the
selected row is `bg-surface-raised` (`ProjectList.tsx:76`), and after Task 1's
repair the locked row is `bg-background` (contract §4). One screen, three grounds,
and the failure is obvious.

```tsx
import type { Meta, StoryObj } from '@storybook/react';
import { ProjectRowIndicators } from '../../components/navigation/ProjectRowIndicators';
import type { ProjectSummary } from '../../types';

/**
 * The read-only half of the project row. Every mark here reports state; none of
 * them takes a click, and none of them is focusable. The controls they replaced
 * live in the operations panel.
 *
 * Each case is drawn on the three backgrounds a row can paint — the list ground,
 * the selected row, and a locked row — because a mark that resolves to its own
 * background on any one of them is not a mark.
 */
const meta: Meta<typeof ProjectRowIndicators> = {
  title: 'Dashboard/Project/ProjectRowIndicators',
  component: ProjectRowIndicators,
  tags: ['autodocs'],
};

export default meta;
type Story = StoryObj<typeof ProjectRowIndicators>;

const base: ProjectSummary = {
  id: 'p1',
  name: 'prep',
  path: '/Users/dev/prep',
  mode: 'standalone',
  status: 'pending',
  activity_status: 'active',
  priority_level: 'none',
  auto_rebuild_enabled: false,
  status_known: false,
};

function project(over: Partial<ProjectSummary> = {}): ProjectSummary {
  return { ...base, ...over };
}

const GROUNDS: Array<{ label: string; className: string }> = [
  { label: 'list row', className: 'bg-surface' },
  { label: 'selected row', className: 'bg-surface-raised' },
  { label: 'locked row', className: 'bg-background' },
];

function Case({
  caption,
  project: p,
  isPro = false,
  deprioritized = false,
}: {
  caption: string;
  project: ProjectSummary;
  isPro?: boolean;
  deprioritized?: boolean;
}) {
  return (
    <div className="w-[26rem]">
      <p className="mb-2 text-xs text-text-muted">{caption}</p>
      <div className="overflow-hidden rounded border border-border">
        {GROUNDS.map((ground) => (
          <div
            key={ground.label}
            className={`flex items-center justify-between gap-2 border-b border-border px-4 py-3 last:border-b-0 ${ground.className}`}
          >
            <span className="truncate text-sm text-text-subtle">{ground.label}</span>
            <ProjectRowIndicators project={p} isPro={isPro} deprioritized={deprioritized} />
          </div>
        ))}
      </div>
    </div>
  );
}

export const Active: Story = {
  render: () => (
    <Case
      caption="Active. activity_status is on the wire for every project, so this mark is honest on every row."
      project={project()}
    />
  ),
};

export const Inactive: Story = {
  render: () => (
    <Case
      caption="Inactive — deactivated by the user. Builds and syncing stop; the index stays on disk."
      project={project({ activity_status: 'inactive' })}
    />
  ),
};

export const LockedOnFree: Story = {
  render: () => (
    <Case
      caption="Locked — archived, or over the Free-tier project limit. A locked row is never selectable, which is why the operations trigger has to be reachable without selecting it."
      project={project({ activity_status: 'locked' })}
    />
  ),
};

export const LockedNormalisedOnPro: Story = {
  render: () => (
    <Case
      caption="The same payload with isPro. Paid tiers have no locked state, so a stale 'locked' reads as Inactive — the same rule the row applies to its own styling, run once and passed in, not recomputed here from raw data."
      project={project({ activity_status: 'locked' })}
      isPro
    />
  ),
};

export const AutoBuildConfigured: Story = {
  render: () => (
    <Case
      caption="Auto-build is configured for this project. This reports a saved preference, not a running watcher — nothing here claims a file watcher is armed."
      project={project({ auto_rebuild_enabled: true })}
    />
  ),
};

export const Boosted: Story = {
  render: () => (
    <Case
      caption="Boost — extra worker threads for this project."
      project={project({ priority_level: 'boost' })}
    />
  ),
};

export const Exclusive: Story = {
  render: () => (
    <Case
      caption="Exclusive — soft-holds the other projects. Singular: taking it clears whoever held it."
      project={project({ priority_level: 'exclusive' })}
    />
  ),
};

export const QueuedBehindExclusive: Story = {
  render: () => (
    <Case
      caption="Another project holds exclusive, so this one is queued behind it. The label deliberately avoids the word 'priority': this project has none of its own, and the mark is about somebody else's."
      project={project()}
      deprioritized
    />
  ),
};

export const StatusKnown: Story = {
  render: () => (
    <Case
      caption="A build status has been measured for this project, so the build dot is drawn, separated from the activity dot by a hairline."
      project={project({ status: 'fresh', status_known: true })}
    />
  ),
};

export const StatusUnknown: Story = {
  render: () => (
    <Case
      caption="Nothing has ever measured this project. No build mark at all — which is honest — rather than a 'Pending' that would mean 'we did not look'."
      project={project({ status: 'pending', status_known: false })}
    />
  ),
};

export const BuildingUnselected: Story = {
  render: () => (
    <Case
      caption="Building, on a row that is not the selected one. This state comes from a live per-project set rather than from the polled status of whichever project is open, so it stays truthful after the user switches away — and that is the one signal the row was asked to keep."
      project={project({ status: 'building', status_known: true })}
    />
  ),
};

export const FreshProject: Story = {
  render: () => (
    <Case
      caption="A project added ten seconds ago: no index, no pipeline history, no snapshot. Active, nothing configured, no priority, and no build mark until something has been measured. This records the cold start; it does not decide it."
      project={project({
        id: 'p-new',
        name: 'just-added',
        path: '/Users/dev/just-added',
        status: 'pending',
        status_known: false,
      })}
    />
  ),
};

export const CollapsedRail: Story = {
  render: () => (
    <div className="w-[26rem]">
      <p className="mb-2 text-xs text-text-muted">
        The 64px rail. The strip wraps instead of overflowing, and the hairline between the two dot
        groups is dropped — a horizontal rule points the wrong way inside a wrapped stack. Both
        specimens below are the worst case for width: four marks.
      </p>
      <div className="flex gap-4">
        {[
          {
            key: 'holder',
            monogram: 'PR',
            p: project({
              auto_rebuild_enabled: true,
              priority_level: 'exclusive',
              status: 'building',
              status_known: true,
            }),
            deprioritized: false,
          },
          {
            key: 'queued',
            monogram: 'WE',
            p: project({
              id: 'p2',
              name: 'website',
              auto_rebuild_enabled: true,
              status: 'stale',
              status_known: true,
            }),
            deprioritized: true,
          },
        ].map((row) => (
          <div key={row.key} className="w-16 overflow-hidden rounded border border-border bg-surface">
            <div className="flex flex-col items-center gap-1 px-1 py-2">
              <span className="text-[11px] font-medium uppercase tracking-wide text-text-muted">
                {row.monogram}
              </span>
              <ProjectRowIndicators
                project={row.p}
                isPro={false}
                deprioritized={row.deprioritized}
                collapsed
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  ),
};

export const Vocabulary: Story = {
  render: () => (
    <div className="flex flex-col gap-5">
      <Case caption="Active" project={project()} />
      <Case caption="Inactive" project={project({ activity_status: 'inactive' })} />
      <Case caption="Locked (Free)" project={project({ activity_status: 'locked' })} />
      <Case caption="Auto-build configured" project={project({ auto_rebuild_enabled: true })} />
      <Case caption="Boost" project={project({ priority_level: 'boost' })} />
      <Case caption="Exclusive" project={project({ priority_level: 'exclusive' })} />
      <Case caption="Queued behind the exclusive holder" project={project()} deprioritized />
      <Case caption="Measured: fresh" project={project({ status: 'fresh', status_known: true })} />
      <Case caption="Measured: stale" project={project({ status: 'stale', status_known: true })} />
      <Case
        caption="Measured: building"
        project={project({ status: 'building', status_known: true })}
      />
      <Case caption="Measured: error" project={project({ status: 'error', status_known: true })} />
      <Case caption="Never measured" project={project()} />
      <Case
        caption="Everything at once"
        project={project({
          activity_status: 'active',
          priority_level: 'exclusive',
          auto_rebuild_enabled: true,
          status: 'stale',
          status_known: true,
        })}
      />
    </div>
  ),
};
```

Four things in there are load-bearing, not style:

- **The `GROUNDS` class strings are literal** — `'bg-surface'`, `'bg-surface-raised'`,
  `'bg-background'` appear whole in the source, so Tailwind's content scanner
  (`packages/ui/tailwind.config.js:4-8` globs `./src/**/*.{js,ts,jsx,tsx}`)
  extracts all three. Interpolating a fragment (`` `bg-${x}` ``) would compile to
  nothing and the whole point of the file would be lost silently.
- **`CollapsedRail`'s worst case is four marks, not five.** The queued glyph fires
  only when the row's own priority level is `none`, so exclusive-plus-queued
  cannot occur; the two widest reachable combinations are activity + auto-build +
  exclusive + status, and activity + auto-build + queued + status. Both are drawn.
- **The monogram beside the rail strip is inert text**, not a copy of
  `ProjectList`'s monogram `<button>`. This story specifies the *strip*; importing
  the row would make it fail whenever the row changes.
- **No `title` attribute anywhere on an indicator.** Task 3 dropped it from the
  status dot and Task 4 from the icons: the elements are not focusable, so a
  tooltip is mouse-only and duplicates the accessible name `aria-label` supplies.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1, unchanged: `exit=0`, no output. A `TS2322` or `TS2741`
here is contract drift against Step 0, not a story bug.

---

- [ ] **Step 2: `ProjectOperationsPanel.stories.tsx` — the shell and its contents**

Create `packages/ui/src/stories/navigation/ProjectOperationsPanel.stories.tsx`.

```tsx
import type { ReactNode } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import { screen, userEvent } from '@storybook/testing-library';
import { ProjectOperationsPanel } from '../../components/navigation/ProjectOperationsPanel';
import { ProjectOperationsSections } from '../../components/navigation/ProjectOperationsPanel.sections';
import type { ProjectSummary } from '../../types';

/**
 * The active half of the two-panel left edge: every control the project row gave
 * up, with a name on it instead of a glyph.
 *
 * It is non-modal and it does not dismiss on an outside click — it reports live
 * state, so the canvas behind it has to stay usable while a run is watched. The
 * close button, Escape, and the row's own trigger are the ways out, and Escape
 * belongs to the topmost surface: while a confirmation dialog is up the panel
 * ignores the key and lets the dialog have it.
 *
 * The shell declares only what it reads — whether it is open, which project it
 * names, and how to close. Every operation arrives through children.
 */
const meta: Meta<typeof ProjectOperationsPanel> = {
  title: 'Dashboard/Project/ProjectOperationsPanel',
  component: ProjectOperationsPanel,
  tags: ['autodocs'],
};

export default meta;
type Story = StoryObj<typeof ProjectOperationsPanel>;

const noop = () => {};

const demo: ProjectSummary = {
  id: 'p1',
  name: 'prep',
  path: '/Users/dev/prep',
  mode: 'standalone',
  status: 'fresh',
  activity_status: 'active',
  priority_level: 'none',
  auto_rebuild_enabled: true,
  status_known: true,
};

/**
 * The panel positions itself against its nearest positioned ancestor, which in
 * the app is the shell's content region. A story needs an equivalent — a
 * `relative` box with a real height — or the panel has nothing to pin to.
 */
function Host({ children }: { children: ReactNode }) {
  return (
    <div className="relative h-[42rem] w-[52rem] overflow-hidden rounded border border-border bg-background">
      <div className="p-6 text-sm text-text-muted">
        Canvas. Clicking here does not dismiss the panel — that is deliberate.
      </div>
      {children}
    </div>
  );
}

function Sections({
  project,
  isPro = false,
  onLaunchArcheologyPreflight,
}: {
  project: ProjectSummary;
  isPro?: boolean;
  onLaunchArcheologyPreflight?: () => void;
}) {
  return (
    <ProjectOperationsSections
      project={project}
      isPro={isPro}
      onSetActive={noop}
      onSetPriority={noop}
      onArchive={noop}
      onUnarchive={noop}
      onDelete={noop}
      onLaunchArcheologyPreflight={onLaunchArcheologyPreflight}
    />
  );
}

export const Open: Story = {
  render: () => (
    <Host>
      <ProjectOperationsPanel open project={demo} onClose={noop}>
        <Sections project={demo} />
      </ProjectOperationsPanel>
    </Host>
  ),
};

export const Closed: Story = {
  parameters: {
    docs: {
      description: {
        story:
          'Closed renders nothing at all — no hidden DOM, no Escape listener, and no mounted controls holding state. The trigger lives on the project row and drives `open`.',
      },
    },
  },
  render: () => (
    <Host>
      <ProjectOperationsPanel open={false} project={demo} onClose={noop}>
        <Sections project={demo} />
      </ProjectOperationsPanel>
    </Host>
  ),
};

export const LockedProject: Story = {
  parameters: {
    docs: {
      description: {
        story:
          'An archived project on the Free tier. It can never be the selected row, so this is the only place its lifecycle controls exist. Active is disabled with the reason attached to the control, not merely printed beside it; the way back is Unarchive, which replaces Archive while the project is locked.',
      },
    },
  },
  render: () => {
    const locked: ProjectSummary = {
      ...demo,
      activity_status: 'locked',
      status: 'pending',
      status_known: false,
    };
    return (
      <Host>
        <ProjectOperationsPanel open project={locked} onClose={noop}>
          <Sections project={locked} />
        </ProjectOperationsPanel>
      </Host>
    );
  },
};

export const ProProject: Story = {
  parameters: {
    docs: {
      description: {
        story:
          'On a paid tier the lifecycle changes in three places: Archive is not offered at all, because nothing else would bring the project back; deleting does not purge the index from disk, and the confirmation copy says so; and Active is freely toggleable instead of pinned on by the single-active-slot rule.',
      },
    },
  },
  render: () => (
    <Host>
      <ProjectOperationsPanel open project={demo} onClose={noop}>
        <Sections project={demo} isPro />
      </ProjectOperationsPanel>
    </Host>
  ),
};

export const DeleteConfirmation: Story = {
  parameters: {
    docs: {
      description: {
        story:
          'Delete is gated behind a typed confirmation. Open this story in the Canvas tab: the play function clicks Delete and types the project name, and the confirm button stays disabled until the typed text matches exactly. Play functions do not run on this docs page, so the panel below is shown un-actioned.',
      },
    },
  },
  render: () => (
    <Host>
      <ProjectOperationsPanel open project={demo} onClose={noop}>
        <Sections project={demo} />
      </ProjectOperationsPanel>
    </Host>
  ),
  play: async () => {
    await userEvent.click(await screen.findByRole('button', { name: /^delete/i }));
    await userEvent.type(
      await screen.findByLabelText(/type the project name to confirm/i),
      demo.name,
    );
  },
};

export const WithArcheology: Story = {
  parameters: {
    docs: {
      description: {
        story:
          'The reverse-engineering section appears only when a launcher is supplied, so a consumer with no API client gets no dead button. It names no endpoint, no tier and no estimate — those belong to the pre-flight, which can refuse three separate ways, and a stale copy here would misreport all three.',
      },
    },
  },
  render: () => (
    <Host>
      <ProjectOperationsPanel open project={demo} onClose={noop}>
        <Sections project={demo} onLaunchArcheologyPreflight={noop} />
      </ProjectOperationsPanel>
    </Host>
  ),
};

export const TwoInstances: Story = {
  parameters: {
    docs: {
      description: {
        story:
          'Two instances in one document — the condition an autodocs page creates for free. Click the right-hand "Active" label: it must toggle the right-hand checkbox, and arrowing through the right-hand priority radios must not reach the left-hand ones. Every id a label resolves, and the radio group name, are instance-scoped for exactly this reason.',
      },
    },
  },
  render: () => {
    const other: ProjectSummary = {
      ...demo,
      id: 'p2',
      name: 'website',
      path: '/Users/dev/website',
      activity_status: 'inactive',
      priority_level: 'boost',
      auto_rebuild_enabled: false,
      status: 'stale',
    };
    return (
      <div className="flex gap-4">
        <div className="w-[22rem] rounded border border-border bg-surface">
          <Sections project={demo} />
        </div>
        <div className="w-[22rem] rounded border border-border bg-surface">
          <Sections project={other} />
        </div>
      </div>
    );
  },
};
```

Notes for whoever executes this, so none of it is rediscovered:

- **`screen`, not `within(canvasElement)`**, in the play function: `ConfirmDialog`
  portals to `document.body`, which is outside `canvasElement`.
- **`/^delete/i` is unambiguous at the moment it runs.** The panel's buttons are
  *Close project operations*, *Archive project*, and *Delete & purge index…*; only
  the last starts with "Delete". The dialog's own *Delete* button does not exist
  until after this click.
- **No assertions in the play function.** Neither `@storybook/test` nor
  `@storybook/jest` is installed (`package.json:55-85`), so
  `@storybook/testing-library@0.2.2` gives interactions and nothing else. The
  disabled-confirm state is checked by eye in Step 9.
- **`@storybook/addon-interactions` is already registered** (`.storybook/main.ts:53`),
  so the play steps show in the Interactions panel with no config change.
- **Neither of these titles goes into `STORY_PANELS`** (`.storybook/preview.tsx:32-63`).
  That map wraps a story in `PanelChrome`, the modular-grid panel header; neither
  of these is a grid panel. Both titles fall through `pickLayout`
  (`preview.tsx:112-113`) to the `centered` wrapper, which is what the fixed-size
  `Host` wants.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1, unchanged: `exit=0`, no output.

---

- [ ] **Step 3: `ProjectList.stories.tsx` — the inverted row, the trigger, the rail, and the locked treatment**

Create `packages/ui/src/stories/navigation/ProjectList.stories.tsx`.

**This meta declares no `component` and no `autodocs` tag, and that is deliberate.**
Storybook's default prop-doc extractor is `react-docgen-typescript`
(`@storybook/core-server/dist/presets/common-preset.js` sets
`reactDocgen: "react-docgen-typescript"`), and it renders each prop's JSDoc in the
**Controls panel** — which `.storybook/main.ts:18-21` names as a leak surface "even
with autodocs disabled". Two of `ProjectListProps`' descriptions currently carry
internal prose that would render there verbatim: `operationsProjectId`'s doc cites
`contract §8` and a line range, and `collapsed`'s cites `Sidebar.tsx:86`. Those two
strings belong to frozen Tasks 9 and 10 and this task does not re-edit them
(contract §3); omitting `component` means no argTypes are inferred, so no
description column is generated and nothing leaks. Step 7 records the prose fix as
a TODO row and Step 8 proves the absence.

```tsx
import type { ReactNode } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { ProjectList } from '../../components/navigation/ProjectList';
import type { ProjectSummary } from '../../types';

/**
 * The project row after the inversion: it reports, and it selects. Every control
 * it used to carry — delete, archive, the active toggle, the priority star — now
 * lives in the operations panel, reached from the one trigger on the right.
 *
 * The meta deliberately declares no `component`, so no generated prop table is
 * attached to this page. The props are documented on the component itself.
 */
const meta: Meta = {
  title: 'Dashboard/Project/ProjectList',
};

export default meta;
type Story = StoryObj;

const projects: ProjectSummary[] = [
  {
    id: 'p1',
    name: 'prep',
    path: '/Users/dev/prep',
    mode: 'standalone',
    status: 'fresh',
    activity_status: 'active',
    priority_level: 'exclusive',
    auto_rebuild_enabled: true,
    status_known: true,
  },
  {
    id: 'p2',
    name: 'website',
    path: '/Users/dev/website',
    mode: 'standalone',
    status: 'building',
    activity_status: 'active',
    priority_level: 'none',
    auto_rebuild_enabled: false,
    status_known: true,
  },
  {
    id: 'p3',
    name: 'api-server',
    path: '/Users/dev/api-server',
    mode: 'standalone',
    status: 'pending',
    activity_status: 'inactive',
    priority_level: 'none',
    auto_rebuild_enabled: false,
    status_known: false,
  },
  {
    id: 'p4',
    name: 'old-prototype',
    path: '/Users/dev/old-prototype',
    mode: 'standalone',
    status: 'stale',
    activity_status: 'locked',
    priority_level: 'none',
    auto_rebuild_enabled: false,
    status_known: false,
  },
];

const noop = () => {};

/** The sidebar's default width (280px) and a real height, so `h-full` resolves. */
function Frame({ children, collapsed = false }: { children: ReactNode; collapsed?: boolean }) {
  return (
    <div
      className={`${collapsed ? 'w-16' : 'w-[17.5rem]'} h-[28rem] overflow-hidden rounded border border-border`}
    >
      {children}
    </div>
  );
}

/**
 * Light and dark on one screen.
 *
 * The token sheet declares light values on `:root` and dark values under a
 * `.dark` ancestor, and there is no selector that restores the light values
 * inside a dark document. So a subtree can be forced dark but not forced light:
 * the left half follows the Mode toolbar and the right half is always dark. Set
 * Mode to Light and the two halves are the pair.
 */
function ThemePair({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-6">
      <div>
        <p className="mb-2 text-xs text-text-muted">Mode toolbar — set it to Light</p>
        {children}
      </div>
      <div className="dark rounded bg-background p-3">
        <p className="mb-2 text-xs text-text-muted">Always dark</p>
        {children}
      </div>
    </div>
  );
}

export const Default: Story = {
  render: () => (
    <Frame>
      <ProjectList
        projects={projects}
        selectedProjectId="p1"
        onProjectSelect={noop}
        onAddProject={noop}
        onUnarchiveProject={noop}
        exclusiveProjectId="p1"
        onToggleOperations={noop}
      />
    </Frame>
  ),
};

/**
 * The trigger is calm: hidden until the row is hovered or focused, and permanent
 * on the selected row, on the row whose panel is open, and on locked rows — which
 * can never be selected and would otherwise have no reachable controls at all.
 */
export const OperationsTrigger: Story = {
  render: () => {
    const [opsProjectId, setOpsProjectId] = useState<string | null>('p2');
    return (
      <Frame>
        <ProjectList
          projects={projects}
          selectedProjectId="p1"
          onProjectSelect={noop}
          onAddProject={noop}
          onUnarchiveProject={noop}
          exclusiveProjectId="p1"
          onToggleOperations={(id) => setOpsProjectId((cur) => (cur === id ? null : id))}
          operationsProjectId={opsProjectId}
        />
      </Frame>
    );
  },
};

/**
 * The locked row, in both themes. Its ground is the app background rather than
 * the list's surface, because in dark mode the muted token is byte-identical to
 * the surface token and painted nothing at all. The left rail goes grey, the
 * content dims, and exactly one padlock is shown — the strip's.
 */
export const LockedRow: Story = {
  render: () => (
    <ThemePair>
      <Frame>
        <ProjectList
          projects={projects}
          selectedProjectId="p1"
          onProjectSelect={noop}
          onAddProject={noop}
          onUnarchiveProject={noop}
          onToggleOperations={noop}
        />
      </Frame>
    </ThemePair>
  ),
};

/**
 * The 64px rail. A collapsed sidebar still has to be able to switch projects, so
 * the rows stay and the sidebar chrome goes: a monogram carrying the full name as
 * its accessible name and its tooltip, the wrapped indicator strip, the trigger,
 * and an icon-only Add Project.
 */
export const CollapsedRail: Story = {
  render: () => (
    <ThemePair>
      <Frame collapsed>
        <ProjectList
          projects={projects}
          selectedProjectId="p1"
          onProjectSelect={noop}
          onAddProject={noop}
          onUnarchiveProject={noop}
          exclusiveProjectId="p1"
          collapsed
          onToggleOperations={noop}
        />
      </Frame>
    </ThemePair>
  ),
};

export const Empty: Story = {
  render: () => (
    <div className="flex gap-6">
      <div>
        <p className="mb-2 text-xs text-text-muted">Expanded</p>
        <Frame>
          <ProjectList projects={[]} onProjectSelect={noop} onAddProject={noop} />
        </Frame>
      </div>
      <div>
        <p className="mb-2 text-xs text-text-muted">Rail — the sentence does not fit, so it is announced rather than printed</p>
        <Frame collapsed>
          <ProjectList projects={[]} collapsed onProjectSelect={noop} onAddProject={noop} />
        </Frame>
      </div>
    </div>
  ),
};
```

Three notes:

- **`ThemePair` renders `children` twice.** React elements are immutable
  descriptors, so the same element may be rendered in two places; each copy gets
  its own `ProjectList` instance and its own state. This is what makes a
  side-by-side possible without duplicating the JSX.
- **`useState` is imported and used** (in `OperationsTrigger`).
  `noUnusedLocals` would reject it otherwise, which is the one way this file can
  fail `tsc`.
- **`exclusiveProjectId="p1"`** is what makes rows p2-p4 show the queued glyph;
  p1 holds exclusive and shows the glowing star instead. The list derives
  `deprioritized` per row and hands it to the strip — it renders no queued mark of
  its own.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1, unchanged: `exit=0`, no output.

---

- [ ] **Step 4: `AppShell.stories.tsx` — the overlay slot, and a rail that is not a placeholder**

`packages/ui/src/stories/navigation/AppShell.stories.tsx` is 109 lines and carries
`tags: ['autodocs']` (`:12`), so from the moment Task 5 landed, the generated
ArgTypes table advertises `overlay` with no example of what it does. The one thing
about the slot that is easy to get wrong is its vertical extent relative to `tabs`,
so the story has to show both.

**(a) Give the fixture the fields the row now reads.** Replace `:21-25`:

```tsx
const mockProjects: ProjectSummary[] = [
  { id: '1', name: 'prep', path: '/Users/dev/prep', mode: 'standalone', status: 'fresh', chunk_count: 1234 },
  { id: '2', name: 'website', path: '/Users/dev/website', mode: 'standalone', status: 'stale' },
  { id: '3', name: 'api-server', path: '/Users/dev/api', mode: 'standalone', status: 'building' },
];
```

with:

```tsx
const mockProjects: ProjectSummary[] = [
  {
    id: '1',
    name: 'prep',
    path: '/Users/dev/prep',
    mode: 'standalone',
    status: 'fresh',
    chunk_count: 1234,
    activity_status: 'active',
    priority_level: 'boost',
    auto_rebuild_enabled: true,
    status_known: true,
  },
  {
    id: '2',
    name: 'website',
    path: '/Users/dev/website',
    mode: 'standalone',
    status: 'stale',
    activity_status: 'active',
    priority_level: 'none',
    status_known: true,
  },
  {
    id: '3',
    name: 'api-server',
    path: '/Users/dev/api',
    mode: 'standalone',
    status: 'building',
    activity_status: 'inactive',
    priority_level: 'none',
    status_known: true,
  },
];
```

Every added field is optional on `ProjectSummary`, so this is additive and cannot
break `Default` or `EmptyProjects`. Without `status_known` the rows in this shell
would report no build state at all — the fixture would be showing a `status` the
component is correctly refusing to trust.

**(b) Make `CollapsedSidebar` render the real rail.** Replace `:90-94`:

```tsx
      sidebar={
        <Sidebar collapsed onCollapseToggle={() => {}}>
          <div className="p-2 text-center text-gray-400">...</div>
        </Sidebar>
      }
```

with:

```tsx
      sidebar={
        <Sidebar collapsed onCollapseToggle={() => {}}>
          <ProjectList
            projects={mockProjects}
            selectedProjectId="1"
            collapsed
            onProjectSelect={() => {}}
            onAddProject={() => {}}
            onToggleOperations={() => {}}
          />
        </Sidebar>
      }
```

`ProjectList` is already imported (`:4`) and `mockProjects` already declared, so
this adds no import and orphans none. It also removes the file's one raw-palette
class (`text-gray-400`), which contract §10's rule forbids and which nothing else
in this file uses.

**(c) Append `WithOverlay`** after `CollapsedSidebar`, which ends the file at
`:109`:

```tsx
export const WithOverlay: Story = {
  parameters: {
    docs: {
      description: {
        story:
          'The overlay renders as a sibling of the main content, inside the content region below the tab strip. An `absolute inset-y-0 left-0` child therefore starts at the sidebar’s right edge at any sidebar width — the sidebar is user-resizable 240–480px with its width in React state, so no static CSS offset could track it — and it stops short of the tabs, which stay visible and clickable. Drag the sidebar’s resize handle to both extremes: the overlay’s left edge must stay flush against it, and the tab strip must never be covered.',
      },
    },
  },
  render: () => (
    <AppShell
      sidebar={
        <Sidebar>
          <ProjectList
            projects={mockProjects}
            selectedProjectId="1"
            onProjectSelect={() => {}}
            onAddProject={() => {}}
            onToggleOperations={() => {}}
            operationsProjectId="1"
          />
        </Sidebar>
      }
      tabs={
        <ProjectTabs
          tabs={mockTabs}
          activeTabId="1"
          onTabSelect={() => {}}
          onTabClose={() => {}}
        />
      }
      overlay={
        <aside className="absolute inset-y-0 left-0 z-[45] w-[22rem] max-w-full border-r border-border bg-surface p-4 shadow-xl">
          <p className="text-sm font-semibold text-text">Overlay slot</p>
          <p className="mt-2 text-xs text-text-muted">
            Anchored to the content region, not to a pixel offset. The tab strip above stays
            reachable, and the canvas does not reflow when this opens — the overlay is out of flow.
          </p>
        </aside>
      }
    >
      <div className="p-4">
        <h1 className="text-2xl font-bold">Main Content Area</h1>
        <p className="mt-2 text-text-muted">
          Still scrollable and still clickable while the overlay is up. The panel is
          complementary, not modal.
        </p>
      </div>
    </AppShell>
  ),
};
```

A plain `<aside>` stands in for the real panel on purpose, and it carries Task 6's
exact positioning classes (`absolute inset-y-0 left-0 z-[45] w-[22rem] max-w-full`)
so the story *is* the spec for the slot. Importing `ProjectOperationsPanel` here
would make the `AppShell` layout spec fail whenever the panel's own contract
changed — the two things this file documents are the slot's anchor and its
vertical extent, neither of which belongs to the panel.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui
grep -c 'text-gray-400' src/stories/navigation/AppShell.stories.tsx; echo "grayclasses=$?"
npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected: `0` then `grayclasses=1` (grep's no-match exit), and `exit=0` with no
output.

---

- [ ] **Step 5: `StatusBadge.stories.tsx` — put the dot tone map on one screen**

`statusConfig` is built for tinted pills: the colour lives in the text, the fill is
a 10% alpha, and `pending`, `cancelled` and `disabled` all share
`bg-surface-raised` — which is the selected project row's own ground. As a
wordless 8px circle that is near-invisible on exactly the row that matters and
indistinguishable between three of the eight states, so Task 3 gave the dot its own
solid-fill map with a non-colour axis (filled disc / 2px ring / pulse). That map
has to be reviewable in one place, beside the pills it does not share, on both row
grounds and in both themes.

**(a) Extend `argTypes`.** Replace `:9-13`:

```tsx
    status: {
      control: 'select',
      options: ['fresh', 'stale', 'building', 'pending', 'error', 'disabled'],
      description: 'Current status state',
    },
```

with:

```tsx
    status: {
      control: 'select',
      options: ['fresh', 'stale', 'building', 'pending', 'paused', 'cancelled', 'error', 'disabled'],
      description: 'Current status state',
    },
    variant: {
      control: 'inline-radio',
      options: ['badge', 'dot'],
      description: 'Labelled pill, or a wordless dot for dense rows',
    },
```

`paused` and `cancelled` have been in `StatusState` (`src/types.ts:9-18`) all along
and were missing from the control; the dot variant is what made their omission
matter, because a dot the reviewer cannot select is a dot nobody checks.

**(b) Add the state-union import** beside the existing imports at the top:

```tsx
import type { StatusState } from '../../types';
```

**(c) Append `AllDots`** after `AllStates`, which ends the file at `:90`:

```tsx
const ALL_STATES: StatusState[] = [
  'fresh',
  'stale',
  'building',
  'pending',
  'paused',
  'cancelled',
  'error',
  'disabled',
];

/**
 * Every state as a dot, beside its pill, on both row grounds.
 *
 * The dot carries no label, so a tone that reads only because the word is there
 * does not survive here — and `bg-surface-raised` is the selected project row's
 * own background. Three states also share a neutral pill tone, so the dots for
 * pending, cancelled and disabled have to be told apart by shape, not colour:
 * a hollow ring, a filled disc, and a dimmed ring. Flip the Mode toolbar; both
 * themes have to pass.
 */
export const AllDots: Story = {
  render: () => (
    <div className="flex flex-col gap-3">
      {ALL_STATES.map((status) => (
        <div key={status} className="flex items-center gap-4">
          <span className="w-20 text-xs text-text-muted">{status}</span>
          <span className="flex w-44 items-center gap-3 rounded border border-border bg-surface px-3 py-2">
            <StatusBadge status={status} variant="dot" />
            <StatusBadge status={status} />
          </span>
          <span className="flex w-44 items-center gap-3 rounded border border-border bg-surface-raised px-3 py-2">
            <StatusBadge status={status} variant="dot" />
            <StatusBadge status={status} />
          </span>
        </div>
      ))}
    </div>
  ),
};
```

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected — contract §1, unchanged: `exit=0`, no output. A `TS2322` on
`variant="dot"` means Task 3 did not land.

---

- [ ] **Step 6: `FullDashboard.stories.tsx` — the composition catches up**

This is the reference composition, and after Task 9 it renders a sidebar that
unmounts its own project list when collapsed, a row with no operations trigger, and
a shell with no overlay. Task 10's hand-off #2 assigns the first; the other two
follow from the same commit, because a trigger with nowhere to open is not worth
rendering.

Task 9 left this file at **1481 lines** with `setProjects` removed and the comment
"the operations panel owns every write". This step is that panel. Line numbers
below are **post-Task-9**; each edit also gives an anchor string, and the anchors
are what to match on.

**(a) Two imports.** Replace `:22-23`:

```tsx
import { AppShell, Sidebar, ProjectList, SidebarAIGateway, SidebarPipelineQueue } from '../../components/navigation/index';
import type { ProjectSummary, LLMSlotsStatus } from '../../types';
```

with:

```tsx
import { AppShell, Sidebar, ProjectList, SidebarAIGateway, SidebarPipelineQueue, ProjectOperationsPanel, ProjectOperationsSections } from '../../components/navigation/index';
import type { ProjectSummary, PriorityLevel, LLMSlotsStatus } from '../../types';
```

**(b) Let the demo project report what the row now reads.** In
`initialMockProject` (`:555-565`), replace the last two members:

```tsx
  activity_status: 'active',
  priority_level: 'none',
};
```

with:

```tsx
  activity_status: 'active',
  priority_level: 'none',
  auto_rebuild_enabled: true,
  status_known: true,
};
```

**(c) Restore the writes, and hold the panel's own id.** Replace `:1022-1024`:

```tsx
    // Single demo project. The row carries no controls any more, so nothing
    // here mutates it — the operations panel owns every write.
    const [projects] = useState<ProjectSummary[]>([initialMockProject]);
```

with:

```tsx
    // Single demo project. The row carries no controls any more — every write
    // below is dispatched from the operations panel, which is the point of the
    // inversion this composition is here to show.
    const [projects, setProjects] = useState<ProjectSummary[]>([initialMockProject]);

    // The panel binds to its own id, never to the selected project: a locked row
    // can never become the selected row, and it is the row that most needs
    // lifecycle controls.
    const [opsProjectId, setOpsProjectId] = useState<string | null>(null);
    const handleSetActive = useCallback((active: boolean) => {
      setProjects((prev) => prev.map((p) =>
        p.id === opsProjectId ? { ...p, activity_status: active ? 'active' : 'inactive' } : p
      ));
    }, [opsProjectId]);
    const handleSetPriority = useCallback((level: PriorityLevel) => {
      setProjects((prev) => prev.map((p) =>
        p.id === opsProjectId ? { ...p, priority_level: level } : p
      ));
    }, [opsProjectId]);
    const handleDelete = useCallback(() => {
      setProjects((prev) => prev.filter((p) => p.id !== opsProjectId));
      setOpsProjectId(null);
    }, [opsProjectId]);
```

`useState` and `useCallback` are both already imported (`:2`) and both keep other
readers. `handleDelete` takes no parameter although `onDelete(purge: boolean)`
declares one — a function of lower arity is assignable, and a declared-but-unread
parameter would be a `noUnusedParameters` failure.

**(d) The shell.** Replace `:1401-1429` — from `return (` through the `>` that
closes the `<AppShell` opening tag — anchored on `{!sidebarCollapsed && (`:

```tsx
    return (
      <AppShell
        sidebar={
          <Sidebar
            collapsed={sidebarCollapsed}
            onCollapseToggle={() => setSidebarCollapsed((c) => !c)}
            footer={sidebarCollapsed ? (
              <SidebarAIGateway slotsStatus={mockLLMSlots} collapsed onOpenDetails={noop} />
            ) : undefined}
          >
            {!sidebarCollapsed && (
              <ProjectList
                projects={projects}
                selectedProjectId="demo-project"
                onProjectSelect={noop}
                onAddProject={noop}
                onUnarchiveProject={noop}
                isPro={true}
                beforeActions={
                  <>
                    <SidebarPipelineQueue baseUrl={DEMO_DAEMON_URL} />
                    <SidebarAIGateway slotsStatus={mockLLMSlots} onOpenDetails={noop} />
                  </>
                }
              />
            )}
          </Sidebar>
        }
      >
```

with:

```tsx
    const opsProject = projects.find((p) => p.id === opsProjectId) ?? null;

    return (
      <AppShell
        sidebar={
          <Sidebar
            collapsed={sidebarCollapsed}
            onCollapseToggle={() => setSidebarCollapsed((c) => !c)}
            footer={sidebarCollapsed ? (
              <SidebarAIGateway slotsStatus={mockLLMSlots} collapsed onOpenDetails={noop} />
            ) : undefined}
          >
            {/* The list is no longer unmounted when the sidebar collapses — a
                collapsed sidebar still has to be able to switch projects. It
                renders its 64px rail instead, and the sidebar chrome it hosts is
                gated on the same flag at both ends. */}
            <ProjectList
              projects={projects}
              selectedProjectId="demo-project"
              onProjectSelect={noop}
              onAddProject={noop}
              onUnarchiveProject={noop}
              isPro={true}
              collapsed={sidebarCollapsed}
              onToggleOperations={(id) => setOpsProjectId((cur) => (cur === id ? null : id))}
              operationsProjectId={opsProjectId}
              beforeActions={sidebarCollapsed ? undefined : (
                <>
                  <SidebarPipelineQueue baseUrl={DEMO_DAEMON_URL} />
                  <SidebarAIGateway slotsStatus={mockLLMSlots} onOpenDetails={noop} />
                </>
              )}
            />
          </Sidebar>
        }
        overlay={
          opsProject ? (
            <ProjectOperationsPanel
              open
              project={opsProject}
              onClose={() => setOpsProjectId(null)}
            >
              <ProjectOperationsSections
                project={opsProject}
                isPro
                onSetActive={handleSetActive}
                onSetPriority={handleSetPriority}
                onArchive={noop}
                onUnarchive={noop}
                onDelete={handleDelete}
              />
            </ProjectOperationsPanel>
          ) : null
        }
      >
```

`opsProject` is derived immediately before `return`, after every hook, so no
`useCallback` dependency array can reach it before its declaration. The panel is
gated on `opsProject` rather than rendered always-mounted with `open={false}`,
because `project` is required and a deleted project has none — this is the same
shape the dashboard uses.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui
grep -c '{!sidebarCollapsed && (' src/stories/dashboard/FullDashboard.stories.tsx; echo "wrapper=$?"
npx tsc --noEmit -p tsconfig.json; echo "exit=$?"
```

Expected: `0` then `wrapper=1` (the wrapper is gone), and `exit=0` with no output.
If `tsc` reports `TS6133 … 'setProjects' is declared but its value is never read`,
edit (c) was applied by halves; if it reports `TS2322 … 'overlay' does not exist on
type`, Task 5 did not land.

---

- [ ] **Step 7: Gate the public surface**

`.storybook/main.ts:10-23` splits the bundle: `internalStoryFilter` (`:22-23`)
names every story excluded when `STORYBOOK_PUBLIC=true`, and its stated second
criterion (`:18-21`) is "Mock data or component JSDoc contains internal roadmap /
debt / phase content that would render on screen or surface in the Controls panel
**even with autodocs disabled**". `resolveStories()` (`:40-45`) walks all of `src`,
so the three new files are in the public bundle by default.

**They belong there.** A project row and its operations panel are core product
surface, not admin diagnostics. So the obligation is the other half: nothing
internal may sit anywhere the Controls panel renders. Storybook's default extractor
is `react-docgen-typescript` (`@storybook/core-server/dist/presets/common-preset.js`:
`reactDocgen: "react-docgen-typescript"`), which resolves a prop's description from
the **TypeScript JSDoc comment** attached to the symbol. A `/** … */` block is
rendered; a `//` comment inside a function body is not part of any symbol's
documentation and is not extracted. The gate therefore scans JSDoc blocks only —
grepping whole files would fire on the `//` reasoning Tasks 4, 6, 7 and 10
deliberately put in function bodies, and would be a false alarm every time.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && python3 - <<'PY'
import re, pathlib

# Every file whose JSDoc can reach a rendered surface: the components a new
# story names as its `component` (their props become the ArgTypes table), plus
# the story files themselves (a story's own JSDoc becomes its docs blurb).
EXPOSED = [
    'src/components/navigation/ProjectRowIndicators.tsx',
    'src/components/navigation/ProjectOperationsPanel.tsx',
    'src/components/navigation/ProjectOperationsPanel.sections.tsx',
    'src/components/navigation/AppShell.tsx',
    'src/components/status/StatusBadge.tsx',
    'src/stories/navigation/ProjectRowIndicators.stories.tsx',
    'src/stories/navigation/ProjectOperationsPanel.stories.tsx',
    'src/stories/navigation/ProjectList.stories.tsx',
    'src/stories/navigation/AppShell.stories.tsx',
    'src/stories/status/StatusBadge.stories.tsx',
]
# Documented exception: ProjectList.tsx's prop JSDoc does leak, and this task is
# forbidden from re-editing it (contract §3). ProjectList.stories.tsx declares no
# `component`, so nothing extracts it. Reported, not gated.
REPORT_ONLY = ['src/components/navigation/ProjectList.tsx']

BAD = re.compile(r'\.(ts|tsx|py|js)\s*:\s*\d+|Phase\s*\d+|\bD-\d+|\bTODO\b|the proposal|got wrong|contract §')

def scan(files):
    hits = []
    for f in files:
        src = pathlib.Path(f).read_text()
        for m in re.finditer(r'/\*\*.*?\*/', src, re.S):
            start = src[:m.start()].count('\n') + 1
            for i, line in enumerate(m.group(0).splitlines()):
                if BAD.search(line):
                    hits.append(f'{f}:{start + i}: {line.strip()}')
    return hits

gated = scan(EXPOSED)
for h in gated:
    print('LEAK', h)
print(f'jsdoc_leaks={len(gated)}')
for h in scan(REPORT_ONLY):
    print('report-only', h)
PY
```

Expected:

```
jsdoc_leaks=0
report-only src/components/navigation/ProjectList.tsx:<n>: * §8): a locked row can never become the selected row on the Free tier
report-only src/components/navigation/ProjectList.tsx:<n>: * (`handleClick`, `:72-82`, returns before `onClick()`), so a
report-only src/components/navigation/ProjectList.tsx:<n>: * The sidebar is collapsed to its 64px rail (`Sidebar.tsx:86` — `w-16`). The
```

**`jsdoc_leaks=0` is the gate.** If it is not zero, rewrite the offending JSDoc
line in the *story file* to state the rule without the citation — the reasoning
belongs in this plan document, not in a shipped prop description — and re-run.
Change comments only; no behaviour, no classes, no props. If the leak is in a
component file, stop: this task edits no component source, and a leak there means
a frozen task shipped one, which is a TODO row (T12-TODO-1), not an edit here.

The `report-only` lines are expected and are the evidence for T12-TODO-1. They are
unreachable today because `ProjectList.stories.tsx` declares no `component`; verify
that in the same breath:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && grep -c 'component:' src/stories/navigation/ProjectList.stories.tsx; echo "component_key=$?"
```

Expected: `0`, then `component_key=1`.

`.storybook/main.ts` is **not** edited. Adding these three names to
`internalStoryFilter` would solve the leak by withholding the product's own
surface, and the filter's criteria do not describe them.

---

- [ ] **Step 8: Verify every gate against the Step 0 recording**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui
npx tsc --noEmit -p tsconfig.json; echo "tsc exit=$?"
npx vitest run 2>&1 | tail -4
```

Expected:

- **`tsc exit=0`, no output** — contract §1's `packages/ui` baseline, unchanged.
  This is the gate that catches everything a Storybook build cannot: a prop that
  drifted, an orphaned import under `noUnusedLocals`, a `ProjectSummary` literal
  missing a required field. `"include": ["src"]` covers `src/stories/**`.
- **Exactly the file and test counts you wrote down in Step 0 — a delta of
  `+0 files / +0 tests` — with zero failures.** This task adds no test and edits no
  component; a changed number means Step 7 edited more than a comment, or a story
  file was written somewhere a test glob picks it up.

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/src/prep/dashboard && npx tsc --noEmit -p tsconfig.json 2>&1 | grep 'error TS' | sort
```

Expected — contract §1's dashboard baseline, **exactly six lines, unchanged**:

```
src/hooks/useEnrichment.ts(110,...): error TS2322: ...
src/hooks/useEnrichment.ts(111,...): error TS2322: ...
src/hooks/useEnrichment.ts(285,...): error TS2322: ...
src/hooks/useEnrichment.ts(286,...): error TS2322: ...
src/hooks/useEnrichment.ts(657,...): error TS2322: ...
src/hooks/useEnrichment.ts(658,...): error TS2322: ...
```

Worth running even though no dashboard file is touched: `tsconfig.json:20-21`
aliases `@prep/ui` to `packages/ui/src/index.ts`, so a story that somehow reached
the barrel would show up here as a seventh line.

Now the story-file count, against Step 0's 96 / 71:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && node -e "
const {readdirSync}=require('fs'); const {join}=require('path');
const STORY=/\.(stories\.(js|jsx|mjs|ts|tsx)|mdx)\$/;
const internal=/(BugReportModal|EnterpriseAdminPanel|ConcurrencyHealth|CapacityHealth|RecentSwarmLogs|ProbeButton|PlanDropdown|SidebarPipelineQueue|RoadmapPanel|AuditPanel|OpportunitiesPanel|GraphEnrichmentPipeline|LogConsole|SwarmActivityPanel|SidebarAIGateway|AIModelsSettings|ProvenanceChip|RebuildDropdown|RebuildingRow|RecoverStagePanel|StageProgressBar|TraceCoveragePanel|GraphStructurePanel|TraceExplorer)\.stories\.[a-z]+\$/;
const walk=(d,r=[])=>{for(const e of readdirSync(d,{withFileTypes:true})){const p=join(d,e.name); e.isDirectory()?walk(p,r):STORY.test(e.name)&&r.push(p);} return r;};
const all=walk('src');
console.log('story files', all.length, '| public', all.filter(p=>!internal.test(p)).length);
"
```

Expected: **`story files 99 | public 74`** — three new files, none excluded.

Then build both bundles, to separate output directories so the public build cannot
overwrite the private one:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui
npx storybook build --quiet -o /tmp/sb-private > /tmp/sb-private.log 2>&1; echo "private exit=$?"
grep -ciE '^(ERR!|Error:)' /tmp/sb-private.log
STORYBOOK_PUBLIC=true npx storybook build --quiet -o /tmp/sb-public > /tmp/sb-public.log 2>&1; echo "public exit=$?"
grep -ciE '^(ERR!|Error:)' /tmp/sb-public.log
```

Expected: `private exit=0` and `public exit=0`, each followed by `0`. Use the
explicit `echo "exit=$?"` rather than piping the build into `tail` — a pipe reports
the exit status of `tail`, so a failed build reads green. Neither build is a
typecheck; `tsc` above already did that job. What these prove is module resolution
and the split.

`storybook build` writes an `index.json` beside the bundle
(`@storybook/core-server/dist/index.js` pushes one `extractStoriesJson` effect for
`stories.json` and a second for `index.json`). Assert the split on it:

```bash
node -e "
for (const [name, dir] of [['private','/tmp/sb-private'],['public','/tmp/sb-public']]) {
  const e = require(dir + '/index.json').entries;
  const ids = Object.values(e).filter(x => x.type === 'story').map(x => x.id);
  const n = (p) => ids.filter(i => i.startsWith(p)).length;
  console.log(name,
    'stories', ids.length,
    '| rowIndicators', n('dashboard-project-projectrowindicators--'),
    '| opsPanel', n('dashboard-project-projectoperationspanel--'),
    '| projectList', n('dashboard-project-projectlist--'),
    '| appShellOverlay', ids.filter(i => i === 'dashboard-layouts-appshell--with-overlay').length,
    '| allDots', ids.filter(i => i === 'dashboard-status-statusbadge--all-dots').length);
}
"
```

Expected — the same five numbers in **both** bundles:

```
private stories <N> | rowIndicators 14 | opsPanel 7 | projectList 5 | appShellOverlay 1 | allDots 1
public  stories <M> | rowIndicators 14 | opsPanel 7 | projectList 5 | appShellOverlay 1 | allDots 1
```

`<N>` and `<M>` differ, and that is correct: the public build drops 25 internal
story files. The `type === 'story'` filter is load-bearing — `tags: ['autodocs']`
also puts one `…--docs` entry per component into `index.json`, and the public build
sets `docs.autodocs: false` (`.storybook/main.ts:60`), so an unfiltered count would
differ between the two bundles for reasons that have nothing to do with the split.
If any of the five is `0` in the public bundle, something added these files to
`internalStoryFilter`: revert it, they are shipping surface.

---

- [ ] **Step 9: Look at the two pages — the part the counts cannot do**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel/packages/ui && npx storybook dev -p 6006
```

Nine checks. Each one is a defect in a *named* task if it fails, so a failure is a
report, not a fix in this commit.

1. **`Dashboard/Project/ProjectRowIndicators → Vocabulary`, in both Mode
   settings.** Every mark is visible on all three grounds, and the `pending`,
   `cancelled` and `disabled` dots are distinguishable from each other and from
   "no mark at all". A dot that disappears on `bg-surface-raised` or on
   `bg-background` is a Task 3 defect.
2. **`… → CollapsedRail`.** Four marks fit inside 64px by wrapping, not by
   overflowing, and no glyph is clipped. A clipped strip is a Task 4 defect
   (`flex-wrap`) or a Task 10 defect (the rail's padding budget).
3. **`Dashboard/Project/ProjectOperationsPanel → TwoInstances`.** Clicking the
   right-hand "Active" label toggles the right-hand checkbox; arrowing through the
   right-hand priority radios never reaches the left-hand group. Either failure is
   a Task 7 defect (`useId` scoping).
4. **`… → DeleteConfirmation`, Canvas tab.** The Interactions panel replays the
   click and the typing, and the confirm button is disabled until the typed name
   matches exactly. Then press **Escape**: the dialog closes and the panel behind
   it stays open. A panel that closes too is a Task 6 defect (contract §8's guard).
5. **`… → Open`, keyboard.** Tab to the trigger in any `ProjectList` story, open
   the panel, and confirm focus lands on the panel heading; close with Escape and
   confirm focus returns to the trigger. Contract §9; a Task 6 defect otherwise.
6. **`… → LockedProject`.** Active is disabled *and* states its reason where a
   screen reader can reach it; Unarchive is present and Archive is not.
7. **`Dashboard/Project/ProjectList → LockedRow` and `→ CollapsedRail`, with Mode
   set to Light.** In both halves the locked row's ground is visibly distinct from
   the rows above it, its left rail is grey rather than the primary accent, and
   there is exactly **one** padlock on the row. Contract §4 and §7; a Task 1 or
   Task 9 defect otherwise.
8. **`Dashboard/Layouts/AppShell → WithOverlay`.** The overlay's left edge sits
   flush against the sidebar; drag the sidebar's resize handle to both extremes and
   it stays flush; the tab strip is never covered and stays clickable. A covered
   tab strip is a Task 5 defect.
9. **The autodocs pages for `ProjectRowIndicators`, `ProjectOperationsPanel`,
   `AppShell` and `StatusBadge`.** No file path, phase number, decision id or
   review commentary anywhere in the description column. `ProjectList` has no
   generated table at all — that is Step 7's arrangement, not a mistake.

---

- [ ] **Step 10: Commit**

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/project-ops-panel
git add packages/ui/src/stories/navigation/ProjectRowIndicators.stories.tsx \
        packages/ui/src/stories/navigation/ProjectOperationsPanel.stories.tsx \
        packages/ui/src/stories/navigation/ProjectList.stories.tsx \
        packages/ui/src/stories/navigation/AppShell.stories.tsx \
        packages/ui/src/stories/status/StatusBadge.stories.tsx \
        packages/ui/src/stories/dashboard/FullDashboard.stories.tsx
git commit -m "docs(ui): Storybook spec for the inverted project row and its operations panel

Per S8, and per the hand-offs from every task in this plan that was forbidden to
write a story of its own.

The indicator stories are the vocabulary spec. Each case is drawn on all three
grounds a row can paint - the list surface, the selected row, and a locked row -
because a mark that resolves to its own background on any one of them is not a
mark, and two of the three grounds only became distinguishable when the locked
row stopped being painted with a token that is byte-identical to the surface it
sits on. They include the cold start: a project added ten seconds ago, showing no
build mark at all, because nothing has measured one yet.

The panel stories cover the shell and its contents together, since neither means
anything alone: closed renders nothing, locked offers Unarchive instead of
Archive, the paid tier drops Archive and stops claiming a disk purge, delete is
gated behind a typed confirmation, and the reverse-engineering section appears
only when a launcher is supplied. TwoInstances renders two copies in one
document, which is what an autodocs page does for free and where a
document-global id shows itself.

ProjectList gets its first stories: the calm trigger, the 64px rail, and the
locked treatment beside a forced-dark copy of itself. That meta declares no
component on purpose - the generated prop table would render two prop
descriptions that still carry internal citations, and those two lines belong to
another commit.

AppShell's new overlay slot and StatusBadge's new dot variant get stories in
their existing spec homes; an autodocs row advertising a prop with no example is
worse than no row. The overlay story passes tabs as well, because the one thing
about the slot that is easy to get wrong is whether it covers them. The dot
specimens sit beside their pills on both row grounds so the solid-fill tone map
can be judged against the tinted one it could not inherit.

FullDashboard stops unmounting its own project list when the sidebar collapses,
grows the operations trigger and the panel it opens, and restores the writes the
row gave up - dispatched from the panel this time, which is the whole point.

Every one of these ships in the public bundle, so their JSDoc carries no
file:line citations, no phase numbers and no review history; the reasoning stays
in the plan."
```

---

### Hand-offs and TODO rows this task files rather than fixes

| id | row |
|---|---|
| **T12-TODO-1** | Two `ProjectListProps` descriptions are unpublishable: `operationsProjectId`'s JSDoc cites `contract §8` and a line range, and `collapsed`'s cites `Sidebar.tsx:86`. `react-docgen-typescript` renders prop JSDoc in the Controls panel even with autodocs off, so `ProjectList.stories.tsx` had to omit `component` to route around them. Rewrite both to state the rule without the citation, then add `component: ProjectList` and `tags: ['autodocs']` to that meta. It is a two-line prose change in a file contract §3 assigns to Tasks 9 and 10. |
| **T12-TODO-2** | `packages/ui` has no browser test runner, so nothing in CI can assert that the 64px rail actually fits — happy-dom performs no layout and Step 9 is a human. The durable fix is a Storybook interaction test or a Playwright run measuring `row.scrollWidth <= row.clientWidth` at 64px on the four-glyph worst case that `ProjectRowIndicators → CollapsedRail` now renders. Infrastructure, not a task in this plan; Task 10 filed the same row from the other side. |
| **T12-TODO-3** | The plan's File Structure table lists `packages/ui/src/stories/navigation/*.stories.tsx` as **Create** only. It should read **Create + Modify** and name `AppShell.stories.tsx`, `StatusBadge.stories.tsx` and `FullDashboard.stories.tsx` as the modified files. The plan header's "Tech Stack: … Storybook 8" should read "Storybook 7.6". Both are document edits. |

### Recorded, not fixed — do not let this commit close them

1. **`ConfirmDialog`'s confirm button is unstyled in the product.** It defaults to
   `variant="destructive"` (`ConfirmDialog.tsx:45`) and the dashboard's Tailwind
   config maps no `destructive` colour (contract §10), so the delete confirmation's
   primary button renders with no destructive styling in the shipped app. It looks
   correct in `DeleteConfirmation` **only** because Storybook builds with
   `packages/ui/tailwind.config.js`, which does define it (`:127-129`). Do not read
   that story as evidence the button is styled. Same root cause as `Button`'s
   `outline` and `ghost` variants, which lean on `input` and `accent` — also
   unmapped, also visible in these stories and invisible in the app.
2. **The `Vocabulary` and `AllDots` screens are the only review of the tone maps,
   and they are manual.** There is no contrast assertion anywhere in `packages/ui`
   for the dot variant. Task 3 proved the eight strings are *distinct*; nothing
   proves they are *legible* against all three grounds in both themes except
   Step 9 item 1.
3. **`FullDashboard`'s panel writes are demo-local.** `handleSetActive`,
   `handleSetPriority` and `handleDelete` mutate story state only; they exercise
   the panel's callback contract, not the backend's tier rules. A reviewer reading
   the story as a behaviour spec for the API would be reading it wrong.

### Contract entries obeyed here that I believe are wrong

None in §2, §5, §6, §8 or §10 — every one of them improved this task's output.
One reservation, obeyed as written: **contract §3's "Every Storybook story file →
Task 12" is stated absolutely, and frozen Task 9 necessarily broke it**, editing
`FullDashboard.stories.tsx` because a removed prop made it a compile error in the
same commit. Task 9 was right to, and said so explicitly; the rule as written gave
it no room and it had to argue its way out in prose. The rule should read "every
story file's *content*; a call-site repair forced by a removal in the same commit
belongs to the removing task." This task composes with the outcome either way —
Step 6 builds on exactly the four attributes and two handlers Task 9 removed.

---

