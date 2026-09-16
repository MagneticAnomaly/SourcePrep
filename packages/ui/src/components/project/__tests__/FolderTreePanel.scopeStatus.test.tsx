import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { FolderTreePanel } from '../FolderTreePanel';
import type { ScopeStatus } from '../../../types';

const status = (state: ScopeStatus['state'], error: string | null = null): ScopeStatus => ({
  state, error,
  pending_adds: 0, pending_removes: 0, pending_changes: 0, total_pending: 0,
  auto_rebuild: true, debounce_ms: 2000, last_rebuild_at: null, stale_since: null, is_stale: false,
});

afterEach(cleanup);

describe('FolderTreePanel — scope embed status', () => {
  it('says it is re-embedding while a scope build is pending or running', () => {
    render(<FolderTreePanel data={[]} bare scopeStatus={status('building')} />);
    expect(screen.getByTestId('scope-embed-status')).toHaveTextContent('Re-embedding selected files');
  });

  it('shows the failure', () => {
    render(<FolderTreePanel data={[]} bare scopeStatus={status('failed', 'boom')} />);
    expect(screen.getByTestId('scope-embed-status')).toHaveTextContent('boom');
  });

  it('shows nothing when idle', () => {
    render(<FolderTreePanel data={[]} bare scopeStatus={status('idle')} />);
    expect(screen.queryByTestId('scope-embed-status')).toBeNull();
  });
});
