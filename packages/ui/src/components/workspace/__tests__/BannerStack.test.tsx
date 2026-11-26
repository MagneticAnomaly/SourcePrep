import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { BannerStack } from '../BannerStack';
import type { WorkspaceBanner } from '../types';

afterEach(cleanup);

describe('BannerStack', () => {
  it('renders nothing when there are no active banners', () => {
    const { container } = render(<BannerStack banners={[]} />);
    expect(container.firstChild).toBeNull();
  });

  it('orders by strict priority (daemon_lost > stale_daemon > update > project_limit) and shows +N more', () => {
    const banners: WorkspaceBanner[] = [
      { id: 'limit', kind: 'project_limit', severity: 'warning', message: 'Project limit reached' },
      { id: 'stale', kind: 'stale_daemon', severity: 'warning', testId: 'stale-daemon-banner', message: 'Daemon code stale' },
      { id: 'lost', kind: 'daemon_lost', severity: 'error', message: 'Daemon connection lost' },
    ];
    render(<BannerStack banners={banners} />);

    // Only highest priority shown initially
    expect(screen.getByRole('alert')).toHaveTextContent('Daemon connection lost');
    expect(screen.queryByTestId('stale-daemon-banner')).toBeNull();

    // Expanding reveals the remaining notices including stale-daemon-banner
    fireEvent.click(screen.getByRole('button', { name: /\+2 more/i }));
    expect(screen.getByTestId('stale-daemon-banner')).toHaveTextContent('Daemon code stale');
    expect(screen.getByText('Project limit reached')).toBeInTheDocument();
  });

  it('fires action and dismiss callbacks cleanly', () => {
    const onAction = vi.fn();
    const onDismiss = vi.fn();
    render(
      <BannerStack
        banners={[
          {
            id: 'upd',
            kind: 'update',
            severity: 'info',
            message: 'Update 1.4.0 available',
            actionLabel: 'Update & Restart',
            onAction,
            dismissible: true,
            onDismiss,
          },
        ]}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Update & Restart' }));
    expect(onAction).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss notice' }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });
});
