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
