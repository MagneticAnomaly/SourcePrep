# Project Row Indicators & Operations Panel — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Invert the project row from three always-visible controls into passive
indicators, and give the per-project controls a collapsible home beside the
sidebar.

**Architecture:** A new `ProjectOperationsPanel` renders into a new `overlay`
slot on `AppShell`, positioned `absolute inset-y-0 left-0` **inside the main
area** — so it starts at the sidebar's right edge at any sidebar width, with no
coupling to a pixel constant and no canvas reflow. The project row keeps only
read-only indicators sourced from data the list endpoint already returns for
every project; every control it loses reappears in the panel.

**Tech Stack:** React 18 + TypeScript, Tailwind (semantic token classes only),
`lucide-react`, vitest + `@testing-library/react` (happy-dom), Storybook 8.

**Branch:** `feat/project-ops-panel` ·
**Worktree:** `.claude/worktrees/project-ops-panel`
**Baseline:** `packages/ui` — 23 files, 311 tests, 0 failures.

**Reviews this implements:** [`D1a_REVIEW_two-left-panels.md`](D1a_REVIEW_two-left-panels.md)

---

## Decisions locked before coding

These were open in [`D1a_PROPOSALS`](D1a_PROPOSALS_two-left-panels.md). They are
closed here, with the reason, because tasks below depend on them.

### D-1 · The indicator vocabulary (the deliverable the proposal omitted)

`projectStatuses` is hydrated **only for the selected project**
(`useProjectManager.ts:185` early-returns on `!selectedProjectId`). Therefore
`ProjectSummary.status` is `'pending'` for every *unselected* row —
`deriveStatus` returns `'pending'` when `ps` is null (`:20-27`). **Rendering a
build-status dot on every row would print a falsehood on every row but one.**

The data that *is* truthful for every row comes from `p.config` and
`p.activity_status`, both already on the wire for all projects
(`project_to_dict`, `services/project_helpers.py:73-89`; read today at
`useProjectManager.ts:38-41`).

| Indicator | Source | Truthful for | Shown |
|---|---|---|---|
| **Active** | `activity_status` | every row | every row |
| **Auto-build armed** | `config.auto_rebuild.enabled` | every row | every row |
| Priority | `config.priority_level` | every row | every row, read-only |
| Locked | `activity_status === 'locked'` | every row | every row |
| Build status | `status: StatusState` | **selected row only** | **selected row only** |

The two indicators the founder directive named — *"if something is active or
can auto build"* — are exactly the two that are free and honest for every row.
That is not a coincidence to design around; it is the design.

### D-2 · `auto_rebuild` needs no backend work

The review listed this as "the one concrete backend ask." **That was wrong.**
`project_to_dict` already ships the whole `config` object
(`project_helpers.py:79`), and `toProjectSummary` already reads
`p.config?.priority_level` from it (`useProjectManager.ts:40`). The field just
needs declaring on `ProjectSummary` and mapping. Zero Python changes. Task 2.

### D-3 · The panel positions itself, it does not compute a left offset

`Sidebar.tsx` is user-resizable 240–480px with the width in React state
(`:35-41`), persisted to `localStorage['prep_sidebar_width']`. No
`--sidebar-width` CSS variable exists. Any `left: 280px` is wrong the moment
the user drags.

`AppShell`'s main area is already `relative` (`AppShell.tsx`, the
`flex-1 flex flex-col min-w-0 relative` div). Rendering the panel there as
`absolute inset-y-0 left-0` makes it start at the sidebar's right edge at any
width, for free. Task 5.

### D-4 · `z-[45]`, not `z-30`

Observed scale in this codebase — **not** what the proposal claimed:

| Layer | Actual usage |
|---|---|
| `z-40` | full-screen outside-click catchers: `ArcheologyFreezeBadge.tsx:125`, `PanelPicker.tsx:89`, `OpportunitiesPanel.tsx:517,757`; the `App.tsx:1202` FAB |
| `z-50` | modals, dropdown menus, sticky headers (18 sites) |
| `z-100` | **does not exist** |

`z-30` would sit beneath every catcher. `z-[45]` is above all catchers and
below every modal, with no dependence on DOM order.

> The `--z-base … --z-tooltip` token scale in `tokens/index.css:150-157` is
> used **zero** times and disagrees with real usage (it calls 50 "dropdown"
> while modals actually live at 50). Do not adopt it. Do not "fix" it here.

### D-5 · No outside-click dismissal

The panel is non-modal and hosts live state. Dismissing it on any canvas click
would make it impossible to watch a run while working — the contradiction the
review named. Dismissal is: the `×` button, `Escape`, or re-clicking the
trigger. Nothing else.

### D-6 · Archeology's freeze badge does not move

It is already placed in the canvas header (`App.tsx:1310`) and
`ArcheologyWaves` is already placed in `GraphEnrichmentPipeline.tsx:2013`.
Resting state and progress stay where they are — they must stay visible while
the panel is shut. Only the **preflight launch affordance** is genuinely
missing (`ArcheologyPreflightModal` is exported at `index.ts:313` and imported
nowhere). Task 11 adds only that.

### D-7 · Valid colour classes

Tokens are HSL triplets in `tokens/index.css` consumed as `hsl(var(--x))`.
The complete valid set for this work:

```
surface  surface-raised  background  border  border-subtle
text  text-muted  text-subtle  primary  primary-hover  primary-muted
destructive  muted  success  warning  error  info  (+ each -muted)
```

**`surface-elevated`, `surface-muted`, `surface-base`, `surface-sunken` do not
exist** — as classes or as tokens. Four are live in `ProjectList.tsx` today and
silently do nothing (Task 1).

`StatusBadge.tsx:20-53` deliberately uses the raw Tailwind palette
(`emerald`/`amber`/`sky`/`red`) instead of semantic tokens, with the contrast
reasoning and the trade-off recorded at `:11-19`. **Reuse that map. Do not
refactor it to semantic tokens** — that decision was made on purpose.

---

## File Structure

| File | Responsibility |
|---|---|
| `packages/ui/src/components/navigation/ProjectRowIndicators.tsx` | **Create.** Read-only indicator strip for one project row. No callbacks. |
| `packages/ui/src/components/navigation/ProjectOperationsPanel.tsx` | **Create.** The collapsible per-project surface: shell, dismissal, a11y. |
| `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx` | **Create.** Zone bodies (identity, toggles, lifecycle) kept out of the shell so the shell stays readable. |
| `packages/ui/src/components/navigation/__tests__/` | **Create.** Tests for both. |
| `packages/ui/src/components/status/StatusBadge.tsx` | **Modify.** Add a `dot` variant; reuse the existing map. |
| `packages/ui/src/components/navigation/ProjectList.tsx` | **Modify.** Dead classes, indicators in, controls out, trigger button. |
| `packages/ui/src/components/navigation/AppShell.tsx` | **Modify.** Add the `overlay` slot. |
| `packages/ui/src/components/navigation/index.ts`, `packages/ui/src/index.ts` | **Modify.** Exports. |
| `packages/ui/src/types.ts` | **Modify.** `ProjectSummary.auto_rebuild_enabled`. |
| `src/prep/dashboard/src/hooks/useProjectManager.ts` | **Modify.** Map the new field. |
| `src/prep/dashboard/src/App.tsx` | **Modify.** Panel state, wiring, collapse fix. |
| `packages/ui/src/stories/navigation/*.stories.tsx` | **Create.** S8 requires stories for new components. |

**Test command** (from the worktree root, every task):

```bash
cd packages/ui && npx vitest run src/components/navigation
```

`vitest.config.ts` sets `globals: false` — every test file must import
`describe`/`it`/`expect` from `vitest` explicitly. Tests live in a `__tests__/`
sibling directory. Pattern to copy:
`packages/ui/src/components/archeology/__tests__/ArcheologyPreflightModal.test.tsx`.

---

## Task 1: Repair the four dead colour classes in `ProjectList`

The locked-row treatment the code believes it has is invisible. Fix before
building on top of it, and add a guard so it cannot regress.

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectList.tsx:77,137,214,254`
- Create: `packages/ui/src/components/navigation/__tests__/ProjectList.tokens.test.ts`

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/ProjectList.tokens.test.ts`:

