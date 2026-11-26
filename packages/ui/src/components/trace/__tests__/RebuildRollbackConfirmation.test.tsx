import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { RebuildRollbackConfirmation } from '../RebuildRollbackConfirmation';
import { ApiClientError } from '../../../api/errors';
import type { ApiClient } from '../../../api/client';

type RollbackClient = Pick<ApiClient, 'rebuildRollbackPreview' | 'confirmRebuildRollback' | 'discardRebuildAttempt'>;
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
    discardRebuildAttempt: vi.fn(),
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

  it('offers Keep current data beside Restore and discards the previewed attempt', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue(preview('attempt-1', 'changed.jsonl'));
    apiClient.discardRebuildAttempt = vi.fn().mockResolvedValue({
      stopped: true, discarded: true, barrier_cleared: true, rerun_stages: [],
    });
    renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    await screen.findByRole('dialog', { name: 'Confirm rebuild rollback' });
    fireEvent.click(screen.getByRole('button', { name: 'Keep current data' }));

    await waitFor(() => expect(apiClient.discardRebuildAttempt).toHaveBeenCalledWith('proj-1', 'attempt-1'));
    expect(apiClient.confirmRebuildRollback).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('after an incomplete restore names the stages to re-run and lets Keep current data finish', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue(preview('attempt-1', 'changed.jsonl'));
    apiClient.confirmRebuildRollback = vi.fn().mockRejectedValue(new ApiClientError(
      'Some files were preserved because rollback evidence is incomplete',
      {
        status: 409,
        code: 'REBUILD_ROLLBACK_INCOMPLETE',
        apiError: {
          code: 'REBUILD_ROLLBACK_INCOMPLETE',
          message: 'Some files were preserved because rollback evidence is incomplete',
          details: {
            rollback: {
              preserved_conflicts: [],
              missing_evidence: ['concepts: pre-rebuild SQLite rows were not snapshotted'],
              restore_failures: ['trace_nodes.jsonl'],
              rerun_stages: ['antibodies', 'concepts'],
            },
          },
        },
      },
    ));
    apiClient.discardRebuildAttempt = vi.fn().mockResolvedValue({
      stopped: true, discarded: true, barrier_cleared: true, rerun_stages: ['antibodies', 'concepts'],
    });
    renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    await screen.findByRole('dialog');
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));

    const report = await screen.findByRole('status', { name: 'Incomplete rollback report' });
    expect(report).toHaveTextContent('antibodies, concepts');
    expect(report).toHaveTextContent('trace_nodes.jsonl');
    expect(screen.getByRole('button', { name: 'Confirm rollback' })).toBeDisabled();
    const keep = screen.getByRole('button', { name: 'Keep current data' });
    expect(keep).toBeEnabled();
    fireEvent.click(keep);

    await waitFor(() => expect(apiClient.discardRebuildAttempt).toHaveBeenCalledWith('proj-1', 'attempt-1'));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('with no restore record offers Keep current data through the fallback stop', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue({
      attempt_id: null, files: [], conflicts: [], missing_evidence: [], missing_checkpoint: true,
    });
    const onKeepCurrentWithoutAttempt = vi.fn();
    render(
      <RebuildRollbackConfirmation
        apiClient={apiClient as ApiClient}
        projectId="proj-1"
        actionLabel="Stop"
        actionAriaLabel="Stop rebuild"
        onKeepCurrentWithoutAttempt={onKeepCurrentWithoutAttempt}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    const dialog = await screen.findByRole('dialog', { name: 'No rebuild restore record' });
    expect(dialog).toHaveTextContent('cannot be restored');
    expect(onKeepCurrentWithoutAttempt).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Keep current data' }));

    await waitFor(() => expect(onKeepCurrentWithoutAttempt).toHaveBeenCalledTimes(1));
    expect(apiClient.discardRebuildAttempt).not.toHaveBeenCalled();
    expect(apiClient.confirmRebuildRollback).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('discards a late Keep current data answer after switching projects', async () => {
    const pendingDiscard = deferred<Awaited<ReturnType<ApiClient['discardRebuildAttempt']>>>();
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn()
      .mockResolvedValueOnce(preview('attempt-old', 'old-project.jsonl'))
      .mockResolvedValueOnce(preview('attempt-new', 'new-project.jsonl'));
    apiClient.discardRebuildAttempt = vi.fn().mockReturnValue(pendingDiscard.promise);
    const view = renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    await screen.findByRole('dialog');
    fireEvent.click(screen.getByRole('button', { name: 'Keep current data' }));
    expect(apiClient.discardRebuildAttempt).toHaveBeenCalledWith('proj-1', 'attempt-old');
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

    await act(async () => pendingDiscard.reject(new Error('old discard failed')));

    expect(screen.getByRole('dialog')).toHaveTextContent('new-project.jsonl');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Keep current data' })).toBeEnabled();
  });

  it('keeps the dialog and reports a rollback in progress', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue(preview('attempt-1', 'changed.jsonl'));
    apiClient.discardRebuildAttempt = vi.fn().mockRejectedValue(new ApiClientError(
      'A rebuild rollback is already in progress for this project',
      { status: 409, code: 'REBUILD_ROLLBACK_IN_PROGRESS' },
    ));
    renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    await screen.findByRole('dialog');
    fireEvent.click(screen.getByRole('button', { name: 'Keep current data' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('already in progress');
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('keeps the no-record dialog open and shows the error when the fallback fails', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue({
      attempt_id: null, files: [], conflicts: [], missing_evidence: [], missing_checkpoint: true,
    });
    const onKeepCurrentWithoutAttempt = vi.fn().mockRejectedValue(new ApiClientError(
      'A rebuild rollback is in progress for this project',
      { status: 409, code: 'REBUILD_ROLLBACK_IN_PROGRESS' },
    ));
    render(
      <RebuildRollbackConfirmation
        apiClient={apiClient as ApiClient}
        projectId="proj-1"
        actionLabel="Stop"
        actionAriaLabel="Stop rebuild"
        onKeepCurrentWithoutAttempt={onKeepCurrentWithoutAttempt}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    await screen.findByRole('dialog', { name: 'No rebuild restore record' });
    fireEvent.click(screen.getByRole('button', { name: 'Keep current data' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('rollback is in progress');
    expect(screen.getByRole('dialog', { name: 'No rebuild restore record' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Keep current data' })).toBeEnabled();
  });

  it('counts the files it restores and lists the running stage\'s as restored after it stops', async () => {
    const apiClient = rollbackClient();
    apiClient.rebuildRollbackPreview = vi.fn().mockResolvedValue({
      attempt_id: 'attempt-1',
      files: ['a.jsonl', 'b.jsonl', 'c.jsonl', 'trace_epistemic.jsonl', 'untouched.jsonl'],
      to_restore: ['a.jsonl', 'b.jsonl'],
      in_flight: ['trace_epistemic.jsonl'],
      conflicts: ['c.jsonl'],
      missing_evidence: [],
      missing_checkpoint: false,
    });
    renderConfirmation(apiClient);

    fireEvent.click(screen.getByRole('button', { name: 'Stop rebuild' }));
    const dialog = await screen.findByRole('dialog', { name: 'Confirm rebuild rollback' });

    expect(dialog).toHaveTextContent('Files to restore: 3.');
    expect(dialog).not.toHaveTextContent('Affected files');
    expect(dialog).toHaveTextContent('Restored after the running stage stops: trace_epistemic.jsonl');
    expect(dialog).toHaveTextContent('Preserved conflicts: c.jsonl');
  });
});
