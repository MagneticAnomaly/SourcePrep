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
    // The scrim survive as a positioning host with no fill and no content;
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
