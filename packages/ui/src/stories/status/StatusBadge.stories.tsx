import type { Meta, StoryObj } from '@storybook/react';
import { StatusBadge } from '../../components/status/StatusBadge';
import type { StatusState } from '../../types';

const meta: Meta<typeof StatusBadge> = {
  title: 'Dashboard/Status/StatusBadge',
  component: StatusBadge,
  tags: ['autodocs'],
  argTypes: {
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
    showLabel: {
      control: 'boolean',
      description: 'Whether to show the status label text',
    },
    labelOverride: {
      control: 'text',
      description: 'Optional label override (e.g. "Swarming" instead of "Building")',
    },
  },
};

export default meta;
type Story = StoryObj<typeof StatusBadge>;

export const Fresh: Story = {
  args: {
    status: 'fresh',
    showLabel: true,
  },
};

export const Stale: Story = {
  args: {
    status: 'stale',
    showLabel: true,
  },
};

export const Building: Story = {
  args: {
    status: 'building',
    showLabel: true,
  },
};

export const Pending: Story = {
  args: {
    status: 'pending',
    showLabel: true,
  },
};

export const Error: Story = {
  args: {
    status: 'error',
    showLabel: true,
  },
};

export const Disabled: Story = {
  args: {
    status: 'disabled',
    showLabel: true,
  },
};

export const Swarming: Story = {
  args: {
    status: 'building',
    showLabel: true,
    labelOverride: 'Swarming',
  },
};

export const AllStates: Story = {
  render: () => (
    <div className="flex flex-wrap gap-2">
      <StatusBadge status="fresh" />
      <StatusBadge status="stale" />
      <StatusBadge status="building" />
      <StatusBadge status="building" labelOverride="Swarming" />
      <StatusBadge status="pending" />
      <StatusBadge status="error" />
      <StatusBadge status="disabled" />
    </div>
  ),
};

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
