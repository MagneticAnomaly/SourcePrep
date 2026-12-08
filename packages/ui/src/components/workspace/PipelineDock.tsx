import type { ReactNode } from 'react';
import {
  Play,
  Pause,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  Loader2,
  ChevronDown,
  ChevronUp,
  ChevronRight,
  ArrowRight,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';
import { Toggle } from '../primitives/Toggle';
import type { PipelineHeadline } from '../trace/stageResolver';

export interface PipelineDockGroupSummary {
  id: 'fast_sync' | 'deep_enrichment' | 'finalize';
  label: 'Fast Sync' | 'Deep Enrichment' | 'Finalize' | string;
  state: 'complete' | 'running' | 'paused' | 'error' | 'warning' | 'idle' | 'disabled';
  detail?: string;
}

export interface PipelineDockProps {
  /** Authoritative headline from `pipelineHeadline()`. */
  headline: PipelineHeadline;
  /** Number of pending stale/untraced files waiting for a pipeline run. */
  pendingCount?: number;
  /** Whether index or trace reports stale state. */
  stale?: boolean;
  indexExists?: boolean;
  traceExists?: boolean;
  /** Controlled Auto-run toggle state. */
  autoRun: boolean;
  onToggleAutoRun: (enabled: boolean) => void;
  /** Single-authority Run / Pause / Resume / Stop action handler. */
  onRunOrPause: () => void;
  runActionDisabled?: boolean;
  /** Whether the 3-column 15-stage drawer is currently expanded. */
  expanded: boolean;
  onExpandedChange: (expanded: boolean) => void;
  /** Rollup summaries for Fast Sync, Deep Enrichment, and Finalize. */
  groups?: PipelineDockGroupSummary[];
  /** Jump to Graph Scope queue when clicking the stale/pending files badge. */
  onOpenQueue?: () => void;
  /** Jump to Process Logs when clicking Inspect logs on an alert. */
  onOpenIncidentLogs?: () => void;
  /** Lock interaction when project is archived/locked. */
  disabled?: boolean;
  /** Mounted `<GraphEnrichmentPipeline horizontalGroups />` rendered inside the expandable drawer. */
  children: ReactNode;
  className?: string;
}

function GroupStatusGlyph({ state }: { state: PipelineDockGroupSummary['state'] }) {
  switch (state) {
    case 'complete':
      return <CheckCircle2 className="w-3.5 h-3.5 text-success-foreground shrink-0" aria-hidden="true" />;
    case 'running':
      return <Loader2 className="w-3.5 h-3.5 text-primary motion-safe:animate-spin shrink-0" aria-hidden="true" />;
    case 'paused':
      return <Pause className="w-3.5 h-3.5 text-warning-foreground shrink-0" aria-hidden="true" />;
    case 'error':
      return <AlertCircle className="w-3.5 h-3.5 text-error-foreground shrink-0" aria-hidden="true" />;
    case 'warning':
      return <AlertTriangle className="w-3.5 h-3.5 text-warning-foreground shrink-0" aria-hidden="true" />;
    default:
      return <span className="w-2 h-2 rounded-full bg-border shrink-0" aria-hidden="true" />;
  }
}

/**
 * PipelineDock
 *
 * Always-visible, default-minified sub-header strip across the top of the stage.
 * Houses `Run / Pause / Resume`, `Auto-run`, live `Fast Sync / Deep Enrichment / Finalize`
 * rollup indicators, and an expandable 3-column drawer containing `<GraphEnrichmentPipeline />`.
 * Keeps children mounted in DOM even when minified so Phase 145 selectors stay deterministic.
 */
export function PipelineDock({
  headline,
  pendingCount = 0,
  stale = false,
  indexExists = true,
  traceExists = true,
  autoRun,
  onToggleAutoRun,
  onRunOrPause,
  runActionDisabled = false,
  expanded,
  onExpandedChange,
  groups,
  onOpenQueue,
  onOpenIncidentLogs,
  disabled = false,
  children,
  className,
}: PipelineDockProps) {
  const isRunning =
    headline.state === 'running' ||
    headline.state === 'queued' ||
    headline.state === 'pausing' ||
    headline.state === 'cancelling';
  const isRebuilding = headline.state === 'rebuilding';
  const isPaused = headline.state === 'paused';
  const isFirstBuild = !indexExists && !traceExists;

  const runLabel = isRebuilding
    ? 'Stop'
    : isRunning
      ? 'Pause'
      : isPaused
        ? 'Resume'
        : isFirstBuild
          ? 'Initialize Index'
          : pendingCount > 0
            ? `Run (${pendingCount})`
            : 'Run';

  const handleRunClick = () => {
    onRunOrPause();
    if (!isRunning && !isRebuilding) {
      onExpandedChange(true);
    }
  };

  return (
    <section
      data-testid="pipeline-dock"
      aria-label="Graph Enrichment"
      className={cn('border-b border-border bg-surface/95 shrink-0', className)}
    >
      {/* Persistent Minified 44px Sub-Header Bar */}
      <div
        data-testid="pipeline-dock-bar"
        className="min-h-[44px] px-5 py-1.5 flex flex-wrap items-center justify-between gap-3"
      >
        {/* Left: Primary Run / Pause CTA + Auto-run switch */}
        <div className="flex items-center gap-3 shrink-0">
          <Button
            type="button"
            size="sm"
            variant={isRunning || isRebuilding ? 'outline' : 'default'}
            disabled={disabled || runActionDisabled}
            onClick={handleRunClick}
            data-testid="pipeline-dock-run-btn"
            className="h-7 px-3 text-xs gap-1.5 tabular-nums"
          >
            {isRunning || isRebuilding ? (
              <Pause className="w-3.5 h-3.5" aria-hidden="true" />
            ) : (
              <Play className="w-3.5 h-3.5" aria-hidden="true" />
            )}
            <span>{runLabel}</span>
          </Button>

          <div
            data-testid="pipeline-dock-autorun"
            className="flex items-center gap-2"
          >
            <Toggle
              id="pipeline-dock-autorun-toggle"
              size="sm"
              checked={autoRun}
              onChange={onToggleAutoRun}
              disabled={disabled}
            />
            <label
              htmlFor="pipeline-dock-autorun-toggle"
              title="Auto-run incremental builds"
              className="text-xs font-medium text-text-muted whitespace-nowrap cursor-pointer select-none"
            >
              Auto-run
            </label>
          </div>
        </div>

        {/* Center: Live Group Rollups + Status / Pending Queue Badge */}
        <div className="flex items-center gap-2.5 flex-wrap min-w-0">
          {groups && groups.length > 0 && (
            <div className="hidden md:flex items-center gap-1 min-w-0">
              {groups.map((g, idx) => (
                <div key={g.id} className="inline-flex items-center gap-1">
                  {idx > 0 && (
                    <ChevronRight className="w-3 h-3 text-text-subtle shrink-0" aria-hidden="true" />
                  )}
                  <button
                    type="button"
                    data-testid={`pipeline-dock-group-${g.id}`}
                    onClick={() => onExpandedChange(!expanded)}
                    title={`${g.label}${g.detail ? ` · ${g.detail}` : ''}`}
                    className={cn(
                      'inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-xs transition-colors',
                      'hover:bg-surface-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                      g.state === 'running'
                        ? 'text-primary font-medium bg-primary/10'
                        : g.state === 'error'
                          ? 'text-error-foreground font-medium'
                          : 'text-text-muted hover:text-text',
                    )}
                  >
                    <GroupStatusGlyph state={g.state} />
                    <span className="whitespace-nowrap">{g.label}</span>
                    {g.detail && (
                      <span className="font-mono text-text-subtle tabular-nums whitespace-nowrap">
                        {g.detail}
                      </span>
                    )}
                  </button>
                </div>
              ))}
            </div>
          )}

          {/* Status or Pending Queue Pill */}
          <div data-testid="pipeline-dock-status" className="flex items-center gap-1.5">
            {isRunning || isRebuilding || isPaused || headline.isAlert ? (
              <>
                <span
                  className={cn(
                    'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border tabular-nums',
                    headline.isAlert
                      ? 'bg-error-muted text-error-foreground border-error/35'
                      : isPaused
                        ? 'bg-warning-muted text-warning-foreground border-warning/35'
                        : 'bg-primary/10 text-primary border-primary/30',
                  )}
                >
                  {headline.isAlert ? (
                    <AlertCircle className="w-3 h-3 shrink-0" aria-hidden="true" />
                  ) : isRunning || isRebuilding ? (
                    <Loader2 className="w-3 h-3 shrink-0 motion-safe:animate-spin" aria-hidden="true" />
                  ) : (
                    <Pause className="w-3 h-3 shrink-0" aria-hidden="true" />
                  )}
                  <span>{headline.label}</span>
                  {headline.detail && <span className="text-text-muted">· {headline.detail}</span>}
                </span>
                {headline.isAlert && onOpenIncidentLogs && (
                  <button
                    type="button"
                    onClick={onOpenIncidentLogs}
                    className="inline-flex items-center gap-1 text-xs font-medium text-error-foreground hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    Inspect logs
                    <ArrowRight className="w-3 h-3" aria-hidden="true" />
                  </button>
                )}
              </>
            ) : pendingCount > 0 || stale ? (
              onOpenQueue ? (
                <button
                  type="button"
                  onClick={onOpenQueue}
                  title="Open Knowledge Scope queue"
                  className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border bg-warning-muted text-warning-foreground border-warning/40 hover:bg-warning/20 transition-colors tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <AlertTriangle className="w-3 h-3 shrink-0" aria-hidden="true" />
                  <span>
                    {pendingCount > 0
                      ? `Stale · ${pendingCount} ${pendingCount === 1 ? 'file' : 'files'} to run`
                      : 'Stale'}
                  </span>
                </button>
              ) : (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border bg-warning-muted text-warning-foreground border-warning/40 tabular-nums">
                  <AlertTriangle className="w-3 h-3 shrink-0" aria-hidden="true" />
                  <span>
                    {pendingCount > 0
                      ? `Stale · ${pendingCount} ${pendingCount === 1 ? 'file' : 'files'} to run`
                      : 'Stale'}
                  </span>
                </span>
              )
            ) : indexExists || traceExists ? (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border bg-success-muted text-success-foreground border-success/35">
                <CheckCircle2 className="w-3 h-3 shrink-0" aria-hidden="true" />
                <span>Fresh</span>
              </span>
            ) : null}
          </div>
        </div>

        {/* Right: Expand / Minify 3-column Drawer Toggle */}
        <button
          type="button"
          data-testid="pipeline-dock-toggle"
          aria-expanded={expanded}
          aria-label={expanded ? 'Minify Graph Enrichment pipeline' : 'Expand Graph Enrichment pipeline'}
          onClick={() => onExpandedChange(!expanded)}
          className={cn(
            'inline-flex items-center gap-1.5 h-7 px-2.5 rounded-md border text-xs font-medium transition-colors shrink-0',
            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
            expanded
              ? 'bg-primary/12 text-primary border-primary/35'
              : 'bg-surface text-text-muted border-border hover:text-text hover:bg-surface-raised',
          )}
        >
          <span>{expanded ? 'Minify' : 'Graph Enrichment'}</span>
          {expanded ? (
            <ChevronUp className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          ) : (
            <ChevronDown className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          )}
        </button>
      </div>

      {/* Expandable Drawer (stays mounted via sr-only when minified) */}
      <div
        data-testid="pipeline-dock-drawer"
        className={cn(
          expanded
            ? 'border-t border-border-subtle bg-background/60 px-5 py-4 max-h-[52vh] overflow-y-auto'
            : 'sr-only',
        )}
      >
        {children}
      </div>
    </section>
  );
}
