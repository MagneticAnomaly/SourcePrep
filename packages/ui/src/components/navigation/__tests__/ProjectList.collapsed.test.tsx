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
