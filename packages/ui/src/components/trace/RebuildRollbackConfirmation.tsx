import { useEffect, useRef, useState } from 'react';
import type { ApiClient } from '../../api/client';
import { ApiClientError } from '../../api/errors';

export interface RebuildRollbackConfirmationProps {
  apiClient: ApiClient;
  projectId: string;
  actionLabel: string;
  actionAriaLabel?: string;
  onNoAttempt?: () => void;
  onError?: (message: string) => void;
}

type RollbackPreview = Awaited<ReturnType<ApiClient['rebuildRollbackPreview']>>;

interface PreviewState {
  projectId: string;
  data: RollbackPreview;
}

interface RollbackReport {
  preservedConflicts: string[];
  missingEvidence: string[];
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [];
}

/** Previews and confirms an attempt only for the project that supplied the preview. */
export function RebuildRollbackConfirmation({
  apiClient,
  projectId,
  actionLabel,
  actionAriaLabel,
  onNoAttempt,
  onError,
}: RebuildRollbackConfirmationProps) {
  const [preview, setPreview] = useState<PreviewState | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<RollbackReport | null>(null);
  // Each preview's attempt ID is sent at most once. Whatever the answer,
  // another confirmation needs a fresh preview. The ref guards clicks that
  // land before the disabled state renders; the state renders it.
  const [usedPreview, setUsedPreview] = useState<PreviewState | null>(null);
  const usedPreviewRef = useRef<PreviewState | null>(null);
  const projectRef = useRef(projectId);
  const requestGeneration = useRef(0);
  const callbacks = useRef({ onNoAttempt, onError });
  callbacks.current = { onNoAttempt, onError };

  useEffect(() => {
    projectRef.current = projectId;
    requestGeneration.current += 1;
    setPreview(null);
    setBusy(false);
    setError(null);
    setReport(null);
  }, [projectId]);

  useEffect(() => () => {
    requestGeneration.current += 1;
  }, []);

  const isCurrentRequest = (generation: number, requestedProjectId: string) =>
    generation === requestGeneration.current && projectRef.current === requestedProjectId;

  const reportError = (cause: unknown, fallback: string) => {
    const message = cause instanceof Error ? cause.message : fallback;
    setError(message);
    callbacks.current.onError?.(message);
  };

  const requestPreview = async () => {
    const requestedProjectId = projectId;
    const generation = ++requestGeneration.current;
    setPreview(null);
    setBusy(true);
    setError(null);
    setReport(null);
    try {
      const data = await apiClient.rebuildRollbackPreview(requestedProjectId);
      if (!isCurrentRequest(generation, requestedProjectId)) return;
      if (!data.attempt_id) {
        if (callbacks.current.onNoAttempt) callbacks.current.onNoAttempt();
        else setError('No attempt manifest is available. Prior data cannot be restored safely.');
      } else {
        setPreview({ projectId: requestedProjectId, data });
      }
    } catch (cause) {
      if (isCurrentRequest(generation, requestedProjectId)) {
        reportError(cause, 'Could not inspect this rebuild.');
      }
    } finally {
      if (isCurrentRequest(generation, requestedProjectId)) setBusy(false);
    }
  };

  const confirm = async () => {
    const attemptId = preview?.data.attempt_id;
    if (busy || report || !attemptId || !preview || preview.projectId !== projectId) return;
    if (usedPreviewRef.current === preview) return;
    usedPreviewRef.current = preview;
    setUsedPreview(preview);
    const selectedPreview = { projectId: preview.projectId, attemptId };
    const generation = ++requestGeneration.current;
    setBusy(true);
    setError(null);
    setReport(null);
    try {
      const result = await apiClient.confirmRebuildRollback(
        selectedPreview.projectId,
        selectedPreview.attemptId,
      );
      if (!isCurrentRequest(generation, selectedPreview.projectId)) return;
      if (!result.rollback.complete) {
        setReport({
          preservedConflicts: stringList(result.rollback.preserved_conflicts),
          missingEvidence: stringList(result.rollback.missing_evidence),
        });
      } else {
        setPreview(null);
      }
    } catch (cause) {
      if (!isCurrentRequest(generation, selectedPreview.projectId)) return;
      reportError(cause, 'Rebuild rollback was not completed.');
      if (cause instanceof ApiClientError && (
        cause.code === 'REBUILD_ROLLBACK_INCOMPLETE' || cause.code === 'REBUILD_STOP_INCOMPLETE'
      )) {
        const rollback = cause.apiError?.details?.rollback;
        const details = rollback && typeof rollback === 'object'
          ? rollback as { preserved_conflicts?: unknown; missing_evidence?: unknown }
          : {};
        setReport({
          preservedConflicts: stringList(details.preserved_conflicts),
          missingEvidence: stringList(details.missing_evidence),
        });
      }
    } finally {
      if (isCurrentRequest(generation, selectedPreview.projectId)) setBusy(false);
    }
  };

  const currentPreview = preview?.projectId === projectId ? preview : null;
  const confirmUsed = currentPreview !== null && usedPreview === currentPreview;

  return (
    <>
      <button
        type="button"
        aria-label={actionAriaLabel ?? actionLabel}
        className="rounded border border-current px-2 py-0.5 text-xs hover:bg-current/10 shrink-0"
        onClick={requestPreview}
        disabled={busy}
      >
        {busy && !currentPreview ? 'Checking…' : actionLabel}
      </button>
      {error && <p className="basis-full text-amber-400" role="alert">{error}</p>}
      {currentPreview && (
        <div className="basis-full rounded border border-amber-500/30 bg-amber-500/10 p-3 text-xs" role="dialog" aria-label="Confirm rebuild rollback">
          <p className="font-medium text-amber-300">Stop and restore only this rebuild's files?</p>
          <p className="text-text-muted mt-1">Affected files: {currentPreview.data.files.length}. Untouched files stay as they are.</p>
          {currentPreview.data.conflicts.length > 0 && <p className="text-amber-400 mt-1">Preserved conflicts: {currentPreview.data.conflicts.join(', ')}</p>}
          {currentPreview.data.missing_evidence.length > 0 && <p className="text-amber-400 mt-1">Missing evidence: {currentPreview.data.missing_evidence.join(', ')}</p>}
          {report && (
            <div role="status" aria-label="Incomplete rollback report" className="mt-2 rounded border border-amber-500/30 p-2">
              <p className="text-amber-300">Rollback incomplete. The barrier remains in place. Preview again before retrying.</p>
              {report.preservedConflicts.length > 0 && <p className="text-amber-400 mt-1">Preserved conflicts: {report.preservedConflicts.join(', ')}</p>}
              {report.missingEvidence.length > 0 && <p className="text-amber-400 mt-1">Missing evidence: {report.missingEvidence.join(', ')}</p>}
            </div>
          )}
          <div className="mt-2 flex gap-2">
            <button type="button" disabled={busy || report !== null || confirmUsed} className="px-2 py-1 rounded bg-amber-500/20 text-amber-300" onClick={confirm}>{busy ? 'Stopping…' : 'Confirm rollback'}</button>
            <button type="button" disabled={busy} className="px-2 py-1 rounded border border-text-muted/40" onClick={requestPreview}>Preview again</button>
            <button type="button" disabled={busy} className="px-2 py-1 rounded border border-text-muted/40" onClick={() => setPreview(null)}>Cancel</button>
          </div>
        </div>
      )}
    </>
  );
}
