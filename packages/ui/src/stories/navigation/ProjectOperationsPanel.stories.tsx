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
  onLaunchArcheologyPreflight,
  onRelink,
}: {
  project: ProjectSummary;
  onLaunchArcheologyPreflight?: () => void;
  onRelink?: (path: string, confirm?: boolean) => void | Promise<void>;
}) {
  return (
    <ProjectOperationsSections
      project={project}
      onSetActive={noop}
      onSetAutoBuild={noop}
      onSetPriority={noop}
      onUnarchive={noop}
      onDelete={noop}
      onLaunchArcheologyPreflight={onLaunchArcheologyPreflight}
      onRelink={onRelink}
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
          'An archived project. It can never be the selected row, so this is the only place its lifecycle controls exist. Active is disabled with the reason attached to the control, not merely printed beside it; the way back is Unarchive, which replaces Archive while the project is locked.',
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
        <Sections project={demo} />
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

export const UnlinkedLocation: Story = {
  render: () => {
    const missing: ProjectSummary = {
      ...demo,
      path: '/Volumes/External/MovedVault',
      path_exists: false,
    };
    return (
      <Host>
        <ProjectOperationsPanel open project={missing} onClose={noop}>
          <Sections project={missing} onRelink={noop} />
        </ProjectOperationsPanel>
      </Host>
    );
  },
};

export const UnverifiedRelinkConfirm: Story = {
  render: () => (
    <Host>
      <ProjectOperationsPanel open project={demo} onClose={noop}>
        <Sections
          project={demo}
          onRelink={async (_path, confirm) => {
            if (!confirm) {
              throw { code: 'UNVERIFIED', message: 'No SourcePrep marker found.' };
            }
          }}
        />
      </ProjectOperationsPanel>
    </Host>
  ),
  play: async () => {
    await userEvent.click(screen.getByRole('button', { name: /edit path/i }));
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  },
};

export const PointerMismatchRelinkError: Story = {
  render: () => (
    <Host>
      <ProjectOperationsPanel open project={demo} onClose={noop}>
        <Sections
          project={demo}
          onRelink={async () => {
            throw {
              code: 'POINTER_MISMATCH',
              message: "Target directory carries a marker owned by 'OtherProject'.",
            };
          }}
        />
      </ProjectOperationsPanel>
    </Host>
  ),
  play: async () => {
    await userEvent.click(screen.getByRole('button', { name: /edit path/i }));
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  },
};
