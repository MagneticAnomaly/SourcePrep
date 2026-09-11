import { AlertTriangle, CheckCircle2, Circle, Layers, Loader2, Network, ScanSearch, Trash2, XCircle } from 'lucide-react';
import type { ArcheologyClusterStatus, ArcheologyStatus } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';

export interface ArcheologyWavesProps {
  status: ArcheologyStatus;
  /** Cancel a running snapshot. Shown only while a subsystem is running. */
  onCancel?: () => void;
  /** Delete the four output files. Shown only once a snapshot is complete. */
  onDiscard?: () => void;
  /** Re-open the pre-flight for a fresh snapshot. */
  onRerun?: () => void;
  className?: string;
}

type WaveState = 'pending' | 'running' | 'complete';

const fmt = (n: number) => n.toLocaleString();

/**
 * ArcheologyWaves (plan S2)
 *
 * What a reverse-engineering project has instead of a 15-stage list. Archeology
 * is not a pipeline stage (addendum A3) — it is three waves over the project's
 * structural clusters:
 *
 *   1. structural decomposition (deterministic, no model)
 *   2. one frontier worker per subsystem
 *   3. Reflexion against the real edge graph, then the coordinator
 *
 * Wave 2 is the only one with per-item progress, so it gets the grid. Waves 1
 * and 3 are single steps and get a line each.
 *
 * A1: the manifest carries the model that produced the snapshot, for
 * provenance. It is never rendered here.
 */
export function ArcheologyWaves({ status, onCancel, onDiscard, onRerun, className }: ArcheologyWavesProps) {
  const clusters = status.clusters ?? [];
  const done = clusters.filter((c) => c.state === 'complete').length;
  const total = status.cluster_count || clusters.length;
  const anyRunning = clusters.some((c) => c.state === 'running');

  const wave1: WaveState = total > 0 ? 'complete' : 'pending';
  const wave2: WaveState = total === 0 ? 'pending' : done >= total ? 'complete' : anyRunning ? 'running' : 'pending';
  const wave3: WaveState = status.reflexion
    ? status.snapshot_complete ? 'complete' : 'running'
    : 'pending';

  const r = status.reflexion;

  return (
    <div className={cn('flex flex-col gap-2 p-3', className)} data-testid="archeology-waves">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ScanSearch className="w-3.5 h-3.5 text-primary" />
          <span className="text-[10px] font-semibold text-text-muted uppercase tracking-wider">
            Deep Archeology
          </span>
          {status.stale && (
            <span
              data-testid="archeology-stale-chip"
              className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium bg-warning/15 text-warning border border-warning/30"
            >
              <AlertTriangle className="w-3 h-3" />
              stale — built from an earlier tree
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          {anyRunning && onCancel && (
            <Button variant="pill" tone="warning" size="sm" onClick={onCancel} data-testid="archeology-cancel">
              Cancel
            </Button>
          )}
          {status.snapshot_complete && onRerun && (
            <Button variant="ghost" size="sm" onClick={onRerun} data-testid="archeology-rerun">
              Re-run…
            </Button>
          )}
          {status.snapshot_complete && onDiscard && (
            <Button variant="ghost" size="sm" onClick={onDiscard} data-testid="archeology-discard">
              <Trash2 className="w-3.5 h-3.5" />
            </Button>
          )}
        </div>
      </div>

      {/* ── Wave 1 ── */}
      <WaveRow
        testId="archeology-wave-1"
        state={wave1}
        icon={<Layers className="w-3.5 h-3.5" />}
        title="Structural decomposition"
        detail={total > 0 ? `${total} subsystem${total === 1 ? '' : 's'}` : 'not yet clustered'}
      />

      {/* ── Wave 2 ── */}
      <WaveRow
        testId="archeology-wave-2"
        state={wave2}
        icon={<ScanSearch className="w-3.5 h-3.5" />}
        title="Subsystem analysis"
        detail={total > 0 ? `${done} of ${total} complete` : 'waiting on decomposition'}
      />
      {clusters.length > 0 && (
        <div className="grid grid-cols-2 lg:grid-cols-3 gap-1.5 pl-6">
          {clusters.map((c) => (
            <ClusterCard key={c.cluster_id} cluster={c} />
          ))}
        </div>
      )}

      {/* ── Wave 3 ── */}
      <WaveRow
        testId="archeology-wave-3"
        state={wave3}
        icon={<Network className="w-3.5 h-3.5" />}
        title="Reflexion and synthesis"
        detail={
          r
            ? `${Math.round((r.convergence_rate ?? 0) * 100)}% of claims verified · ${r.divergences} divergent · ${r.absences} absent · ${status.protocol_count} protocol${status.protocol_count === 1 ? '' : 's'}`
            : 'waiting on subsystem analysis'
        }
      />
    </div>
  );
}

// ── pieces ───────────────────────────────────────────────────────────

function WaveRow({
  testId, state, icon, title, detail,
}: {
  testId: string;
  state: WaveState;
  icon: React.ReactNode;
  title: string;
  detail: string;
}) {
  return (
    <div
      data-testid={testId}
      data-state={state}
      className="flex items-center gap-2 py-1 px-1 rounded hover:bg-surface-raised/50"
    >
      <StateGlyph state={state} />
      <span className="text-text-muted">{icon}</span>
      <span className="text-xs font-medium text-text">{title}</span>
      <span className="text-[11px] text-text-muted ml-auto tabular-nums">{detail}</span>
    </div>
  );
}

function StateGlyph({ state }: { state: WaveState }) {
  if (state === 'complete') return <CheckCircle2 className="w-3.5 h-3.5 text-success shrink-0" />;
  if (state === 'running') return <Loader2 className="w-3.5 h-3.5 text-primary animate-spin shrink-0" />;
  return <Circle className="w-3.5 h-3.5 text-text-muted/50 shrink-0" />;
}

function ClusterCard({ cluster }: { cluster: ArcheologyClusterStatus }) {
  const tone =
    cluster.state === 'complete' ? 'border-success/30 bg-success/5'
      : cluster.state === 'running' ? 'border-primary/40 bg-primary/5'
      : cluster.state === 'failed' ? 'border-error/30 bg-error/5'
      : cluster.state === 'cancelled' ? 'border-warning/30 bg-warning/5'
      : 'border-border bg-surface-raised';

  return (
    <div
      data-testid={`archeology-cluster-card-${cluster.cluster_id}`}
      data-state={cluster.state}
      className={cn('rounded-md border px-2 py-1.5 min-w-0', tone)}
    >
      <div className="flex items-center gap-1.5 min-w-0">
        {cluster.state === 'running' && <Loader2 className="w-3 h-3 text-primary animate-spin shrink-0" />}
        {cluster.state === 'failed' && <XCircle className="w-3 h-3 text-error shrink-0" />}
        <span className="text-[11px] font-medium text-text truncate" title={cluster.name}>
          {cluster.name}
        </span>
      </div>
      <div className="text-[10px] text-text-muted tabular-nums">
        {fmt(cluster.tokens_in)} in · {fmt(cluster.tokens_out)} out
      </div>
      {(cluster.transitions_found > 0 || cluster.workarounds_found > 0) && (
        <div className="text-[10px] text-text-muted">
          {cluster.transitions_found > 0 && <>{cluster.transitions_found} transitions</>}
          {cluster.transitions_found > 0 && cluster.workarounds_found > 0 && ' · '}
          {cluster.workarounds_found > 0 && <>{cluster.workarounds_found} workarounds</>}
        </div>
      )}
    </div>
  );
}
