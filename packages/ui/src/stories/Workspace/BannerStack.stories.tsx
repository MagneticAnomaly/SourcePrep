import type { Meta, StoryObj } from '@storybook/react';
import { BannerStack } from '../../components/workspace/BannerStack';

const meta: Meta<typeof BannerStack> = {
  title: 'Workspace/BannerStack',
  component: BannerStack,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof BannerStack>;

export const DaemonLostPriority: Story = {
  args: {
    banners: [
      {
        id: 'daemon-lost',
        kind: 'daemon_lost',
        severity: 'error',
        message: 'Connection to local SourcePrep daemon lost. Attempting to reconnect…',
      },
    ],
  },
};

export const StaleDaemonDev: Story = {
  args: {
    banners: [
      {
        id: 'stale-daemon',
        kind: 'stale_daemon',
        severity: 'warning',
        testId: 'stale-daemon-banner',
        message: 'The SourcePrep daemon is running older code than disk (6 files changed). Restart daemon to load them.',
        dismissible: true,
        onDismiss: () => {},
      },
    ],
  },
};

export const MultipleBannersOverflow: Story = {
  args: {
    banners: [
      {
        id: 'limit',
        kind: 'project_limit',
        severity: 'warning',
        message: 'You have 4 projects registered on the Free plan.',
        actionLabel: 'Manage License',
        onAction: () => {},
        dismissible: true,
        onDismiss: () => {},
      },
      {
        id: 'update',
        kind: 'update',
        severity: 'info',
        message: 'SourcePrep 1.5.0 is ready to install.',
        actionLabel: 'Update & Restart',
        onAction: () => {},
        dismissible: true,
        onDismiss: () => {},
      },
      {
        id: 'stale',
        kind: 'stale_daemon',
        severity: 'warning',
        testId: 'stale-daemon-banner',
        message: 'Daemon code stale (3 files changed since start).',
        dismissible: true,
        onDismiss: () => {},
      },
    ],
  },
};

export const EmptyHealthy: Story = {
  args: {
    banners: [],
  },
};