```ts
/**
 * Source-inspection guard (pattern: ModelCard.test.tsx).
 *
 * `surface-elevated`, `surface-muted`, `surface-base` and `surface-sunken` are
 * not defined as tokens in tokens/index.css and are not mapped in
 * tailwind.config.js. A class naming one compiles to nothing and the intended
 * treatment silently never renders.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const SOURCE = readFileSync(
  join(__dirname, '..', 'ProjectList.tsx'),
  'utf8',
);

const UNDEFINED_SURFACES = [
  'surface-elevated',
  'surface-muted',
  'surface-base',
  'surface-sunken',
];

describe('ProjectList colour classes', () => {
  for (const name of UNDEFINED_SURFACES) {
    it(`does not use the undefined class "${name}"`, () => {
      expect(SOURCE).not.toContain(name);
    });
  }

  it('still uses surface-raised, which is defined', () => {
    expect(SOURCE).toContain('surface-raised');
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.tokens.test.ts
```

Expected: FAIL — 3 of the 4 guards fail (`surface-base` ×2, `surface-elevated`
×1, `surface-sunken` ×1); `surface-muted` passes because it is not present yet.

- [ ] **Step 3: Replace each dead class**

In `packages/ui/src/components/navigation/ProjectList.tsx`:

`:77` — locked row mute:
```tsx
        isLocked && 'bg-muted/30', // Mute background
```

`:137` — locked scrim:
```tsx
            <div className="absolute inset-0 z-0 bg-muted/50 flex items-center justify-center pointer-events-none">
```

`:214` — delete button hover:
```tsx
                    "p-1 hover:bg-surface-raised rounded text-text-muted hover:text-destructive transition-all relative z-20 pointer-events-auto",
```

`:254` — list container ground:
```tsx
    <div className={cn('flex flex-col h-full bg-surface overflow-hidden relative', className)}>
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.tokens.test.ts
```

Expected: PASS — 5 tests.

- [ ] **Step 5: Commit**

```bash
git add packages/ui/src/components/navigation/ProjectList.tsx packages/ui/src/components/navigation/__tests__/ProjectList.tokens.test.ts
git commit -m "fix(ui): four ProjectList colour classes named tokens that do not exist

bg-surface-base, hover:bg-surface-elevated and bg-surface-sunken are not in
tokens/index.css and not mapped in tailwind.config.js, so they compiled to
nothing — the locked-row mute and its scrim never rendered. Replaced with
bg-muted and bg-surface, plus a source-inspection guard."
```

---

## Task 2: Carry `auto_rebuild` onto `ProjectSummary`

**Files:**
- Modify: `packages/ui/src/types.ts:63-75`
- Modify: `src/prep/dashboard/src/hooks/useProjectManager.ts:29-43`
- Create: `src/prep/dashboard/src/hooks/__tests__/toProjectSummary.test.ts`

No backend change: `project_to_dict` already sends `config`
(`src/prep/services/project_helpers.py:79`).

- [ ] **Step 1: Export the mapper so it can be tested**

In `src/prep/dashboard/src/hooks/useProjectManager.ts:29`, change the
declaration to export it:

```ts
export function toProjectSummary(p: ProjectListItem, ps: ProjectStatus | null, building: boolean): ProjectSummary {
```

- [ ] **Step 2: Write the failing test**

Create `src/prep/dashboard/src/hooks/__tests__/toProjectSummary.test.ts`:

```ts
import { describe, it, expect } from 'vitest';
import { toProjectSummary } from '../useProjectManager';

const base = { id: 'p1', name: 'Demo', path: '/tmp/demo', activity_status: 'active' as const };

describe('toProjectSummary auto_rebuild_enabled', () => {
  it('is true when the project config arms the watcher', () => {
    const s = toProjectSummary(
      { ...base, config: { auto_rebuild: { enabled: true } } } as any,
      null,
      false,
    );
    expect(s.auto_rebuild_enabled).toBe(true);
  });

  it('is false when the watcher is off', () => {
    const s = toProjectSummary(
      { ...base, config: { auto_rebuild: { enabled: false } } } as any,
      null,
      false,
    );
    expect(s.auto_rebuild_enabled).toBe(false);
  });

  it('is false when the project has no config at all', () => {
    const s = toProjectSummary({ ...base } as any, null, false);
    expect(s.auto_rebuild_enabled).toBe(false);
  });
});
```

- [ ] **Step 3: Run test to verify it fails**

```bash
cd src/prep/dashboard && npx vitest run src/hooks/__tests__/toProjectSummary.test.ts
```

Expected: FAIL — `expected undefined to be true`.

- [ ] **Step 4: Add the field and the mapping**

`packages/ui/src/types.ts`, inside `ProjectSummary` (after `priority_level`):

```ts
  /**
   * Whether the file watcher is armed for this project. Sourced from
   * `config.auto_rebuild.enabled`, which the list endpoint already returns for
   * every project — unlike `status`, which is hydrated for the selected
   * project only and is therefore not truthful per-row.
   */
  auto_rebuild_enabled?: boolean;
```

`src/prep/dashboard/src/hooks/useProjectManager.ts`, in `toProjectSummary`
after the `priority_level` line:

```ts
    auto_rebuild_enabled: p.config?.auto_rebuild?.enabled ?? false,
```

- [ ] **Step 5: Run test to verify it passes**

```bash
cd src/prep/dashboard && npx vitest run src/hooks/__tests__/toProjectSummary.test.ts
```

Expected: PASS — 3 tests.

- [ ] **Step 6: Commit**

```bash
git add packages/ui/src/types.ts src/prep/dashboard/src/hooks/useProjectManager.ts src/prep/dashboard/src/hooks/__tests__/toProjectSummary.test.ts
git commit -m "feat(ui): carry auto_rebuild.enabled onto ProjectSummary

The list endpoint already returns the whole config per project, so the
auto-build indicator needs no new API. Unlike status, this is truthful for
every row."
```

---

## Task 3: Give `StatusBadge` a `dot` variant

Reuse the existing 8-state map rather than writing a second one.

**Files:**
- Modify: `packages/ui/src/components/status/StatusBadge.tsx`
- Create: `packages/ui/src/components/status/__tests__/StatusBadge.test.tsx`

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/status/__tests__/StatusBadge.test.tsx`:

```tsx
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { StatusBadge } from '../StatusBadge';

afterEach(cleanup);

