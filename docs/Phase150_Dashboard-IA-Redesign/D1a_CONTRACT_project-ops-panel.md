# Interface Contract — Phase 150 project row + operations panel

**Authoritative.** Where this contradicts any task draft, audit finding, or the plan's own
"Decisions locked" section, THIS WINS. It exists because twelve independent rewrites produced 56
cross-task contradictions; every entry below is a degree of freedom that is now closed.

---

## 1. Verified baselines — cite these, never "no errors"

| Gate | Command | Baseline on merge-base |
|---|---|---|
| packages/ui tests | `cd packages/ui && npx vitest run` | **23 files, 311 tests, 0 failures** |
| packages/ui types | `cd packages/ui && npx tsc --noEmit -p tsconfig.json` | **exit 0, clean** |
| dashboard types | `cd src/prep/dashboard && npx tsc --noEmit -p tsconfig.json` | **exactly 6 errors, all TS2322 in `src/hooks/useEnrichment.ts` at 110, 111, 285, 286, 657, 658** |

State test expectations as a **delta** ("+N tests in this file"), never an absolute suite total —
tasks run in sequence and absolutes go stale the moment an earlier task adds a file.
Both workspaces have `noUnusedLocals` and `noUnusedParameters` ON: an orphaned import, an unused
destructured parameter, or a prop left behind by a removal is a **hard build failure**.

## 2. Exact type surface — nobody may rename these

```ts
// packages/ui/src/types.ts — added to ProjectSummary
auto_rebuild_enabled?: boolean;   // config.auto_rebuild.enabled — PERSISTED INTENT (see §6)
status_known?: boolean;           // ps !== null || building — gates the build dot (see §5)

// packages/ui/src/components/status/StatusBadge.tsx
export const STATUS_DOT_BASE = 'inline-block w-2 h-2 rounded-full border shrink-0';
export interface StatusBadgeProps { status; className?; showLabel?; labelOverride?; variant?: 'badge' | 'dot' }
// variant 'dot' uses its OWN solid-fill tone map, NOT statusConfig's tinted-pill classes.

// packages/ui/src/components/navigation/ProjectRowIndicators.tsx
export interface ProjectRowIndicatorsProps {
  project: ProjectSummary;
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
// The shell declares ONLY what it reads. No operation callbacks on the shell. No spreading `ops`
// into it. Callers pass children.

// packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx
export interface ProjectOperationsSectionsProps {
  project: ProjectSummary;
  onSetActive(active: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  onUnarchive(): void;                             // required
  onDelete(): void;                                // never purges (§7)
  onLaunchArcheologyPreflight?(): void;
}
// NO onSetAutoBuild. Auto-build is READ-ONLY here (§6).
```

## 3. Single ownership — exactly one task touches each of these

| Thing | Sole owner | Everyone else |
|---|---|---|
| `packages/ui/src/index.ts:131-132` (both lines, one replacement) | **Task 4** | Must not re-edit. Task 4 adds every new navigation symbol at once: `ProjectOperationsPanel`, `PROJECT_OPERATIONS_PANEL_ID`, `ProjectOperationsSections`, `ProjectRowIndicators` + their `*Props` types. Line numbers are **131-132**. |
| `src/prep/dashboard/vitest.config.ts` | **Task 2** | `environment: 'happy-dom'`. Task 11 must not create it. |
| `handleSaveConfig` + `await refreshProjects()` (`useProjectManager.ts:504`) | **Task 2** | Task 8 must not repeat the edit. |
| Every Storybook story file | **Task 12** | Tasks 3 and 5 add **no** stories. |
| The panel's Escape keydown effect | **Task 6** | Tasks 7 and 11 must not rewrite it. Final form in §8. |
| `ProjectList.tsx` locked-row colours | **Task 1** | Task 9 carries Task 1's strings forward **verbatim** (§4). |
| The queued-behind-exclusive glyph | **Task 4**, inside `ProjectRowIndicators` | Task 9 passes `deprioritized={...}`; it does not render its own. |

## 4. Locked-row colours — Task 1's proven strings, verbatim

Dark `--muted` (`tokens/index.css:248`) is byte-identical to `--surface`; light `--muted` (`:187`)
is byte-identical to `--surface-raised`. `bg-muted` therefore paints nothing on a row. Final:

