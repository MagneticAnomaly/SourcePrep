import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { RebuildRollbackConfirmation } from '../RebuildRollbackConfirmation';
import { ApiClientError } from '../../../api/errors';
import type { ApiClient } from '../../../api/client';

type RollbackClient = Pick<ApiClient, 'rebuildRollbackPreview' | 'confirmRebuildRollback'>;
type Deferred<T> = {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (cause: unknown) => void;
};

function deferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  let reject!: (cause: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function preview(attemptId: string, filename: string): Awaited<ReturnType<ApiClient['rebuildRollbackPreview']>> {
  return {
    attempt_id: attemptId,
    files: [filename],
    conflicts: [filename],
    missing_evidence: [],
    missing_checkpoint: false,
  };
}

function rollbackClient(): RollbackClient {
  return {
    rebuildRollbackPreview: vi.fn(),
    confirmRebuildRollback: vi.fn(),
  };
}

function renderConfirmation(apiClient: RollbackClient, projectId = 'proj-1') {
  return render(
    <RebuildRollbackConfirmation
      apiClient={apiClient as ApiClient}
      projectId={projectId}
      actionLabel="Stop"
      actionAriaLabel="Stop rebuild"
    />,
  );
}

afterEach(cleanup);

describe('RebuildRollbackConfirmation', () => {
  it('discards a preview response that arrives after switching projects', async () => {
    const oldPreview = deferred<Awaited<ReturnType<ApiClient['rebuildRollbackPreview']>>>();
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockReturnValue(oldPreview.promise);
    const view = renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    expect(screen.getByRole('button', { name: 'Stop rebuild' })).toBeDisabled();
    view.rerender(
      <RebuildRollbackConfirmation
        apiClient={apiClient as ApiClient}
        projectId="proj-2"
        actionLabel="Stop"
        actionAriaLabel="Stop rebuild"
      />,
    );
    expect(screen.getByRole('button', { name: 'Stop rebuild' })).toBeEnabled();

    await act(async () => oldPreview.resolve(preview('attempt-old', 'old-project.jsonl')));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.queryByText('old-project.jsonl')).not.toBeInTheDocument();
    expect(apiClient.confirmRebuildRollback).not.toHaveBeenCalled();
  });

  it('does not combine a new project ID with an old attempt ID when switching projects', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn()
      .mockResolvedValueOnce(preview('attempt-old', 'old-project.jsonl'))
      .mockResolvedValueOnce(preview('attempt-new', 'new-project.jsonl'));
    apiClient.confirmRebuildRollback = vi.fn().mockResolvedValue({
      stopped: true,
      rollback: { restored: ['new-project.jsonl'], preserved_conflicts: [], complete: true },
    });
    const view = renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    expect(await screen.findByRole('dialog')).toHaveTextContent('old-project.jsonl');
    const confirmBeforeSwitch = screen.getByRole('button', { name: 'Confirm rollback' });

    view.rerender(
      <RebuildRollbackConfirmation
        apiClient={apiClient as ApiClient}
        projectId="proj-2"
        actionLabel="Stop"
        actionAriaLabel="Stop rebuild"
      />,
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    fireEvent.click(confirmBeforeSwitch);
    expect(apiClient.confirmRebuildRollback).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    expect(await screen.findByRole('dialog')).toHaveTextContent('new-project.jsonl');
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));

    await waitFor(() => expect(apiClient.confirmRebuildRollback).toHaveBeenCalledWith('proj-2', 'attempt-new'));
    expect(apiClient.rebuildRollbackPreview).toHaveBeenNthCalledWith(1, 'proj-1');
    expect(apiClient.rebuildRollbackPreview).toHaveBeenNthCalledWith(2, 'proj-2');
  });

  it('discards a late confirmation error and clears busy state after switching projects', async () => {
    const pendingConfirmation = deferred<Awaited<ReturnType<ApiClient['confirmRebuildRollback']>>>();
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue(preview('attempt-old', 'old-project.jsonl'));
    apiClient.confirmRebuildRollback = vi.fn().mockReturnValue(pendingConfirmation.promise);
    const view = renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    await screen.findByRole('dialog');
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));
    expect(screen.getByRole('button', { name: 'Stop rebuild' })).toBeDisabled();
    expect(apiClient.confirmRebuildRollback).toHaveBeenCalledWith('proj-1', 'attempt-old');

    view.rerender(
      <RebuildRollbackConfirmation
        apiClient={apiClient as ApiClient}
        projectId="proj-2"
        actionLabel="Stop"
        actionAriaLabel="Stop rebuild"
      />,
    );
    expect(screen.getByRole('button', { name: 'Stop rebuild' })).toBeEnabled();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await act(async () => pendingConfirmation.reject(new Error('Old confirmation failed')));

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Stop rebuild' })).toBeEnabled();
    expect(apiClient.confirmRebuildRollback).toHaveBeenCalledTimes(1);
  });

  it('ignores a late preview error from the previous project', async () => {
    const oldPreview = deferred<Awaited<ReturnType<ApiClient['rebuildRollbackPreview']>>>();
    const apiClient = rollbackClient();
    const onNoAttempt = vi.fn();
    const onError = vi.fn();
    apiClient.rebuildRollbackPreview = vi.fn().mockReturnValue(oldPreview.promise);
    const view = render(
      <RebuildRollbackConfirmation
        apiClient={apiClient as ApiClient}
        projectId="proj-1"
        actionLabel="Restore prior data"
        onNoAttempt={onNoAttempt}
        onError={onError}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Restore prior data' }));
    view.rerender(
      <RebuildRollbackConfirmation
        apiClient={apiClient as ApiClient}
        projectId="proj-2"
        actionLabel="Restore prior data"
        onNoAttempt={onNoAttempt}
        onError={onError}
      />,
    );

    await act(async () => oldPreview.reject(new Error('Old project failure')));

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(onError).not.toHaveBeenCalled();
    expect(onNoAttempt).not.toHaveBeenCalled();
  });

  it('keeps an incomplete report and requires a fresh preview before retrying', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn()
      .mockResolvedValueOnce(preview('attempt-1', 'changed.jsonl'))
      .mockResolvedValueOnce(preview('attempt-2', 'current.jsonl'));
    apiClient.confirmRebuildRollback = vi.fn().mockRejectedValue(new ApiClientError(
      'Some files could not be restored',
      {
        status: 409,
        code: 'REBUILD_ROLLBACK_INCOMPLETE',
        apiError: {
          code: 'REBUILD_ROLLBACK_INCOMPLETE',
          message: 'Some files could not be restored',
          details: {
            rollback: {
              preserved_conflicts: ['external.jsonl'],
              missing_evidence: ['shared-store.sqlite'],
            },
          },
        },
      },
    ));
    renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    expect(await screen.findByRole('dialog')).toHaveTextContent('changed.jsonl');
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));

    expect(await screen.findByRole('status', { name: 'Incomplete rollback report' })).toHaveTextContent('The barrier remains in place');
    expect(screen.getByRole('alert')).toHaveTextContent('Some files could not be restored');
    expect(screen.getByRole('dialog')).toHaveTextContent('external.jsonl');
    expect(screen.getByRole('dialog')).toHaveTextContent('shared-store.sqlite');
    expect(screen.getByRole('button', { name: 'Confirm rollback' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));
    expect(apiClient.confirmRebuildRollback).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Preview again' }));

    expect(await screen.findByRole('dialog')).toHaveTextContent('current.jsonl');
    expect(screen.queryByRole('status', { name: 'Incomplete rollback report' })).not.toBeInTheDocument();
    expect(apiClient.rebuildRollbackPreview).toHaveBeenNthCalledWith(2, 'proj-1');
    expect(apiClient.confirmRebuildRollback).toHaveBeenCalledTimes(1);
  });

  it('requires a fresh preview after a refused confirmation instead of reusing its attempt', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn()
      .mockResolvedValueOnce(preview('attempt-1', 'first.jsonl'))
      .mockResolvedValueOnce(preview('attempt-2', 'second.jsonl'));
    apiClient.confirmRebuildRollback = vi.fn()
      .mockRejectedValueOnce(new ApiClientError('Rebuild worker is still running', {
        status: 409,
        code: 'REBUILD_ROLLBACK_REFUSED',
      }))
      .mockResolvedValueOnce({
        stopped: true,
        rollback: { restored: ['second.jsonl'], preserved_conflicts: [], complete: true },
      });
    renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    expect(await screen.findByRole('dialog')).toHaveTextContent('first.jsonl');
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Rebuild worker is still running');
    expect(screen.getByRole('button', { name: 'Confirm rollback' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));
    expect(apiClient.confirmRebuildRollback).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: 'Preview again' }));
    expect(await screen.findByRole('dialog')).toHaveTextContent('second.jsonl');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));

    await waitFor(() => expect(apiClient.confirmRebuildRollback).toHaveBeenCalledTimes(2));
    expect(apiClient.confirmRebuildRollback).toHaveBeenNthCalledWith(1, 'proj-1', 'attempt-1');
    expect(apiClient.confirmRebuildRollback).toHaveBeenNthCalledWith(2, 'proj-1', 'attempt-2');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('sends one confirmation per preview even when clicked twice before rendering', async () => {
    const pendingConfirmation = deferred<Awaited<ReturnType<ApiClient['confirmRebuildRollback']>>>();
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue(preview('attempt-1', 'one.jsonl'));
    apiClient.confirmRebuildRollback = vi.fn().mockReturnValue(pendingConfirmation.promise);
    renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    const confirmButton = await screen.findByRole('button', { name: 'Confirm rollback' });
    act(() => {
      confirmButton.click();
      confirmButton.click();
    });

    expect(apiClient.confirmRebuildRollback).toHaveBeenCalledTimes(1);
    await act(async () => pendingConfirmation.resolve({
      stopped: true,
      rollback: { restored: [], preserved_conflicts: [], complete: true },
    }));
  });

  it('shows missing evidence from an incomplete rollback result', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue(preview('attempt-1', 'changed.jsonl'));
    apiClient.confirmRebuildRollback = vi.fn().mockResolvedValue({
      stopped: false,
      rollback: {
        restored: [],
        preserved_conflicts: [],
        missing_evidence: ['concepts: pre-rebuild SQLite rows were not snapshotted'],
        complete: false,
      },
    });
    renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    await screen.findByRole('dialog');
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));

    const report = await screen.findByRole('status', { name: 'Incomplete rollback report' });
    expect(report).toHaveTextContent('concepts: pre-rebuild SQLite rows were not snapshotted');
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirm rollback' })).toBeDisabled();
  });

  it('keeps the new project\'s dialog when the old project\'s confirmation succeeds late', async () => {
    const pendingConfirmation = deferred<Awaited<ReturnType<ApiClient['confirmRebuildRollback']>>>();
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn()
      .mockResolvedValueOnce(preview('attempt-old', 'old-project.jsonl'))
      .mockResolvedValueOnce(preview('attempt-new', 'new-project.jsonl'));
    apiClient.confirmRebuildRollback = vi.fn().mockReturnValue(pendingConfirmation.promise);
    const view = renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    await screen.findByRole('dialog');
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));
    view.rerender(
      <RebuildRollbackConfirmation
        apiClient={apiClient as ApiClient}
        projectId="proj-2"
        actionLabel="Stop"
        actionAriaLabel="Stop rebuild"
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    expect(await screen.findByRole('dialog')).toHaveTextContent('new-project.jsonl');

    await act(async () => pendingConfirmation.resolve({
      stopped: true,
      rollback: { restored: ['old-project.jsonl'], preserved_conflicts: [], complete: true },
    }));

    expect(screen.getByRole('dialog')).toHaveTextContent('new-project.jsonl');
    expect(screen.getByRole('button', { name: 'Confirm rollback' })).toBeEnabled();
    expect(apiClient.confirmRebuildRollback).toHaveBeenCalledTimes(1);
  });

  it('clears an error shown for the previous project when the project changes', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockRejectedValue(new Error('Project A preview failed'));
    const view = renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Project A preview failed');
    view.rerender(
      <RebuildRollbackConfirmation
        apiClient={apiClient as ApiClient}
        projectId="proj-2"
        actionLabel="Stop"
        actionAriaLabel="Stop rebuild"
      />,
    );

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Stop rebuild' })).toBeEnabled();
  });
});
