import { useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { AlertTriangle, Loader2, Microscope, ShieldAlert } from 'lucide-react';
import type { ArcheologyAuthorizeArgs, ArcheologyPreflight } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';
import { Checkbox } from '../primitives/Checkbox';

export interface ArcheologyPreflightModalProps {
  open: boolean;
  /** null while the estimate is being fetched. */
  data: ArcheologyPreflight | null;
  loading: boolean;
  onClose(): void;
  onAuthorize(args: ArcheologyAuthorizeArgs): void;
  /** Fix-it: opens Settings → AI Models at the archeology rows. Shown when no
   *  archeology model is assigned. */
  onAssignModels?(): void;
  className?: string;
}

const CEILING_HEADROOM = 1.5;

function fmt(n: number): string {
  return n.toLocaleString();
}

/**
 * ArcheologyPreflightModal (plan S1)
 *
 * The consent surface. Archeology sends a project's *entire source* to the
 * assigned endpoint — more than any pipeline stage — so this is the one place
 * that has to say, before anything is spent: what will be sent, to which
 * endpoint, how big it is, and what it will cost. Authorize stays disabled
 * until the user has said where the code came from and acknowledged that.
 *
 * Three separate things can refuse a run, and each says so in its own words
 * rather than collapsing into one grey "can't": an unknown context window
 * (which the user can answer inline), a cluster too big for the window, and
 * the model-locality policy.
 *
 * A1: no vendor model name and no price appears here. The endpoint's display
 * name, its window, and a computed token estimate.
 */
export function ArcheologyPreflightModal({
  open,
  data,
  loading,
  onClose,
  onAuthorize,
  onAssignModels,
  className,
}: ArcheologyPreflightModalProps) {
  const [origin, setOrigin] = useState('');
  const [acknowledged, setAcknowledged] = useState(false);
  const [windowInput, setWindowInput] = useState('');
  const [ceilingInput, setCeilingInput] = useState('');

  const suggestedCeiling = useMemo(
    () => (data ? Math.ceil(data.total_input_tokens * CEILING_HEADROOM) : 0),
    [data],
  );

  // Reset the consent every time the modal opens: consent is per run, and a
  // remembered acknowledgement is not consent.
  useEffect(() => {
    if (!open) return;
    setOrigin('');
    setAcknowledged(false);
    setWindowInput('');
    setCeilingInput('');
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        onClose();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const body = loading || !data ? (
    <div
      className="flex items-center gap-2 py-8 justify-center text-sm text-text-muted"
      data-testid="archeology-preflight-loading"
    >
      <Loader2 className="w-4 h-4 animate-spin" />
      Measuring the tree…
    </div>
  ) : (
    <PreflightBody
      data={data}
      origin={origin}
      setOrigin={setOrigin}
      acknowledged={acknowledged}
      setAcknowledged={setAcknowledged}
      windowInput={windowInput}
      setWindowInput={setWindowInput}
      ceilingInput={ceilingInput}
      setCeilingInput={setCeilingInput}
      suggestedCeiling={suggestedCeiling}
      onClose={onClose}
      onAuthorize={onAuthorize}
      onAssignModels={onAssignModels}
    />
  );

  return createPortal(
    <div
      className={cn(
        'fixed inset-0 z-[9999] flex items-center justify-center bg-black/60 backdrop-blur-sm',
        className,
      )}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="mx-4 w-full max-w-2xl max-h-[85vh] overflow-y-auto rounded-lg border border-border bg-surface shadow-2xl animate-in fade-in zoom-in-95 duration-150"
        role="dialog"
        aria-modal="true"
        aria-labelledby="archeology-preflight-title"
        data-testid="archeology-preflight"
      >
        <div className="flex items-start gap-3 p-5 border-b border-border">
          <div className="mt-0.5 shrink-0 rounded-full bg-primary/10 p-2">
            <Microscope className="h-5 w-5 text-primary" />
          </div>
          <div>
            <h3 id="archeology-preflight-title" className="text-sm font-semibold text-text">
              Deep Codebase Archeology
            </h3>
            <p className="text-xs text-text-muted leading-relaxed mt-1">
              This reads every file in the project and sends it to the assigned
              endpoint, one subsystem at a time. It is a one-time snapshot, not
              part of the pipeline.
            </p>
          </div>
        </div>
        {body}
      </div>
    </div>,
    document.body,
  );
}

// ── body ─────────────────────────────────────────────────────────────

interface BodyProps {
  data: ArcheologyPreflight;
  origin: string;
  setOrigin(v: string): void;
  acknowledged: boolean;
  setAcknowledged(v: boolean): void;
  windowInput: string;
  setWindowInput(v: string): void;
  ceilingInput: string;
  setCeilingInput(v: string): void;
  suggestedCeiling: number;
  onClose(): void;
  onAuthorize(args: ArcheologyAuthorizeArgs): void;
  onAssignModels?(): void;
}

function PreflightBody({
  data, origin, setOrigin, acknowledged, setAcknowledged,
  windowInput, setWindowInput, ceilingInput, setCeilingInput,
  suggestedCeiling, onClose, onAuthorize, onAssignModels,
}: BodyProps) {
  const noModel = data.endpoint == null;
  const windowUnknown = data.window_tokens == null;
  const suppliedWindow = Number(windowInput);
  const windowAnswered = !windowUnknown || (Number.isFinite(suppliedWindow) && suppliedWindow > 0);

  const ceiling = ceilingInput === '' ? suggestedCeiling : Number(ceilingInput);
  const ceilingTooLow = !Number.isFinite(ceiling) || ceiling < data.total_input_tokens;

  const localityBlocked = data.locality.required && !data.locality.satisfied;
  // `fits` is false whenever the window is unknown, which the user can answer
  // right here — so an answered window lifts that particular refusal.
  const sizeBlocked = !data.fits && !localityBlocked && !(windowUnknown && windowAnswered);

  const consentGiven = origin.trim().length > 0 && acknowledged;
  const canAuthorize =
    consentGiven && windowAnswered && !ceilingTooLow && !localityBlocked && !sizeBlocked && !noModel;

  return (
    <>
      {/* ── what it will cost ── */}
      <div className="p-5 space-y-4">
        <div className="grid grid-cols-3 gap-3">
          <Stat label="Subsystems" value={fmt(data.clusters.length)} />
          <Stat label="Largest single prompt" value={`${fmt(data.largest_prompt_tokens)} tok`} />
          <Stat
            label="Estimated total"
            value={`${fmt(data.total_input_tokens + data.total_output_tokens)} tok`}
            hint={`${fmt(data.total_input_tokens)} in · ${fmt(data.total_output_tokens)} out`}
          />
        </div>

        {data.endpoint && (
          <p className="text-xs text-text-muted">
            Endpoint <span className="font-medium text-text">{data.endpoint.display_name}</span>
            {data.window_tokens != null && <> · context window {fmt(data.window_tokens)} tokens</>}
            {' · estimates are computed from file sizes, not quoted.'}
          </p>
        )}

        {/* ── the refusals, each in its own words ── */}
        {noModel && (
          <Notice tone="warn" testId="archeology-preflight-no-model" icon={<AlertTriangle className="w-4 h-4" />}>
            No model is assigned to archeology yet. It needs a model with a large context window.
            {onAssignModels && (
              <button
                type="button"
                onClick={onAssignModels}
                data-testid="archeology-preflight-assign"
                className="block mt-1 font-medium underline underline-offset-2 hover:no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-sm"
              >
                Assign an archeology model
              </button>
            )}
          </Notice>
        )}
        {localityBlocked && (
          <Notice tone="error" testId="archeology-preflight-locality" icon={<ShieldAlert className="w-4 h-4" />}>
            {data.locality.detail}
            {data.locality.tasks.length > 0 && (
              <span className="block mt-1 opacity-80">
                Affected: {data.locality.tasks.join(', ')}
              </span>
            )}
          </Notice>
        )}

        {sizeBlocked && (
          <Notice tone="warn" testId="archeology-preflight-fit" icon={<AlertTriangle className="w-4 h-4" />}>
            {data.reason}
            <span className="block mt-1 opacity-80">
              Lower the resolution to merge subsystems, or assign an endpoint with a larger window.
            </span>
          </Notice>
        )}

        {windowUnknown && (
          <label className="block space-y-1">
            <span className="text-xs font-medium text-text">
              This endpoint's context window is unknown
            </span>
            <span className="block text-[11px] text-text-muted">
              Nothing is guessed from the model's name. Enter the window in tokens and the
              estimate will be checked against it.
            </span>
            <input
              type="number"
              min={1}
              value={windowInput}
              onChange={(e) => setWindowInput(e.target.value)}
              placeholder="e.g. 200000"
              data-testid="archeology-preflight-window"
              className="w-48 px-2 py-1 text-xs rounded border border-border bg-background text-text"
            />
          </label>
        )}

        {/* ── the per-subsystem table ── */}
        <div className="border border-border rounded-md overflow-hidden">
          <table className="w-full text-xs">
            <thead className="bg-surface-raised text-text-muted">
              <tr>
                <th className="text-left font-medium px-3 py-1.5">Subsystem</th>
                <th className="text-right font-medium px-3 py-1.5">Files</th>
                <th className="text-right font-medium px-3 py-1.5">Prompt</th>
                <th className="text-right font-medium px-3 py-1.5">Output</th>
              </tr>
            </thead>
            <tbody>
              {data.clusters.map((c) => {
                const oversize = c.parts_needed !== 1;
                return (
                  <tr
                    key={c.cluster_id}
                    data-testid={`archeology-preflight-cluster-${c.cluster_id}`}
                    data-oversize={oversize ? 'true' : 'false'}
                    className={cn('border-t border-border', oversize && 'bg-warning/10')}
                  >
                    <td className="px-3 py-1.5 text-text">
                      {c.name}
                      {oversize && (
                        <span className="ml-2 text-warning font-medium">
                          {c.parts_needed === 0 ? 'does not fit' : `needs ${c.parts_needed} parts`}
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-1.5 text-right text-text-muted">{c.file_count}</td>
                    <td className="px-3 py-1.5 text-right text-text-muted">{fmt(c.prompt_tokens)}</td>
                    <td className="px-3 py-1.5 text-right text-text-muted">{fmt(c.output_tokens)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* ── the ceiling ── */}
        <label className="block space-y-1">
          <span className="text-xs font-medium text-text">Token ceiling</span>
          <span className="block text-[11px] text-text-muted">
            A hard cap on the whole snapshot, carried across resumed attempts. The run stops
            rather than exceed it.
          </span>
          <input
            type="number"
            min={1}
            value={ceilingInput === '' ? String(suggestedCeiling) : ceilingInput}
            onChange={(e) => setCeilingInput(e.target.value)}
            data-testid="archeology-preflight-ceiling"
            className="w-48 px-2 py-1 text-xs rounded border border-border bg-background text-text"
          />
          {ceilingTooLow && (
            <span
              className="block text-[11px] text-error"
              data-testid="archeology-preflight-ceiling-warning"
            >
              Below the estimated input of {fmt(data.total_input_tokens)} tokens — the run could not finish.
            </span>
          )}
        </label>

        {/* ── consent ── */}
        <div className="rounded-md border border-border bg-surface-raised p-3 space-y-2">
          <label className="block space-y-1">
            <span className="text-xs font-medium text-text">Where did this code come from?</span>
            <input
              type="text"
              value={origin}
              onChange={(e) => setOrigin(e.target.value)}
              placeholder="e.g. public GitHub repo, vendor drop, this machine"
              data-testid="archeology-preflight-origin"
              className="w-full px-2 py-1 text-xs rounded border border-border bg-background text-text"
            />
          </label>
          <div className="flex items-start gap-2">
            <Checkbox
              checked={acknowledged}
              onCheckedChange={setAcknowledged}
              id="archeology-ack"
              size="sm"
              aria-label="I understand this sends the project's source to the assigned endpoint"
            />
            {/* No htmlFor: the Checkbox is a <button role="checkbox">, and a
                label pointed at it would fire its own click as well. */}
            <span className="text-[11px] text-text-muted leading-relaxed">
              I understand this sends the project's source to the assigned endpoint, and that
              the origin above is recorded with the snapshot.
            </span>
          </div>
        </div>
      </div>

      <div className="flex justify-end gap-2 p-4 border-t border-border">
        <Button variant="outline" size="sm" onClick={onClose} data-testid="archeology-preflight-cancel">
          Cancel
        </Button>
        <Button
          variant="default"
          size="sm"
          disabled={!canAuthorize}
          data-testid="archeology-preflight-authorize"
          onClick={() =>
            onAuthorize({
              origin: origin.trim(),
              token_ceiling: ceiling,
              resolution: data.resolution,
              ...(windowUnknown ? { window_tokens: suppliedWindow } : {}),
            })
          }
        >
          Authorize and launch archeology
        </Button>
      </div>
    </>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-md border border-border bg-surface-raised px-3 py-2">
      <span className="block text-[11px] text-text-muted">{label}</span>
      <span className="block text-sm font-semibold text-text tabular-nums">{value}</span>
      {hint && <span className="block text-[11px] text-text-muted tabular-nums">{hint}</span>}
    </div>
  );
}

function Notice({
  tone, testId, icon, children,
}: {
  tone: 'warn' | 'error';
  testId: string;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div
      data-testid={testId}
      className={cn(
        'flex items-start gap-2 rounded-md border p-3 text-xs leading-relaxed',
        tone === 'error'
          ? 'border-error/30 bg-error/10 text-error'
          : 'border-warning/30 bg-warning/10 text-warning',
      )}
    >
      <span className="mt-0.5 shrink-0">{icon}</span>
      <span>{children}</span>
    </div>
  );
}
