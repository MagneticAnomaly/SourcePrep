import { useEffect, useRef, useState } from 'react';
import type { ApiClient, RebuildRollbackPreview } from '../../api/client';
import { ApiClientError } from '../../api/errors';

export interface RebuildRollbackConfirmationProps {
  apiClient: ApiClient;
  projectId: string;
  actionLabel: string;
  actionAriaLabel?: string;
  /** Called instead of offering anything when the rebuild has no restore record. */
  onNoAttempt?: () => void;
  /**
   * DEC-8 decision D1 for a rebuild with no restore record: the plain Stop
   * or barrier clear. Offered as "Keep current data" in that case.
   */
  onKeepCurrentWithoutAttempt?: () => unknown;
  onError?: (message: string) => void;
}

interface PreviewState {
  projectId: string;
  data: RebuildRollbackPreview;
}

interface RollbackReport {
  preservedConflicts: string[];
  missingEvidence: string[];
  restoreFailures: string[];
  rerunStages: string[];
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [];
}

function reportFrom(value: unknown): RollbackReport {
  const rollback = value && typeof value === 'object' ? (value as Record<string, unknown>) : {};
  return {
    preservedConflicts: stringList(rollback.preserved_conflicts),
    missingEvidence: stringList(rollback.missing_evidence),
    restoreFailures: stringList(rollback.restore_failures),
    rerunStages: stringList(rollback.rerun_stages),
  };
}

/**
 * Previews a rebuild's restore record, then either restores the attempt's
 * files or keeps the current data (decision D1), only ever for the project
 * that supplied the preview.
 */