describe('StatusBadge dot variant', () => {
  it('renders no visible text as a dot', () => {
    render(<StatusBadge status="fresh" variant="dot" />);
    expect(screen.getByRole('img').textContent).toBe('');
  });

  it('names the state for assistive tech', () => {
    render(<StatusBadge status="stale" variant="dot" />);
    expect(screen.getByRole('img', { name: 'Stale' })).toBeTruthy();
  });

  it('reuses the badge tone map', () => {
    render(<StatusBadge status="error" variant="dot" />);
    expect(screen.getByRole('img').className).toContain('red');
  });

  it('still renders a labelled pill by default', () => {
    render(<StatusBadge status="fresh" />);
    expect(screen.getByText('Fresh')).toBeTruthy();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/status/__tests__/StatusBadge.test.tsx
```

Expected: FAIL — `variant` is not a prop; no element with role `img`.

- [ ] **Step 3: Implement the variant**

In `packages/ui/src/components/status/StatusBadge.tsx`, extend the props and
the component. Leave `statusConfig` (`:20-53`) untouched.

```tsx
export interface StatusBadgeProps {
  status: StatusState;
  className?: string;
  showLabel?: boolean;
  labelOverride?: string;
  /**
   * 'badge' (default) is the labelled pill. 'dot' is a 8px circle carrying the
   * same tone, for dense rows — the label moves to aria-label so the state is
   * still announced.
   */
  variant?: 'badge' | 'dot';
}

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
        title={label}
        className={cn(
          'inline-block w-2 h-2 rounded-full border shrink-0',
          config.classes,
          className
        )}
      />
    );
  }

  return (
    <span
      className={cn(
        'inline-flex items-center justify-center rounded-full px-2.5 py-0.5 text-xs font-medium border',
        config.classes,
        className
      )}
    >
      {showLabel && label}
    </span>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd packages/ui && npx vitest run src/components/status/__tests__/StatusBadge.test.tsx
```

Expected: PASS — 4 tests.

- [ ] **Step 5: Commit**

```bash
git add packages/ui/src/components/status/StatusBadge.tsx packages/ui/src/components/status/__tests__/StatusBadge.test.tsx
git commit -m "feat(ui): StatusBadge dot variant

Same eight-state tone map, 8px circle, label moved to aria-label so dense rows
still announce state."
```

---

## Task 4: `ProjectRowIndicators`

Read-only. No callbacks, no click handlers — that is the point of the
inversion.

**Files:**
- Create: `packages/ui/src/components/navigation/ProjectRowIndicators.tsx`
- Create: `packages/ui/src/components/navigation/__tests__/ProjectRowIndicators.test.tsx`

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/ProjectRowIndicators.test.tsx`:

```tsx
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { ProjectRowIndicators } from '../ProjectRowIndicators';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

const project = (over: Partial<ProjectSummary> = {}): ProjectSummary => ({
  id: 'p1',
  name: 'Demo',
  path: '/tmp/demo',
  mode: 'standalone',
  status: 'pending',
  activity_status: 'active',
  priority_level: 'none',
  auto_rebuild_enabled: false,
  ...over,
});

describe('ProjectRowIndicators', () => {
  it('announces an active project', () => {
    render(<ProjectRowIndicators project={project()} selected={false} />);
    expect(screen.getByRole('img', { name: 'Active' })).toBeTruthy();
  });

  it('announces an inactive project', () => {
    render(<ProjectRowIndicators project={project({ activity_status: 'inactive' })} selected={false} />);
    expect(screen.getByRole('img', { name: 'Inactive' })).toBeTruthy();
  });

  it('announces a locked project', () => {
    render(<ProjectRowIndicators project={project({ activity_status: 'locked' })} selected={false} />);
    expect(screen.getByRole('img', { name: 'Locked' })).toBeTruthy();
  });

  it('shows the auto-build indicator only when the watcher is armed', () => {
    const { rerender } = render(<ProjectRowIndicators project={project()} selected={false} />);
    expect(screen.queryByRole('img', { name: 'Auto-build on' })).toBeNull();
    rerender(<ProjectRowIndicators project={project({ auto_rebuild_enabled: true })} selected={false} />);
    expect(screen.getByRole('img', { name: 'Auto-build on' })).toBeTruthy();
  });

  it('shows priority only when it is not none', () => {
    const { rerender } = render(<ProjectRowIndicators project={project()} selected={false} />);
    expect(screen.queryByRole('img', { name: /priority/i })).toBeNull();
    rerender(<ProjectRowIndicators project={project({ priority_level: 'boost' })} selected={false} />);
    expect(screen.getByRole('img', { name: 'Boosted priority' })).toBeTruthy();
  });

  it('hides build status on unselected rows, because it is only hydrated for the selected project', () => {
    render(<ProjectRowIndicators project={project({ status: 'fresh' })} selected={false} />);
    expect(screen.queryByRole('img', { name: 'Fresh' })).toBeNull();
  });

  it('shows build status on the selected row', () => {
    render(<ProjectRowIndicators project={project({ status: 'fresh' })} selected />);
    expect(screen.getByRole('img', { name: 'Fresh' })).toBeTruthy();
  });

  it('renders no interactive element', () => {
    render(<ProjectRowIndicators project={project({ auto_rebuild_enabled: true, priority_level: 'exclusive' })} selected />);
    expect(screen.queryAllByRole('button')).toHaveLength(0);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectRowIndicators.test.tsx
```

Expected: FAIL — `Failed to resolve import "../ProjectRowIndicators"`.

- [ ] **Step 3: Implement the component**

Create `packages/ui/src/components/navigation/ProjectRowIndicators.tsx`:

```tsx
import type { ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { RefreshCw, Lock, Star } from 'lucide-react';
import { StatusBadge } from '../status/StatusBadge';

export interface ProjectRowIndicatorsProps {
  project: ProjectSummary;
  /**
   * Build status is hydrated for the selected project only
   * (useProjectManager.ts:185), so it is rendered for that row only. Showing it
   * everywhere would print "Pending" on every other row regardless of truth.
   */
  selected: boolean;
  className?: string;
}

const ACTIVITY_LABEL = {
  active: 'Active',
  inactive: 'Inactive',
  locked: 'Locked',
} as const;

const PRIORITY_LABEL = {
  boost: 'Boosted priority',
  exclusive: 'Exclusive priority',
} as const;

/**
 * ProjectRowIndicators
 *
 * The passive half of the project row. Everything here is read-only: the row
 * reports state, the operations panel changes it. Nothing in this component
 * takes a callback, and the test asserts it renders no button.
 */
export function ProjectRowIndicators({ project, selected, className }: ProjectRowIndicatorsProps) {
  const activity = project.activity_status ?? 'active';
  const priority = project.priority_level ?? 'none';
  const autoBuild = project.auto_rebuild_enabled ?? false;

  return (
    <div className={cn('flex items-center gap-1.5 shrink-0', className)}>
      {priority !== 'none' && (
        <Star
          role="img"
          aria-label={PRIORITY_LABEL[priority]}
          className={cn(
            'w-3 h-3 fill-primary text-primary',
            priority === 'exclusive' && 'drop-shadow-[0_0_3px_hsl(var(--primary))]'
          )}
        />
      )}

      {autoBuild && (
        <RefreshCw role="img" aria-label="Auto-build on" className="w-3 h-3 text-text-muted" />
      )}

      {activity === 'locked' ? (
        <Lock role="img" aria-label="Locked" className="w-3 h-3 text-text-subtle" />
      ) : (
        <span
          role="img"
          aria-label={ACTIVITY_LABEL[activity]}
          className={cn(
            'inline-block w-2 h-2 rounded-full border shrink-0',
            activity === 'active'
              ? 'bg-primary border-primary'
              : 'bg-transparent border-text-subtle'
          )}
        />
      )}

      {selected && <StatusBadge status={project.status} variant="dot" />}
    </div>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectRowIndicators.test.tsx
```

Expected: PASS — 8 tests.

- [ ] **Step 5: Export it**

Append to `packages/ui/src/components/navigation/index.ts`:

```ts
export { ProjectRowIndicators } from './ProjectRowIndicators';
export type { ProjectRowIndicatorsProps } from './ProjectRowIndicators';
```

- [ ] **Step 6: Commit**

```bash
git add packages/ui/src/components/navigation/ProjectRowIndicators.tsx packages/ui/src/components/navigation/__tests__/ProjectRowIndicators.test.tsx packages/ui/src/components/navigation/index.ts
git commit -m "feat(ui): ProjectRowIndicators — the passive half of the project row

Active and auto-build read from fields the list endpoint returns for every
project. Build status renders on the selected row only, because that is the
only row its data is hydrated for."
```

---

## Task 5: An `overlay` slot on `AppShell`

**Files:**
- Modify: `packages/ui/src/components/navigation/AppShell.tsx`
- Create: `packages/ui/src/components/navigation/__tests__/AppShell.test.tsx`

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/AppShell.test.tsx`:

```tsx
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { AppShell } from '../AppShell';

afterEach(cleanup);

describe('AppShell overlay slot', () => {
  it('renders the overlay when given one', () => {
    render(
      <AppShell sidebar={<nav>side</nav>} overlay={<div data-testid="ov">panel</div>}>
        <p>content</p>
      </AppShell>,
    );
    expect(screen.getByTestId('ov')).toBeTruthy();
  });

  it('places the overlay inside the main area, not the sidebar', () => {
    render(
      <AppShell sidebar={<nav data-testid="side">side</nav>} overlay={<div data-testid="ov">panel</div>}>
        <p>content</p>
      </AppShell>,
    );
    expect(screen.getByTestId('side').contains(screen.getByTestId('ov'))).toBe(false);
  });

  it('renders nothing extra when no overlay is given', () => {
    render(<AppShell sidebar={<nav>side</nav>}><p>content</p></AppShell>);
    expect(screen.queryByTestId('ov')).toBeNull();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/AppShell.test.tsx
```

Expected: FAIL — `overlay` is not a prop; `getByTestId('ov')` throws.

- [ ] **Step 3: Add the slot**

In `packages/ui/src/components/navigation/AppShell.tsx`, add to
`AppShellProps`:

```tsx
  /**
   * Rendered inside the main area, which is already `relative`. An overlay
   * positioned `absolute inset-y-0 left-0` therefore starts at the sidebar's
   * right edge at any sidebar width — the sidebar is user-resizable 240-480px
   * and its width lives in React state, so no CSS offset can track it.
   */
  overlay?: ReactNode;
```

and render it as the last child of the main-area div, after `<main>`:

```tsx
        {/* Content */}
        <main className="flex-1 overflow-auto p-6 scroll-smooth">
          {children}
        </main>

        {overlay}
```

Add `overlay` to the destructured parameters.

- [ ] **Step 4: Run test to verify it passes**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/AppShell.test.tsx
```

Expected: PASS — 3 tests.

- [ ] **Step 5: Commit**

```bash
git add packages/ui/src/components/navigation/AppShell.tsx packages/ui/src/components/navigation/__tests__/AppShell.test.tsx
git commit -m "feat(ui): AppShell overlay slot inside the main area

The main area is already relative, so an absolutely positioned overlay starts
at the sidebar's right edge regardless of the sidebar's (resizable) width."
```

---

## Task 6: `ProjectOperationsPanel` shell

Dismissal, focus, layering. No content yet.

**Files:**
- Create: `packages/ui/src/components/navigation/ProjectOperationsPanel.tsx`
- Create: `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`:

```tsx
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { ProjectOperationsPanel } from '../ProjectOperationsPanel';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

const project: ProjectSummary = {
  id: 'p1', name: 'Demo', path: '/tmp/demo', mode: 'standalone',
  status: 'fresh', activity_status: 'active', priority_level: 'none',
  auto_rebuild_enabled: true,
};

function setup(over: Record<string, unknown> = {}) {
  const onClose = vi.fn();
  render(
    <ProjectOperationsPanel
      open
      project={project}
      onClose={onClose}
      onSetActive={vi.fn()}
      onSetPriority={vi.fn()}
      onSetAutoBuild={vi.fn()}
      onArchive={vi.fn()}
      onDelete={vi.fn()}
      {...over}
    />,
  );
  return { onClose };
}

describe('ProjectOperationsPanel shell', () => {
  it('renders nothing when closed', () => {
    setup({ open: false });
    expect(screen.queryByRole('complementary')).toBeNull();
  });

  it('is a labelled non-modal region, not a dialog', () => {
    setup();
    const region = screen.getByRole('complementary', { name: /project operations/i });
    expect(region.getAttribute('aria-modal')).toBeNull();
  });

  it('names the project', () => {
    setup();
    expect(screen.getByText('Demo')).toBeTruthy();
  });

  it('closes on the close button', () => {
    const { onClose } = setup();
    fireEvent.click(screen.getByRole('button', { name: /close project operations/i }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('closes on Escape', () => {
    const { onClose } = setup();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('does NOT close when the canvas behind it is clicked', () => {
    const { onClose } = setup();
    fireEvent.mouseDown(document.body);
    fireEvent.click(document.body);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('layers above the z-40 outside-click catchers and below z-50 modals', () => {
    setup();
    expect(screen.getByRole('complementary').className).toContain('z-[45]');
  });

  it('does not listen for Escape once closed', () => {
    const { onClose } = setup({ open: false });
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).not.toHaveBeenCalled();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
```

Expected: FAIL — `Failed to resolve import "../ProjectOperationsPanel"`.

- [ ] **Step 3: Implement the shell**

Create `packages/ui/src/components/navigation/ProjectOperationsPanel.tsx`:

```tsx
import { useEffect, useRef, type ReactNode } from 'react';
import type { ProjectSummary, PriorityLevel } from '../../types';
import { cn } from '../../lib/utils';
import { X } from 'lucide-react';
import { Button } from '../primitives/Button';

export interface ProjectOperationsPanelProps {
  open: boolean;
  project: ProjectSummary;
  onClose(): void;
  onSetActive(active: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  onSetAutoBuild(enabled: boolean): void;
  onArchive(): void;
  onDelete(purge: boolean): void;
  /** Opens the archeology pre-flight. Absent until Task 11 wires it. */
  onLaunchArcheologyPreflight?(): void;
  className?: string;
}

/**
 * ProjectOperationsPanel
 *
 * The active half of the two-panel left edge. Every control the project row
 * gave up lives here; the row keeps only indicators.
 *
 * Three deliberate choices, each of which the first proposal got wrong:
 *
 *   - **Non-modal.** `role="complementary"`, no aria-modal, no focus trap. The
 *     panel reports live state, so the canvas stays usable behind it.
 *   - **No outside-click dismissal.** Only the close button, Escape, or the
 *     trigger. A panel that dies on any canvas click cannot be watched.
 *   - **`z-[45]`.** Above the z-40 full-screen click catchers
 *     (ArcheologyFreezeBadge, PanelPicker, OpportunitiesPanel), below every
 *     z-50 modal. `z-30` sat underneath all of them.
 *
 * Position is `absolute inset-y-0 left-0` inside AppShell's already-relative
 * main area, so it starts at the sidebar's right edge at any sidebar width.
 */
export function ProjectOperationsPanel({
  open,
  project,
  onClose,
  className,
  children,
}: ProjectOperationsPanelProps & { children?: ReactNode }) {
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  useEffect(() => {
    if (open) headingRef.current?.focus();
  }, [open]);

  if (!open) return null;

  return (
    <aside
      role="complementary"
      aria-label="Project operations"
      className={cn(
        'absolute inset-y-0 left-0 z-[45] w-[22rem] flex flex-col',
        'bg-surface border-r border-border shadow-xl',
        className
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
          <p className="text-xs text-text-muted font-mono truncate mt-0.5" title={project.path}>
            {project.path}
          </p>
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={onClose}
          aria-label="Close project operations"
          className="text-text-muted hover:text-text shrink-0"
        >
          <X className="w-4 h-4" />
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto">{children}</div>
    </aside>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
```

Expected: PASS — 8 tests.

- [ ] **Step 5: Commit**

```bash
git add packages/ui/src/components/navigation/ProjectOperationsPanel.tsx packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
git commit -m "feat(ui): ProjectOperationsPanel shell

Non-modal complementary region at z-[45] — above the z-40 click catchers,
below z-50 modals. Escape and the close button dismiss it; a canvas click does
not, because the panel reports live state."
```

---

## Task 7: Panel content — the controls the row gives up

**Files:**
- Create: `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx`
- Modify: `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`

- [ ] **Step 1: Write the failing tests**

Append to the existing describe block in
`packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`:

```tsx
describe('ProjectOperationsPanel controls', () => {
  it('toggles active', () => {
    const onSetActive = vi.fn();
    render(
      <ProjectOperationsPanel
        open project={project} onClose={vi.fn()}
        onSetActive={onSetActive} onSetPriority={vi.fn()} onSetAutoBuild={vi.fn()}
        onArchive={vi.fn()} onDelete={vi.fn()}
      >
        <ProjectOperationsSections
          project={project}
          onSetActive={onSetActive} onSetPriority={vi.fn()} onSetAutoBuild={vi.fn()}
          onArchive={vi.fn()} onDelete={vi.fn()}
        />
      </ProjectOperationsPanel>,
    );
    fireEvent.click(screen.getByRole('checkbox', { name: /active/i }));
    expect(onSetActive).toHaveBeenCalledWith(false);
  });

  it('offers the three priority levels by name, not a star', () => {
    renderSections();
    expect(screen.getByRole('radio', { name: /standard/i })).toBeTruthy();
    expect(screen.getByRole('radio', { name: /boost/i })).toBeTruthy();
    expect(screen.getByRole('radio', { name: /exclusive/i })).toBeTruthy();
  });

  it('warns that exclusive affects other projects', () => {
    renderSections();
    expect(screen.getByText(/other projects/i)).toBeTruthy();
  });

  it('requires the typed project name before delete is enabled', () => {
    const onDelete = vi.fn();
    renderSections({ onDelete });
    fireEvent.click(screen.getByRole('button', { name: /delete & purge/i }));
    const confirm = screen.getByRole('button', { name: /^delete$/i }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/type the project name/i), { target: { value: 'Demo' } });
    expect((screen.getByRole('button', { name: /^delete$/i }) as HTMLButtonElement).disabled).toBe(false);
    fireEvent.click(screen.getByRole('button', { name: /^delete$/i }));
    expect(onDelete).toHaveBeenCalledWith(true);
  });
});
```

Add at the top of the file, beside the existing imports:

```tsx
import { ProjectOperationsSections } from '../ProjectOperationsPanel.sections';

function renderSections(over: Record<string, unknown> = {}) {
  render(
    <ProjectOperationsSections
      project={project}
      onSetActive={vi.fn()} onSetPriority={vi.fn()} onSetAutoBuild={vi.fn()}
      onArchive={vi.fn()} onDelete={vi.fn()}
      {...over}
    />,
  );
}
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
```

Expected: FAIL — `Failed to resolve import "../ProjectOperationsPanel.sections"`.

- [ ] **Step 3: Implement the sections**

Create `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx`:

```tsx
import { useState, type ReactNode } from 'react';
import type { ProjectSummary, PriorityLevel } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';
import { Checkbox } from '../primitives/Checkbox';

export interface ProjectOperationsSectionsProps {
  project: ProjectSummary;
  onSetActive(active: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  onSetAutoBuild(enabled: boolean): void;
  onArchive(): void;
  onDelete(purge: boolean): void;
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

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="p-4 border-b border-border">
      <h3 className="text-[11px] font-semibold uppercase tracking-wide text-text-subtle mb-3">
        {title}
      </h3>
      {children}
    </section>
  );
}

/**
 * `Checkbox` is a bare `<button role="checkbox">` with an `aria-label` — it has
 * no `label` or `description` props of its own, so the text lives here. `button`
 * is a labelable element, so `<label htmlFor>` activates it on click.
 */
function ControlRow({
  id, label, description, checked, onCheckedChange,
}: {
  id: string;
  label: string;
  description: string;
  checked: boolean;
  onCheckedChange: (v: boolean) => void;
}) {
  return (
    <div className="flex items-start gap-2.5">
      <Checkbox
        id={id}
        size="sm"
        checked={checked}
        onCheckedChange={onCheckedChange}
        aria-label={label}
        className="mt-0.5"
      />
      <label htmlFor={id} className="min-w-0 cursor-pointer">
        <span className="block text-sm text-text">{label}</span>
        <span className="block text-xs text-text-muted">{description}</span>
      </label>
    </div>
  );
}

/**
 * The controls the project row gave up. Each one has an explicit name here
 * instead of the row's overloaded glyphs: the star became three named priority
 * levels, and the bare toggle became a labelled checkbox that says what it does.
 */
export function ProjectOperationsSections({
  project,
  onSetActive,
  onSetPriority,
  onSetAutoBuild,
  onArchive,
  onDelete,
}: ProjectOperationsSectionsProps) {
  const [confirming, setConfirming] = useState(false);
  const [typed, setTyped] = useState('');
  const priority = project.priority_level ?? 'none';

  return (
    <>
      <Section title="Background tasks">
        <div className="flex flex-col gap-3">
          <ControlRow
            id="ops-active"
            label="Active"
            description="Serve this project's index to connected tools."
            checked={project.activity_status === 'active'}
            onCheckedChange={onSetActive}
          />
          <ControlRow
            id="ops-autobuild"
            label="Auto-build on file change"
            description="Re-index automatically when watched files are saved."
            checked={project.auto_rebuild_enabled ?? false}
            onCheckedChange={onSetAutoBuild}
          />
        </div>
      </Section>

      <Section title="Scheduler priority">
        <div role="radiogroup" aria-label="Scheduler priority" className="flex flex-col gap-2">
          {PRIORITIES.map(({ level, label, hint }) => (
            <label key={level} className="flex items-start gap-2 cursor-pointer">
              <input
                type="radio"
                name="priority"
                role="radio"
                aria-label={label}
                checked={priority === level}
                onChange={() => onSetPriority(level)}
                className="mt-1 accent-primary"
              />
              <span className="min-w-0">
                <span className="block text-sm text-text">{label}</span>
                <span className="block text-xs text-text-muted">{hint}</span>
              </span>
            </label>
          ))}
        </div>
      </Section>

      <Section title="Lifecycle">
        <div className="flex flex-col gap-2">
          <Button variant="outline" size="sm" onClick={onArchive} className="justify-start">
            Archive project
          </Button>

          {!confirming ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setConfirming(true)}
              className="justify-start text-destructive border-destructive/40 hover:bg-destructive/10"
            >
              Delete &amp; purge index…
            </Button>
          ) : (
            <div className="flex flex-col gap-2 p-3 rounded-md border border-destructive/40 bg-destructive/5">
              <p className="text-xs text-text-muted">
                This removes the project and its index from disk. It cannot be undone.
              </p>
              <label className="text-xs text-text-muted" htmlFor="purge-confirm">
                Type the project name to confirm
              </label>
              <input
                id="purge-confirm"
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                className="px-2 py-1 text-sm rounded border border-border bg-background text-text"
              />
              <div className="flex gap-2">
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={typed !== project.name}
                  onClick={() => onDelete(true)}
                  className="flex-1"
                >
                  Delete
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => { setConfirming(false); setTyped(''); }}
                  className="flex-1"
                >
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </div>
      </Section>
    </>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
```

Expected: PASS — 12 tests.

- [ ] **Step 5: Export and commit**

Append to `packages/ui/src/components/navigation/index.ts`:

```ts
export { ProjectOperationsPanel } from './ProjectOperationsPanel';
export type { ProjectOperationsPanelProps } from './ProjectOperationsPanel';
export { ProjectOperationsSections } from './ProjectOperationsPanel.sections';
export type { ProjectOperationsSectionsProps } from './ProjectOperationsPanel.sections';
```

```bash
git add packages/ui/src/components/navigation/
git commit -m "feat(ui): operations panel content — named controls, typed delete confirm

The star's three meanings become three named priority levels with an explicit
warning on Exclusive. Delete moves out of the hover row into a typed
confirmation with room to read it."
```

---

## Task 8: Wire the panel into the app

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectList.tsx`
- Modify: `src/prep/dashboard/src/App.tsx:1213-1250`

- [ ] **Step 1: Write the failing test for the trigger**

Create `packages/ui/src/components/navigation/__tests__/ProjectList.trigger.test.tsx`:

```tsx
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { ProjectList } from '../ProjectList';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

const projects: ProjectSummary[] = [
  { id: 'p1', name: 'Alpha', path: '/a', mode: 'standalone', status: 'fresh', activity_status: 'active', priority_level: 'none', auto_rebuild_enabled: false },
  { id: 'p2', name: 'Beta', path: '/b', mode: 'standalone', status: 'pending', activity_status: 'active', priority_level: 'none', auto_rebuild_enabled: true },
];

function setup(over: Record<string, unknown> = {}) {
  const onToggleOperations = vi.fn();
  render(
    <ProjectList
      projects={projects}
      selectedProjectId="p1"
      onProjectSelect={vi.fn()}
      onAddProject={vi.fn()}
      onToggleOperations={onToggleOperations}
      operationsOpen={false}
      {...over}
    />,
  );
  return { onToggleOperations };
}

describe('ProjectList operations trigger', () => {
  it('shows the trigger on the selected row only', () => {
    setup();
    expect(screen.getAllByRole('button', { name: /project operations/i })).toHaveLength(1);
  });

  it('reports expanded state to assistive tech', () => {
    setup({ operationsOpen: true });
    const btn = screen.getByRole('button', { name: /project operations/i });
    expect(btn.getAttribute('aria-expanded')).toBe('true');
  });

  it('calls back with the project id', () => {
    const { onToggleOperations } = setup();
    fireEvent.click(screen.getByRole('button', { name: /project operations/i }));
    expect(onToggleOperations).toHaveBeenCalledWith('p1');
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.trigger.test.tsx
```

Expected: FAIL — no button matching `/project operations/i`.

- [ ] **Step 3: Add the trigger**

In `packages/ui/src/components/navigation/ProjectList.tsx`, add to
`ProjectListProps`:

```tsx
  /** Open/close the operations panel for a project. */
  onToggleOperations?: (projectId: string) => void;
  /** Whether the panel is currently open (drives aria-expanded). */
  operationsOpen?: boolean;
```

add the matching pair to `ProjectListItemProps`:

```tsx
  onToggleOperations?: () => void;
  operationsOpen?: boolean;
```

import the icon:

```tsx
import { FolderPlus, X, Lock, Star, SlidersHorizontal } from 'lucide-react';
```

and render the trigger inside the right-hand action group (`:199`), before the
delete button, visible on the selected row only:

```tsx
              {selected && onToggleOperations && (
                <button
                  onClick={(e) => { e.stopPropagation(); onToggleOperations(); }}
                  aria-label={`Project operations for ${project.name}`}
                  aria-expanded={!!operationsOpen}
                  aria-controls="project-operations-panel"
                  className="p-1 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-colors"
                >
                  <SlidersHorizontal className="w-3.5 h-3.5" />
                </button>
              )}
```

then pass both through in the `projects.map` call:

```tsx
              onToggleOperations={onToggleOperations ? () => onToggleOperations(project.id) : undefined}
              operationsOpen={operationsOpen && project.id === selectedProjectId}
```

Add `id="project-operations-panel"` to the `<aside>` in
`ProjectOperationsPanel.tsx` so `aria-controls` resolves.

- [ ] **Step 4: Run test to verify it passes**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.trigger.test.tsx
```

Expected: PASS — 3 tests.

- [ ] **Step 5: Add two dedicated write paths to `useProjectManager`**

Neither existing handler can serve the panel:

- `handleProjectConfigChange(cfg: ProjectConfig)` (`:510`) takes a **whole**
  config and only sets local state plus `configDirty` — it does not persist.
  Calling `handleSaveConfig()` straight after it reads a **stale**
  `projectConfig` from its own closure (`:508` deps).
- `handleCyclePriority` (`:598`) cycles `none → boost → exclusive → none`. Named
  radios must set a level directly; wiring them to a cycler is a bug.

`handleToggleActive` already establishes the right pattern, and the comment at
`:487-490` records why: config keys with their own semantics get their own write
path, because folding them into `handleSaveConfig` let local drift re-promote
stale values.

In `src/prep/dashboard/src/hooks/useProjectManager.ts`, extract the body of
`handleCyclePriority` into a shared applier and add both handlers:

```ts
  /** Shared by handleCyclePriority and handleSetPriority. */
  const applyPriority = useCallback(async (projectId: string, next: PriorityLevel) => {
    setProjects(prev => prev.map(p => {
      if (p.id === projectId) {
        return { ...p, config: { ...p.config, is_starred: next !== 'none', priority_level: next } as ProjectConfig };
      }
      // Exclusive is singular: taking it clears whoever held it.
      if (next === 'exclusive' && (p.config?.priority_level as PriorityLevel) === 'exclusive') {
        return { ...p, config: { ...p.config, is_starred: false, priority_level: 'none' as PriorityLevel } as ProjectConfig };
      }
      return p;
    }));

    if (projectId === selectedProject?.id) {
      setProjectConfig(prev => ({ ...prev, is_starred: next !== 'none', priority_level: next }));
    } else if (next === 'exclusive' && selectedProject?.config?.priority_level === 'exclusive') {
      setProjectConfig(prev => ({ ...prev, is_starred: false, priority_level: 'none' }));
    }

    try {
      const { project } = await api.getProject(projectId);
      await api.updateProject(projectId, {
        config: { ...(project.config || {}), is_starred: next !== 'none', priority_level: next },
        touch: false,
      });
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t change priority.', 'warning');
      await refreshProjects();
    }
  }, [api, projects, selectedProject, refreshProjects]);

  /** Set a named level directly — what the panel's radios call. */
  const handleSetPriority = useCallback(
    (projectId: string, level: PriorityLevel) => applyPriority(projectId, level),
    [applyPriority],
  );

  /**
   * Arm or disarm the watcher. Its own write path, not handleSaveConfig:
   * handleSaveConfig closes over projectConfig, so a set-then-save in one tick
   * persists the pre-change value.
   */
  const handleSetAutoBuild = useCallback(async (projectId: string, enabled: boolean) => {
    setProjects(prev => prev.map(p => p.id === projectId
      ? { ...p, config: { ...p.config, auto_rebuild: { ...(p.config?.auto_rebuild ?? {}), enabled } } as ProjectConfig }
      : p));
    if (projectId === selectedProject?.id) {
      setProjectConfig(prev => ({ ...prev, auto_rebuild: { ...prev.auto_rebuild, enabled } }));
    }
    try {
      const { project } = await api.getProject(projectId);
      await api.updateProject(projectId, {
        config: { ...(project.config || {}), auto_rebuild: { ...(project.config?.auto_rebuild ?? {}), enabled } },
        touch: false,
      });
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t change auto-build.', 'warning');
      await refreshProjects();
    }
  }, [api, selectedProject, refreshProjects]);
```

Rewrite `handleCyclePriority` to delegate:

```ts
  const handleCyclePriority = useCallback(async (projectId: string) => {
    const cfg = projects.find((p: ProjectListItem) => p.id === projectId)?.config;
    const current: PriorityLevel = (cfg?.priority_level as PriorityLevel | undefined)
      ?? (cfg?.is_starred ? 'boost' : 'none');
    const next: PriorityLevel = current === 'none' ? 'boost' : current === 'boost' ? 'exclusive' : 'none';
    await applyPriority(projectId, next);
  }, [projects, applyPriority]);
```

Add `handleSetPriority` and `handleSetAutoBuild` to the hook's return object
beside `handleCyclePriority`.

- [ ] **Step 6: Wire `App.tsx`**

Add to the `@prep/ui` imports (beside `ProjectList`, `App.tsx:10`):

```tsx
  ProjectOperationsPanel,
  ProjectOperationsSections,
```

Pull the two new handlers out of the `project` hook result (`App.tsx:243`),
beside `handleCyclePriority`:

```tsx
    handleToggleActive, handleToggleStar, handleCyclePriority, handleSetPriority, handleSetAutoBuild,
```

Add panel state beside `sidebarCollapsed` (`App.tsx:129`):

```tsx
  const [operationsOpen, setOperationsOpen] = useState(false)
```

Close the panel when the selected project changes, so it never shows one
project's controls under another's name:

```tsx
  useEffect(() => { setOperationsOpen(false) }, [selectedProjectId])
```

Pass the trigger props into `<ProjectList>` (`App.tsx:1227`):

```tsx
                operationsOpen={operationsOpen}
                onToggleOperations={() => setOperationsOpen((o) => !o)}
```

Add the `overlay` prop to `<AppShell>` (`App.tsx:1213`). Bind the summary once
so the panel and its sections cannot disagree:

```tsx
        overlay={(() => {
          const summary = projectSummaries.find((p) => p.id === selectedProjectId)
          if (!summary || !selectedProjectId) return undefined
          const ops = {
            project: summary,
            onSetActive: (active: boolean) => handleToggleActive(selectedProjectId, active, !isPro),
            onSetPriority: (level: PriorityLevel) => handleSetPriority(selectedProjectId, level),
            onSetAutoBuild: (enabled: boolean) => handleSetAutoBuild(selectedProjectId, enabled),
            onArchive: () => handleArchiveProject(selectedProjectId),
            onDelete: (purge: boolean) => handleDeleteProject(selectedProjectId, purge),
          }
          return (
            <ProjectOperationsPanel open={operationsOpen} onClose={() => setOperationsOpen(false)} {...ops}>
              <ProjectOperationsSections {...ops} />
            </ProjectOperationsPanel>
          )
        })()}
```

Import `PriorityLevel` as a type from `@prep/ui` if it is not already imported.

- [ ] **Step 7: Verify the whole suite and typecheck**

```bash
cd packages/ui && npx vitest run && npx tsc --noEmit -p tsconfig.json
```

Expected: all tests pass; no type errors.

- [ ] **Step 8: Commit**

```bash
git add packages/ui/src/components/navigation/ src/prep/dashboard/src/App.tsx src/prep/dashboard/src/hooks/useProjectManager.ts
git commit -m "feat(ui): wire the operations panel into the shell

Trigger on the selected project row with aria-expanded/aria-controls; panel
rendered through AppShell's overlay slot. Adds handleSetPriority so the named
radios set a level directly instead of cycling."
```

---

## Task 9: Strip the controls off the row

Only now — the controls have a home, so removing them loses nothing.

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectList.tsx`
- Create: `packages/ui/src/components/navigation/__tests__/ProjectList.row.test.tsx`

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/ProjectList.row.test.tsx`:

```tsx
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { ProjectList } from '../ProjectList';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

const projects: ProjectSummary[] = [
  { id: 'p1', name: 'Alpha', path: '/a', mode: 'standalone', status: 'fresh', activity_status: 'active', priority_level: 'boost', auto_rebuild_enabled: true },
  { id: 'p2', name: 'Beta', path: '/b', mode: 'standalone', status: 'pending', activity_status: 'inactive', priority_level: 'none', auto_rebuild_enabled: false },
];

function setup() {
  render(
    <ProjectList
      projects={projects}
      selectedProjectId="p1"
      onProjectSelect={vi.fn()}
      onAddProject={vi.fn()}
      onDeleteProject={vi.fn()}
      onToggleActive={vi.fn()}
      onCyclePriority={vi.fn()}
      onToggleOperations={vi.fn()}
    />,
  );
}

describe('ProjectList row after the inversion', () => {
  it('no longer renders the inline active toggle', () => {
    setup();
    expect(screen.queryAllByRole('switch')).toHaveLength(0);
    expect(screen.queryByTitle(/toggle active status/i)).toBeNull();
  });

  it('no longer renders the inline delete control', () => {
    setup();
    expect(screen.queryByRole('button', { name: /remove project/i })).toBeNull();
  });

  it('renders indicators for every row', () => {
    setup();
    expect(screen.getByRole('img', { name: 'Active' })).toBeTruthy();
    expect(screen.getByRole('img', { name: 'Inactive' })).toBeTruthy();
  });

  it('shows auto-build on the armed project only', () => {
    setup();
    expect(screen.getAllByRole('img', { name: 'Auto-build on' })).toHaveLength(1);
  });

  it('shows build status on the selected row only', () => {
    setup();
    expect(screen.getAllByRole('img', { name: 'Fresh' })).toHaveLength(1);
    expect(screen.queryByRole('img', { name: 'Pending' })).toBeNull();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.row.test.tsx
```

Expected: FAIL — the toggle and the delete button are still rendered; no
indicator images exist.

- [ ] **Step 3: Remove the controls, render the indicators**

In `packages/ui/src/components/navigation/ProjectList.tsx`:

1. Delete the `confirmingDelete` state (`:47`) and the entire
   `confirmingDelete ? (…) : (` branch (`:85-133`), keeping only the former
   else-branch content. Delete now lives in the panel (Task 7).
2. Delete the `<Toggle>` block (`:200-209`) and the `X` delete button
   (`:210-221`).
3. Delete the star `<button>` wrapper (`:145-193`) — priority is now a
   read-only indicator and a named control in the panel.
4. Replace the right-hand action group with the indicators plus the trigger:

```tsx
            <div className="flex items-center gap-1">
              <ProjectRowIndicators project={project} selected={selected} />
              {selected && onToggleOperations && (
                <button
                  onClick={(e) => { e.stopPropagation(); onToggleOperations(); }}
                  aria-label={`Project operations for ${project.name}`}
                  aria-expanded={!!operationsOpen}
                  aria-controls="project-operations-panel"
                  className="p-1 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-colors"
                >
                  <SlidersHorizontal className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
```

5. Import it: `import { ProjectRowIndicators } from './ProjectRowIndicators';`
6. Remove the now-unused imports (`Toggle`, `X`, `Star`) and the now-unused
   props (`onToggleStar`, `onCyclePriority`, `isDeprioritized`,
   `exclusiveProjectId`) from `ProjectListItemProps`. Keep `onDeleteProject`,
   `onArchiveProject`, `onToggleActive` on `ProjectListProps` — `App.tsx`
   still passes them and the panel still needs them.

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd packages/ui && npx vitest run src/components/navigation
```

Expected: PASS — all navigation tests, including the Task 1 token guard.

- [ ] **Step 5: Typecheck the dashboard**

```bash
cd src/prep/dashboard && npx tsc --noEmit -p tsconfig.json
```

Expected: no errors. If `App.tsx` still passes removed props, delete those
lines — they are dead.

- [ ] **Step 6: Commit**

```bash
git add packages/ui/src/components/navigation/ src/prep/dashboard/src/App.tsx
git commit -m "refactor(ui): project row reports state instead of holding controls

The row loses the active toggle, the priority star and the hover delete that
morphed it into a confirmation form. It gains indicators for active,
auto-build and priority; build status shows on the selected row only, because
that is the only row its data is hydrated for."
```

---

## Task 10: Stop the collapsed sidebar unmounting the project list

`App.tsx:1226` unmounts `ProjectList` when collapsed, so a collapsed sidebar
cannot switch projects. With indicators on the row, collapsed is exactly when
the list matters most.

**Files:**
- Modify: `src/prep/dashboard/src/App.tsx:129,1226`
- Modify: `packages/ui/src/components/navigation/ProjectList.tsx`

- [ ] **Step 1: Write the failing test**

Create `packages/ui/src/components/navigation/__tests__/ProjectList.collapsed.test.tsx`:

```tsx
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { ProjectList } from '../ProjectList';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

const projects: ProjectSummary[] = [
  { id: 'p1', name: 'Alpha', path: '/a', mode: 'standalone', status: 'fresh', activity_status: 'active', priority_level: 'none', auto_rebuild_enabled: true },
];

describe('ProjectList collapsed', () => {
  it('still renders a row for every project', () => {
    render(<ProjectList projects={projects} collapsed onProjectSelect={vi.fn()} onAddProject={vi.fn()} />);
    expect(screen.getByRole('button', { name: /alpha/i })).toBeTruthy();
  });

  it('keeps the indicators, which are the whole point of collapsing', () => {
    render(<ProjectList projects={projects} collapsed onProjectSelect={vi.fn()} onAddProject={vi.fn()} />);
    expect(screen.getByRole('img', { name: 'Active' })).toBeTruthy();
    expect(screen.getByRole('img', { name: 'Auto-build on' })).toBeTruthy();
  });

  it('hides the path line when collapsed', () => {
    render(<ProjectList projects={projects} collapsed onProjectSelect={vi.fn()} onAddProject={vi.fn()} />);
    expect(screen.queryByText('/a')).toBeNull();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.collapsed.test.tsx
```

Expected: FAIL — `collapsed` is not a prop and the path still renders.

- [ ] **Step 3: Add a collapsed mode to `ProjectList`**

Add `collapsed?: boolean;` to `ProjectListProps` and
`collapsed?: boolean;` to `ProjectListItemProps`, thread it through the
`projects.map`, and in `ProjectListItem`:

- give the row an accessible name: `aria-label={project.name}` on the wrapper
  `div` that already has `role="button"`;
- when `collapsed`, render the name and the path line conditionally:

```tsx
          {!collapsed && (
            <span className={cn("text-xs text-text-muted truncate block mt-1 relative z-10", isLocked && "opacity-40")}>
              {project.path}
            </span>
          )}
```

- when `collapsed`, hide the name text but keep the indicators:

```tsx
              {!collapsed && (
                <div className="font-medium text-sm truncate max-w-[200px]" title={project.path}>
                  {project.name}
                </div>
              )}
```

- [ ] **Step 4: Run test to verify it passes**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectList.collapsed.test.tsx
```

Expected: PASS — 3 tests.

- [ ] **Step 5: Keep the list mounted and persist the collapse**

In `src/prep/dashboard/src/App.tsx`, replace the `useState` at `:129`:

```tsx
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try { return localStorage.getItem('prep_sidebar_collapsed') === '1' } catch { return false }
  })
  useEffect(() => {
    try { localStorage.setItem('prep_sidebar_collapsed', sidebarCollapsed ? '1' : '0') } catch { /* private mode */ }
  }, [sidebarCollapsed])
```

and replace the conditional at `:1226`:

```tsx
            <ProjectList
              collapsed={sidebarCollapsed}
```

removing the `{!sidebarCollapsed && (` wrapper and its closing `)}`.

- [ ] **Step 6: Verify**

```bash
cd packages/ui && npx vitest run && cd ../../src/prep/dashboard && npx tsc --noEmit -p tsconfig.json
```

Expected: all tests pass; no type errors.

- [ ] **Step 7: Commit**

```bash
git add packages/ui/src/components/navigation/ src/prep/dashboard/src/App.tsx
git commit -m "fix(dashboard): collapsed sidebar keeps the project list

App.tsx unmounted ProjectList when collapsed, so a collapsed sidebar could not
switch projects. It now renders a collapsed row — indicators without the name
or path — and the collapse state persists, as the sidebar width already did."
```

---

## Task 11: The archeology launch affordance

The one genuinely missing piece. `ArcheologyPreflightModal` is exported
(`packages/ui/src/index.ts:313`) and imported nowhere, so nothing in the app can
start a first run. The freeze badge and the wave grid stay where they are
(D-6).

**Files:**
- Modify: `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx`
- Modify: `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`

- [ ] **Step 1: Write the failing test**

Append to `packages/ui/src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx`:

```tsx
describe('archeology launch affordance', () => {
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
    const section = screen.getByText(/reverse-engineering/i).closest('section')!;
    expect(section.textContent).toMatch(/consent/i);
    expect(section.textContent).not.toMatch(/claude|gpt|gemini|opus|sonnet|llama/i);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
```

Expected: FAIL — no button matching `/reverse-engineering/i`.

- [ ] **Step 3: Add the section**

Add `onLaunchArcheologyPreflight?(): void;` to
`ProjectOperationsSectionsProps`, and render between the priority and lifecycle
sections:

```tsx
      {onLaunchArcheologyPreflight && (
        <Section title="Reverse-engineering">
          <p className="text-xs text-text-muted mb-3">
            Decomposes the codebase into architectural clusters and synthesises state
            machines and protocol boundaries. The run is expensive and needs your
            consent first — the pre-flight shows what will be sent, to which endpoint,
            and what it is estimated to cost.
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={onLaunchArcheologyPreflight}
            className="justify-start w-full"
          >
            Reverse-engineering pre-flight…
          </Button>
        </Section>
      )}
```

> **Constraint A1.** This section names no model and shows no estimate. The
> endpoint's `display_name`, the context window and the computed estimate all
> come from `ArcheologyPreflight` and belong to the modal, which already
> renders them correctly. Do not mirror them here — the estimate requires a
> fetch, it can be refused three separate ways (`fits`,
> `locality.satisfied`, `gate.allowed`), and a stale copy in a side panel would
> misreport all three. Never invent a tier name.

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd packages/ui && npx vitest run src/components/navigation/__tests__/ProjectOperationsPanel.test.tsx
```

Expected: PASS.

- [ ] **Step 5: Wire the modal in `App.tsx`**

Import `ArcheologyPreflightModal` from `@prep/ui`, add state:

```tsx
  const [preflightOpen, setPreflightOpen] = useState(false)
  const [preflight, setPreflight] = useState<ArcheologyPreflight | null>(null)
  const [preflightLoading, setPreflightLoading] = useState(false)
```

pass `onLaunchArcheologyPreflight` into `<ProjectOperationsSections>`, having it
set `preflightOpen` and fetch `GET /projects/{id}/archeology/preflight`, and
render the modal at the top level beside the other modals.

> The preflight fetch and `onAuthorize` POST are backend wiring and are
> **outside this plan's scope** — archeology is not fully wired yet. If the API
> client has no `getArcheologyPreflight`, stop here and leave
> `onLaunchArcheologyPreflight` unwired in `App.tsx`: the panel section is
> additive and the affordance is inert until the client exists. Record what was
> missing in the commit body.

- [ ] **Step 6: Commit**

```bash
git add packages/ui/src/components/navigation/ src/prep/dashboard/src/App.tsx
git commit -m "feat(ui): archeology pre-flight affordance in the operations panel

ArcheologyPreflightModal was exported and imported nowhere, so no first run
could be started. The freeze badge and wave grid stay where they are — they
must remain visible while the panel is shut. A1: this surface names no model
and duplicates no estimate."
```

---

## Task 12: Storybook stories

S8 (README decision log, 2026-09-08) makes Storybook the spec home for new
components.

**Files:**
- Create: `packages/ui/src/stories/navigation/ProjectRowIndicators.stories.tsx`
- Create: `packages/ui/src/stories/navigation/ProjectOperationsPanel.stories.tsx`

- [ ] **Step 1: Read the house pattern**

```bash
sed -n '1,40p' packages/ui/src/components/navigation/SidebarPipelineQueue.stories.tsx
```

Match its `Meta`/`StoryObj` shape, title prefix and decorator style.

- [ ] **Step 2: Write `ProjectRowIndicators.stories.tsx`**

One story per indicator state, so the vocabulary is reviewable in one screen:
`Active`, `Inactive`, `Locked`, `AutoBuildArmed`, `Boosted`, `Exclusive`,
`SelectedWithBuildStatus`, and `FreshProject` — a project with no index, no
history and no snapshot, which is the empty case the brief called out and the
proposal omitted.

- [ ] **Step 3: Write `ProjectOperationsPanel.stories.tsx`**

Stories: `Open`, `Closed`, `LockedProject`, `DeleteConfirmation` (with the
typed-confirm visible), `WithArcheology`.

- [ ] **Step 4: Verify Storybook builds**

```bash
cd packages/ui && npx storybook build --quiet 2>&1 | tail -5
```

Expected: build completes without errors.

- [ ] **Step 8: Commit**

```bash
git add packages/ui/src/stories/navigation/
git commit -m "docs(ui): Storybook stories for the row indicators and operations panel

Per S8. The indicator stories double as the vocabulary spec, including the
empty case — a fresh project with no index, history or snapshot."
```

---

## Final verification

- [ ] **Full suite**

```bash
cd packages/ui && npx vitest run
```

Expected: 23 pre-existing files still green, plus the new navigation and status
tests. Baseline was 311 passing; nothing may regress.

- [ ] **Typecheck both workspaces**

```bash
cd packages/ui && npx tsc --noEmit -p tsconfig.json
cd ../../src/prep/dashboard && npx tsc --noEmit -p tsconfig.json
```

- [ ] **Run the app and look at it**

```bash
npm run dev
```

Check by hand, because no test covers these: the panel starts at the sidebar's
right edge after dragging the sidebar to both extremes; the canvas does not
reflow when the panel opens; a canvas click does *not* dismiss the panel;
`Escape` does; the panel sits above the freeze-badge popover's catcher rather
than beneath it; collapsing the sidebar keeps the rows and their indicators.

---

## Out of scope, deliberately

- **The queue and the AI gateway.** `SidebarPipelineQueue` and
  `SidebarAIGateway` reach `ProjectList` as `beforeActions` and render in a
  pinned block below the list (`ProjectList.tsx:280-284`). Nothing in this plan
  touches that seam. **Correction for the tracker:** TODO S1c lists
  `ProjectList.beforeActions` as dead code "when queue moves" — the queue is
  not moving, so `beforeActions` is load-bearing and must not be removed.
- **S1a, the grid defect.** `DashboardGrid.tsx:34` `useState(1200)` and `:93`
  `overflow-x-hidden` are the real 1280px clipping fix and are independent of
  the left edge. The proposal claimed this work fixes it; it does not. Keep it
  its own row.
- **Zone 1's git branch, commit SHA and remote-sync pill**, and **Zone 4's MCP
  client list.** No fields, no endpoints, no types exist for any of them.
- **The `--z-*` token scale.** Dead and disagreeing with real usage. Leave it.
- **Backend archeology wiring.** Not fully wired; Task 11 stops at the UI
  affordance.