```
isLocked && 'bg-background hover:bg-background border-l-border'
```
The lock overlay at `ProjectList.tsx:137` gets **no fill at all** — it is `z-0` under `z-10`
content, so it never dimmed anything; the content's own `opacity-40` does that.
Container ground: `bg-surface`.
`ProjectList.tsx:159` — `drop-shadow-[0_0_4px_var(--color-primary)]` is broken (`--color-primary`
does not exist; the token is `--primary` and holds a bare triplet). Fix to
`drop-shadow-[0_0_4px_hsl(var(--primary))]`.

## 5. Build status — gate on knowledge, not selection

`toProjectSummary` sets `status_known: ps !== null || building`. The build dot renders iff
`status_known`.

**Corrected rationale.** `projectStatuses` is written ONLY for the selected/hydrated project
(`useProjectManager.ts:182-205` early-returns on `!selectedProjectId`; the writes at `:265`, `:361`
are selectedProjectId-keyed; `:166` and `:882` are keyed on `hydration.hydratedProjectId`). It is
also never cleared. So the map holds real status for every project visited **this session**, and
nothing for one never visited. `status_known` is therefore exactly right and strictly better than
gating on `selected` — it shows true status for previously-visited projects and shows nothing,
rather than a false `'pending'`, for the rest. Do NOT claim a non-selected project's build state is
live.

## 5a. Indicator legibility — the founder's acceptance test, non-negotiable

Light is the app's DEFAULT theme (`App.tsx:133`: `localStorage.getItem('prep_ui_mode') ?? 'light'`).
Every mark must clear **WCAG 1.4.11 non-text contrast, 3:1**, against BOTH grounds:
light `--surface: 0 0% 100%` and dark `--surface: 217 33% 17%`.

- Dot tones are **solid fills**. No `/10` alpha, no `opacity-*` modifier, ever — an alpha fill
  composites toward the ground and destroys the ratio. This is why the pill map cannot be reused.
- Dots are **`w-2.5 h-2.5`** (10px) with `ring-1 ring-surface` so adjacent marks stay separable.
- The queued-behind-exclusive glyph carries **no `opacity-60`**.
- Two marks that differ only by fill-vs-outline in the same hue are not distinguishable at this
  size — give them different hues or different glyphs.
- **Every tone must be verified by computing the ratio, not by eye.** A task that ships a tone
  without a computed ratio in its notes has not completed.

## 6. Auto-build is a read-only report

`config.auto_rebuild.enabled` is persisted intent. The live watcher starts from a separate
localStorage flag (`prep_index_auto_rebuild`, `useTraceSystem.ts:136` -> `useProjectManager.ts:381`).
- Indicator `aria-label`: **`Auto-build configured`** (never "on", "armed", or "watcher running").
- The panel **reports** it; it does not edit it. `ProjectSettingsPanel.tsx:427` is already the
  editor, and the backend refuses it for `pipeline_mode: 'reverse_engineer'`
  (`projects/crud.py:376-383`) — a second unguarded editor would produce a 400 the panel cannot
  explain. No `onSetAutoBuild`, no `handleSetAutoBuild`.
- The two-switch divergence is a real product bug -> TODO row, not fixed here.

## 7. One rule set on every tier (amended 2026-11-26)

The app is the same on every license tier (Phase 142 decision D9, `OPEN_CORE_SPLIT.md`). This
section used to carry the Free/Pro rules over from the row. They are retired, and `isPro` is gone
from every component.

- `locked` means **archived**, on every tier. The row and `ProjectRowIndicators` read
  `activity_status` as it arrives; nothing normalises `locked` to `inactive`.
- Serve over MCP is disabled only while the project is archived.
- **Archive is not offered.** It existed to free a slot under the Free-tier project limit.
- **Unarchive** is how an archived project comes back — the panel must offer it, and clicking a
  locked row still calls `onUnarchive()`.
- `onDelete()` takes no argument. Delete never purges; the index files stay on disk.
- A locked row shows **one** padlock: the strip's glyph. Task 9 drops the scrim's inner badge
  (`ProjectList.tsx:138-140`).

Before the amendment: `purge === !isPro`; Active was disabled when
`(!isPro && isActive) || isLocked`; Archive rendered only when `!isPro`; Pro normalised a stale
`locked` to `inactive`.

## 8. The panel's interaction model — one decision each