export function RebuildRollbackConfirmation({
  apiClient,
  projectId,
  actionLabel,
  actionAriaLabel,
  onNoAttempt,
  onKeepCurrentWithoutAttempt,
  onError,
}: RebuildRollbackConfirmationProps) {
  const [preview, setPreview] = useState<PreviewState | null>(null);
  // The project whose preview found no restore record, for that dialog.
  const [noRecordProject, setNoRecordProject] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<RollbackReport | null>(null);
  // Each preview's attempt ID is confirmed at most once. Whatever the
  // answer, another restore needs a fresh preview. The ref guards clicks
  // that land before the disabled state renders; the state renders it.
  const [usedPreview, setUsedPreview] = useState<PreviewState | null>(null);
  const usedPreviewRef = useRef<PreviewState | null>(null);
  // A Keep current data request in flight for this preview.
  const keepingRef = useRef<PreviewState | null>(null);
  const projectRef = useRef(projectId);
  const requestGeneration = useRef(0);
  const callbacks = useRef({ onNoAttempt, onKeepCurrentWithoutAttempt, onError });
  callbacks.current = { onNoAttempt, onKeepCurrentWithoutAttempt, onError };

  useEffect(() => {
    projectRef.current = projectId;
    requestGeneration.current += 1;
    setPreview(null);
    setNoRecordProject(null);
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
    setNoRecordProject(null);
    setBusy(true);
    setError(null);
    setReport(null);
    try {
      const data = await apiClient.rebuildRollbackPreview(requestedProjectId);
      if (!isCurrentRequest(generation, requestedProjectId)) return;
      if (!data.attempt_id) {
        if (callbacks.current.onNoAttempt) callbacks.current.onNoAttempt();
        else if (callbacks.current.onKeepCurrentWithoutAttempt) setNoRecordProject(requestedProjectId);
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
        setReport(reportFrom(result.rollback));
      } else {
        setPreview(null);
      }
    } catch (cause) {
      if (!isCurrentRequest(generation, selectedPreview.projectId)) return;
      reportError(cause, 'Rebuild rollback was not completed.');
      if (cause instanceof ApiClientError && (
        cause.code === 'REBUILD_ROLLBACK_INCOMPLETE' || cause.code === 'REBUILD_STOP_INCOMPLETE'
      )) {
        setReport(reportFrom(cause.apiError?.details?.rollback));
      }
    } finally {
      if (isCurrentRequest(generation, selectedPreview.projectId)) setBusy(false);
    }
  };

  /** Decision D1: end this attempt, restoring nothing, then close. */
  const keepCurrent = async () => {
    const attemptId = preview?.data.attempt_id;
    if (busy || !attemptId || !preview || preview.projectId !== projectId) return;
    if (keepingRef.current === preview) return;
    keepingRef.current = preview;
    const selectedPreview = { projectId: preview.projectId, attemptId };
    const generation = ++requestGeneration.current;
    setBusy(true);
    setError(null);
    try {
      await apiClient.discardRebuildAttempt(selectedPreview.projectId, selectedPreview.attemptId);
      if (!isCurrentRequest(generation, selectedPreview.projectId)) return;
      setPreview(null);
      setReport(null);
    } catch (cause) {
      if (!isCurrentRequest(generation, selectedPreview.projectId)) return;
      keepingRef.current = null;
      reportError(cause, 'The current data could not be kept.');
    } finally {
      if (isCurrentRequest(generation, selectedPreview.projectId)) setBusy(false);
    }
  };

  /** Decision D1 with no restore record: the caller's plain Stop or clear. */
  const keepCurrentWithoutAttempt = async () => {
    const fallback = callbacks.current.onKeepCurrentWithoutAttempt;
    if (busy || !fallback || noRecordProject !== projectId) return;
    const requestedProjectId = projectId;
    const generation = ++requestGeneration.current;
    setBusy(true);
    setError(null);
    try {
      await fallback();
      if (!isCurrentRequest(generation, requestedProjectId)) return;
      setNoRecordProject(null);
    } catch (cause) {
      if (isCurrentRequest(generation, requestedProjectId)) {
        reportError(cause, 'The current data could not be kept.');
      }
    } finally {
      if (isCurrentRequest(generation, requestedProjectId)) setBusy(false);
    }
  };

  const currentPreview = preview?.projectId === projectId ? preview : null;
  const confirmUsed = currentPreview !== null && usedPreview === currentPreview;
  const previewRerun = currentPreview?.data.rerun_stages ?? [];
  const previewInFlight = currentPreview?.data.in_flight ?? [];
  // What the confirmation restores now plus what it restores once the
  // running stage stops; an older daemon without to_restore counts files.
  const filesToRestore = currentPreview
    ? (currentPreview.data.to_restore ?? currentPreview.data.files).length + previewInFlight.length
    : 0;
  const noRecord = noRecordProject === projectId;

  return (
    <>
      <button
        type="button"
        aria-label={actionAriaLabel ?? actionLabel}
        className="rounded border border-current px-2 py-0.5 text-xs hover:bg-current/10 shrink-0"
        onClick={requestPreview}
        disabled={busy}
      >
        {busy && !currentPreview && !noRecord ? 'Checking…' : actionLabel}
      </button>
      {error && <p className="basis-full text-amber-400" role="alert">{error}</p>}
      {noRecord && (
        <div className="basis-full rounded border border-amber-500/30 bg-amber-500/10 p-3 text-xs" role="dialog" aria-label="No rebuild restore record">
          <p className="font-medium text-amber-300">This rebuild's prior data cannot be restored.</p>
          <p className="text-text-muted mt-1">It has no restore record. Keep the current data to stop the rebuild and clear its notice.</p>
          <div className="mt-2 flex gap-2">
            <button type="button" disabled={busy} className="px-2 py-1 rounded bg-amber-500/20 text-amber-300" onClick={keepCurrentWithoutAttempt}>Keep current data</button>
            <button type="button" disabled={busy} className="px-2 py-1 rounded border border-text-muted/40" onClick={() => setNoRecordProject(null)}>Cancel</button>
          </div>
        </div>
      )}
      {currentPreview && (
        <div className="basis-full rounded border border-amber-500/30 bg-amber-500/10 p-3 text-xs" role="dialog" aria-label="Confirm rebuild rollback">
          <p className="font-medium text-amber-300">Restore only this rebuild's files, or keep the current data?</p>
          <p className="text-text-muted mt-1">Files to restore: {filesToRestore}. Untouched files stay as they are.</p>
          {previewInFlight.length > 0 && <p className="text-text-muted mt-1">Restored after the running stage stops: {previewInFlight.join(', ')}</p>}
          {currentPreview.data.conflicts.length > 0 && <p className="text-amber-400 mt-1">Preserved conflicts: {currentPreview.data.conflicts.join(', ')}</p>}
          {currentPreview.data.missing_evidence.length > 0 && <p className="text-amber-400 mt-1">Missing evidence: {currentPreview.data.missing_evidence.join(', ')}</p>}
          {previewRerun.length > 0 && <p className="text-amber-400 mt-1">Cleared data cannot be restored; these stages re-run: {previewRerun.join(', ')}</p>}
          {report && (
            <div role="status" aria-label="Incomplete rollback report" className="mt-2 rounded border border-amber-500/30 p-2">
              <p className="text-amber-300">Rollback incomplete. The barrier remains in place. Preview again before retrying, or keep the current data to finish.</p>
              {report.preservedConflicts.length > 0 && <p className="text-amber-400 mt-1">Preserved conflicts: {report.preservedConflicts.join(', ')}</p>}
              {report.missingEvidence.length > 0 && <p className="text-amber-400 mt-1">Missing evidence: {report.missingEvidence.join(', ')}</p>}
              {report.restoreFailures.length > 0 && <p className="text-amber-400 mt-1">Could not restore: {report.restoreFailures.join(', ')}</p>}
              {report.rerunStages.length > 0 && <p className="text-amber-400 mt-1">These stages re-run on the next run: {report.rerunStages.join(', ')}</p>}
            </div>
          )}
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" disabled={busy || report !== null || confirmUsed} className="px-2 py-1 rounded bg-amber-500/20 text-amber-300" onClick={confirm}>{busy ? 'Stopping…' : 'Confirm rollback'}</button>
            <button type="button" disabled={busy} className="px-2 py-1 rounded border border-amber-500/40 text-amber-300" onClick={keepCurrent}>Keep current data</button>
            <button type="button" disabled={busy} className="px-2 py-1 rounded border border-text-muted/40" onClick={requestPreview}>Preview again</button>
            <button type="button" disabled={busy} className="px-2 py-1 rounded border border-text-muted/40" onClick={() => setPreview(null)}>Cancel</button>
          </div>
        </div>
      )}
    </>
  );
}
