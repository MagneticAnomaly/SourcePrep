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