- **Trigger renders on EVERY row** that receives `onToggleOperations`, calmed with
  `opacity-0 group-hover:opacity-100` unless the row is selected, locked, or its panel is open.
  Rationale: locked projects are never selectable (`ProjectList.tsx:60-67`), so a selection-gated
  trigger strands them with no lifecycle controls at all.
- **The panel binds to `opsProjectId`, not `selectedProjectId`.** `App.tsx` holds
  `const [opsProjectId, setOpsProjectId] = useState<string | null>(null)`. Opening a row's trigger
  sets it to that row's id; the `×`/Escape sets it to `null`. Archeology in Task 11 binds to
  `opsProjectId` too — never `selectedProjectId`.
- **No `aria-controls`.** The panel does `if (!open) return null`, so the IDREF would dangle for the
  whole closed state and fail axe's `aria-valid-attr-value`. `aria-expanded` only.
  `PROJECT_OPERATIONS_PANEL_ID` is still exported and set as the `<aside id>` for tests and deep links.
- **Escape effect — Task 6's final form, nobody rewrites it:** stable `onCloseRef`, deps `[open]`,
  guard `if (document.querySelector('[role="dialog"],[role="alertdialog"]')) return;`, then
  `e.stopImmediatePropagation()` before `onCloseRef.current()`.
- **Delete uses `ConfirmDialog`** (`primitives/ConfirmDialog.tsx`) — `children` for the typed input,
  `confirmDisabled` for the gate. Do not hand-roll. Its own Escape already calls `stopPropagation()`.
- Archive has no control in the panel since the 2026-11-26 amendment (§7), so it has no
  confirmation step.
- Panel width `w-[22rem]` with `max-w-full` so a narrow main area clips nothing.
- The `overlay` slot is `absolute inset-y-0 left-0 z-[45]`; it must **not** cover `AppShell`'s
  `tabs` slot — position it below the tabs row, not at `top: 0` of the main area.

## 9. Accessibility — fixed answers

- **Never** `aria-label={project.name}` on the row. An aria-label overrides descendant content, so
  every indicator stops being announced. The row keeps the name as **text content**; the collapsed
  row keeps an abbreviated visible label plus `title={project.name}` — identity is never hidden
  entirely.
- The row must stop being a `<div role="button" tabIndex={0} onKeyDown>` that contains buttons.
  Make the row's **name a real `<button>`** for selection and drop `role="button"` from the wrapper,
  so the trigger is a sibling, not a nested control.
- Every control description in the panel is associated programmatically (`aria-describedby`),
  not merely adjacent text.
- Panel landmark: `aria-label={`Operations for ${project.name}`}` — it names the project whose
  destructive controls it holds.
- Focus moves to the panel heading on open and **returns to the trigger on close**.

## 10. Colour rule (D-7, corrected)

The shipped dashboard compiles `packages/ui` classes with `src/prep/dashboard/tailwind.config.js`,
which maps **no `destructive`, `secondary`, `accent` or `input`**. Use **`error`** for every
destructive affordance. Safe in both configs: background, foreground, surface, surface-raised,
border, border-subtle, primary(+hover,+muted), text(+muted,+subtle), muted(+foreground),
success/warning/error/info(+muted). Still invalid anywhere: surface-elevated, surface-muted,
surface-base, surface-sunken.
`ConfirmDialog`'s own `variant="destructive"` confirm button is unstyled in the dashboard for the
same reason — **TODO row, not fixed here** (it is a shared primitive).

## 11. Z-index (D-4, corrected)

z-40 outside-click catchers · z-50 dropdowns/popovers/sticky · z-[90] UpdateBanner · z-[95]/z-[100]
App banners + toasts · z-[110] SettingsOverlay · **z-[9999] modals** (`ConfirmDialog.tsx:75`,
`ArcheologyPreflightModal.tsx:112`). `z-[45]` for the panel remains correct: above every catcher,
below everything else.

## 12. TDZ — the crash that must not come back

`selectedProject` is declared at `useProjectManager.ts:660`, after the handlers. A `useCallback` dep
array is evaluated eagerly at render. **Hoist the `selectedProject` memo to just after
`selectedProjectId` (`:110`) before any handler references it in a dep array.** Same rule in
`App.tsx`: no effect or state may reference `selectedProjectId` above its declaration (~`:238`).
