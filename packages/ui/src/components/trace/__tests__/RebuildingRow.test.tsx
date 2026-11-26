/** Behavioral coverage for rebuild progress and confirmed attempt rollback. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { RebuildingRow } from '../RebuildingRow';
import type { ApiClient } from '../../../api/client';

afterEach(cleanup);

function renderRow(overrides: Partial<Parameters<typeof RebuildingRow>[0]> = {}) {
  return render(
    <RebuildingRow
      scope="sync"
      currentStageIndex={2}
      totalStagesInScope={5}
      currentStageLabel="Fast Catalogue"
      percent={38}
      onStop={vi.fn()}
      {...overrides}
    />,
  );
}

function rollbackClient(): Pick<ApiClient, 'rebuildRollbackPreview' | 'confirmRebuildRollback' | 'discardRebuildAttempt'> {
  return {
    discardRebuildAttempt: vi.fn(),
    rebuildRollbackPreview: vi.fn().mockResolvedValue({
      attempt_id: 'attempt-1',
      files: ['changed.jsonl'],
      conflicts: ['external.jsonl'],
      missing_evidence: [],
      missing_checkpoint: false,
    }),
    confirmRebuildRollback: vi.fn().mockResolvedValue({
      stopped: true,
      rollback: { restored: ['changed.jsonl'], preserved_conflicts: [], complete: true },
    }),
  };
}

describe('RebuildingRow', () => {
  it('renders scope, current stage, and progress for sync', () => {
    renderRow();
    expect(screen.getByText('Rebuilding Sync')).toBeInTheDocument();
    expect(screen.getByText('stage 3/5: Fast Catalogue')).toBeInTheDocument();
    expect(screen.getByText('38%')).toBeInTheDocument();
  });

  it('renders enrichment and all scope labels', () => {
    renderRow({ scope: 'enrichment' });
    expect(screen.getByText('Rebuilding Enrichment')).toBeInTheDocument();
    cleanup();
    renderRow({ scope: 'all' });
    expect(screen.getByText('Rebuilding All')).toBeInTheDocument();
  });

  it('with no attempt restores nothing and offers the plain Stop as Keep current data', async () => {
    const onStop = vi.fn();
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue({ attempt_id: null });
    renderRow({ onStop, apiClient: apiClient as ApiClient, projectId: 'proj-1' });

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));

    const dialog = await screen.findByRole('dialog', { name: 'No rebuild restore record' });
    expect(dialog).toHaveTextContent('cannot be restored');
    expect(onStop).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Keep current data' }));
    await waitFor(() => expect(onStop).toHaveBeenCalledTimes(1));
    expect(apiClient.confirmRebuildRollback).not.toHaveBeenCalled();
    expect(apiClient.discardRebuildAttempt).not.toHaveBeenCalled();
  });

  it('previews conflicts and confirms the same attempt without a second legacy Stop', async () => {
    const onStop = vi.fn();
    const apiClient = rollbackClient();
    renderRow({ onStop, apiClient: apiClient as ApiClient, projectId: 'proj-1' });

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    const dialog = await screen.findByRole('dialog', { name: 'Confirm rebuild rollback' });
    expect(dialog).toHaveTextContent('external.jsonl');
    expect(apiClient.rebuildRollbackPreview).toHaveBeenCalledWith('proj-1');

    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));

    await waitFor(() => expect(apiClient.confirmRebuildRollback).toHaveBeenCalledWith('proj-1', 'attempt-1'));
    expect(onStop).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('cancels preview without modifying the attempt', async () => {
    const apiClient = rollbackClient();
    renderRow({ apiClient: apiClient as ApiClient, projectId: 'proj-1' });
    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    await screen.findByRole('dialog');

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(apiClient.confirmRebuildRollback).not.toHaveBeenCalled();
  });

  it('reports preview errors without invoking legacy rollback', async () => {
    const onStop = vi.fn();
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockRejectedValue(new Error('Could not inspect this rebuild'));
    renderRow({ onStop, apiClient: apiClient as ApiClient, projectId: 'proj-1' });

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not inspect this rebuild');
    expect(onStop).not.toHaveBeenCalled();
  });
});
