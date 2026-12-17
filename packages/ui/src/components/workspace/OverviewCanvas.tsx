import { useState, type FormEvent, type ReactNode } from 'react';
import {
  Search,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  Loader2,
  Pause,
  Play,
  ChevronDown,
  ChevronRight,
  Plug,
  ArrowRight,
  Clock,
  Activity,
  FolderTree,
  ShieldAlert,
  Plus,
  X,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';
import { TOOL_TITLES } from '../console/mcp-display';
import type { ScopeRecord, ScopeSummary } from '../../types';
import type { PipelineHeadline } from '../trace/stageResolver';
import type { AgentActivityData, OverviewFreshnessSummary } from './types';

function formatMcpToolTitle(rawTool: string): string {
  const normalized = rawTool.replace(/^mcp__prep__/, '');
  return TOOL_TITLES[normalized] ?? normalized;
}

export interface OverviewCanvasProps {
  projectName: string;
  headline: PipelineHeadline;
  freshness: OverviewFreshnessSummary;
  agent: AgentActivityData;
  /** Inline slot for `<GraphEnrichmentPipeline />` so `[data-testid="pipeline-panel"]` stays mounted in Overview. */
  pipelineSlot?: ReactNode;
  /** Embedded MCP Setup card (`McpSnippetCard`) shown inside First-Run Onboarding. */
  mcpSnippetSlot?: ReactNode;
  /** Trigger first-run index initialization (routed through `handleBuild` so Gate 1 runs!). */
  onInitializeIndex?: () => void;
  initializing?: boolean;
  /** Quick search jump bar submission -> navigates to Explore > Search. */
  onQuickSearch?: (query: string) => void;
  /** Jump to full Pipeline & Queue view. */
  onOpenPipeline?: () => void;
  /** Trigger pipeline run for pending/stale files directly from Overview. */
  onRunPending?: () => void;
  /** Jump to Inclusive RAG File Tree view. */
  onOpenScope?: () => void;
  /** Open Connect IDE setup (Right Aux Connect tab or Settings > Integrations). */
  onOpenConnectIde?: () => void;
  /** Open Logs / Incident view in Right Aux. */
  onOpenIncidentLogs?: () => void;
  /** Enable Serve over MCP inline when project is not served. */
  onEnableServe?: () => void;
  /** Optional Pause / Resume controls on the active pipeline banner. */
  onPauseOrResume?: () => void;
  /** Named Knowledge Scopes surfaced directly in the Overview Knowledge Scope card. */
  scopes?: ScopeSummary[];
  activeScopeId?: string;
  onSelectScope?: (scopeId: string) => void;
  onCreateScope?: (displayName: string) => Promise<ScopeRecord | null | void> | void;
  className?: string;
}

function formatRelativeTime(epochSecondsOrIso: number | string | null | undefined): string {
  if (epochSecondsOrIso == null) return 'never';
  const ms =
    typeof epochSecondsOrIso === 'number'
      ? epochSecondsOrIso > 1e12
        ? epochSecondsOrIso
        : epochSecondsOrIso * 1000
      : Date.parse(epochSecondsOrIso);
  if (Number.isNaN(ms)) return 'unknown';
  const diffSec = Math.max(0, Math.floor((Date.now() - ms) / 1000));
  if (diffSec < 60) return 'just now';
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

function deriveFreshnessLine(
  freshness: OverviewFreshnessSummary,
  headline: PipelineHeadline,
): { status: 'fresh' | 'stale' | 'active' | 'error' | 'empty'; title: string; detail: string } {
  if (freshness.statusUnreachable) {
    return { status: 'error', title: 'Status unreachable', detail: 'Could not reach local daemon' };
  }
  if (freshness.lastError) {
    return { status: 'error', title: 'Last build failed', detail: freshness.lastError };
  }
  if (
    headline.state === 'running' ||
    headline.state === 'rebuilding' ||
    headline.state === 'queued' ||
    headline.state === 'pausing' ||
    headline.state === 'paused' ||
    headline.state === 'stalled' ||
    headline.state === 'failed'
  ) {
    return {
      status: headline.isAlert ? 'error' : 'active',
      title: headline.label,
      detail: headline.detail ?? 'Pipeline update in progress',
    };
  }
  if (!freshness.indexExists && !freshness.traceExists) {
    return { status: 'empty', title: 'Not indexed', detail: 'Run initial index build to map this codebase' };
  }

  const traceStaleCount = freshness.traceStaleCount ?? freshness.staleCount;
  const ragStaleCount = freshness.ragStaleCount ?? 0;
  const pendingCount = freshness.pendingPipelineCount ?? traceStaleCount + freshness.untracedCount;

  if (freshness.coverageLoading && !freshness.stale && pendingCount === 0) {
    return {
      status: 'active',
      title: 'Scanning repository files…',
      detail: 'Checking modified and untraced files',
    };
  }

  if (!freshness.traceEnabled && !freshness.traceExists) {
    const stale = freshness.stale || freshness.staleCount > 0;
    return {
      status: stale ? 'stale' : 'fresh',
      title: stale ? 'Code index · Stale (Graph off)' : 'Code index · Fresh (Graph off)',
      detail: stale
        ? `${freshness.staleCount} file${freshness.staleCount === 1 ? '' : 's'} changed since last build`
        : `Updated ${formatRelativeTime(freshness.lastBuildAt)}`,
    };
  }

  const hasStale =
    freshness.stale || traceStaleCount > 0 || ragStaleCount > 0 || freshness.untracedCount > 0;
  if (hasStale) {
    let title: string;
    if (traceStaleCount > 0 || freshness.stale || ragStaleCount > 0) {
      title =
        pendingCount > 0
          ? `Repo stale · ${pendingCount} file${pendingCount === 1 ? '' : 's'} to run`
          : 'Index needs update';
    } else {
      title = `${freshness.untracedCount} file${freshness.untracedCount === 1 ? '' : 's'} need pipeline run`;
    }

    const parts: string[] = [];
    if (traceStaleCount > 0) parts.push(`${traceStaleCount} modified`);
    if (freshness.untracedCount > 0) parts.push(`${freshness.untracedCount} untraced`);
    if (ragStaleCount > 0) parts.push(`${ragStaleCount} RAG scope changed`);
    return {
      status: 'stale',
      title,
      detail: parts.length > 0 ? parts.join(' · ') : 'Edits detected since last build',
    };
  }

  const cov = freshness.coveragePct != null ? `${freshness.coveragePct.toFixed(1)}% traced` : 'Up to date';
  return {
    status: 'fresh',
    title: 'Index fresh',
    detail: `${cov} · Updated ${formatRelativeTime(freshness.lastBuildAt)}`,
  };
}

/**
 * OverviewCanvas
 *
 * Workspace home (`max-w-4xl mx-auto`) leading with:
 * 1. Repository & Pipeline Hero (instant staleness + pending file count,
 *    Structural Graph & Deep Enrichment progress bars, pending file preview,
 *    and single-click 15-stage pipeline disclosure).
 * 2. 2-Up Operational Cards: Inclusive RAG File Tree + Agent Supervision (MCP).
 * 3. Quick Search jump bar & Recent Agent Calls.
 */
export function OverviewCanvas({
  projectName,
  headline,
  freshness,
  agent,
  pipelineSlot,
  mcpSnippetSlot,
  onInitializeIndex,
  initializing = false,
  onQuickSearch,
  onOpenPipeline,
  onRunPending,
  onOpenScope,
  onOpenConnectIde,
  onOpenIncidentLogs,
  onEnableServe,
  onPauseOrResume,
  scopes,
  activeScopeId,
  onSelectScope,
  onCreateScope,
  className,
}: OverviewCanvasProps) {
  const isPipelineBusyOrAlert =
    headline.state === 'running' ||
    headline.state === 'rebuilding' ||
    headline.state === 'queued' ||
    headline.state === 'pausing' ||
    headline.state === 'paused' ||
    headline.isAlert;

  const [stagesExpanded, setStagesExpanded] = useState(isPipelineBusyOrAlert);
  const [searchDraft, setSearchDraft] = useState('');
  const [expandedCallIndex, setExpandedCallIndex] = useState<number | null>(null);
  const [creatingScope, setCreatingScope] = useState(false);
  const [newScopeName, setNewScopeName] = useState('');

  const isFirstRun = !freshness.indexExists && !freshness.traceExists && !isPipelineBusyOrAlert;
  const freshSummary = deriveFreshnessLine(freshness, headline);

  const traceStaleCount = freshness.traceStaleCount ?? freshness.staleCount;
  const pendingCount = freshness.pendingPipelineCount ?? traceStaleCount + freshness.untracedCount;
  const totalFiles = freshness.totalFiles ?? 0;
  const tracedFiles = freshness.tracedFiles ?? 0;
  const tracedPct = totalFiles > 0 ? Math.min(100, (tracedFiles / totalFiles) * 100) : 0;
  const modifiedPct =
    totalFiles > 0 ? Math.min(Math.max(0, 100 - tracedPct), (traceStaleCount / totalFiles) * 100) : 0;
  const displayCoveragePct =
    freshness.coveragePct != null ? freshness.coveragePct : totalFiles > 0 ? tracedPct : 0;

  const totalEnrichable = freshness.totalEnrichableNodes ?? 0;
  const enrichedNodes = Math.min(freshness.enrichedNodes ?? 0, totalEnrichable);
  const deepPct = totalEnrichable > 0 ? Math.min(100, Math.round((enrichedNodes / totalEnrichable) * 100)) : 0;

  const pendingPreview = freshness.pendingFilesPreview ?? [];
  const remainingPending = Math.max(0, pendingCount - pendingPreview.length);
  const includedPaths = freshness.includedPathsList ?? [];

  const handleSearchSubmit = (e: FormEvent) => {
    e.preventDefault();
    const q = searchDraft.trim();
    if (!q || !onQuickSearch) return;
    onQuickSearch(q);
  };

  return (
    <div
      data-testid="overview-canvas"
      className={cn('w-full max-w-4xl mx-auto px-6 py-7 space-y-6', className)}
    >
      {/* First-Run 2-Step Onboarding */}
      {isFirstRun && (
        <section
          data-testid="first-run-onboarding"
          aria-label="Get started with SourcePrep"
          className="rounded-xl border border-border bg-surface shadow-sm p-6 space-y-6"
        >
          <div className="space-y-1.5">
            <h2 className="text-lg font-semibold text-text">
              Prepare {projectName} for your AI coding agents
            </h2>
            <p className="text-sm text-text-muted leading-relaxed max-w-2xl">
              Build a local structural graph and semantic index once, then connect Claude Code,
              Cursor, Devin Desktop (Windsurf), or Antigravity over MCP so your agent starts from the whole codebase.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 pt-2 border-t border-border-subtle">
            {/* Step 1: Initialize Index */}
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-text">1. Build local codebase index</h3>
              <p className="text-xs text-text-muted leading-relaxed">
                Maps imports, call chains, symbols, and embeddings locally. Runs gitignore hygiene
                checks automatically before scanning.
              </p>
              {onInitializeIndex && (
                <Button
                  type="button"
                  onClick={onInitializeIndex}
                  loading={initializing}
                  className="h-9 px-4 text-xs"
                  data-testid="first-run-initialize-btn"
                >
                  <Play className="w-3.5 h-3.5 mr-1.5" aria-hidden="true" />
                  Initialize Index
                </Button>
              )}
            </div>

            {/* Step 2: Connect IDE */}
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-text">2. Connect your IDE over MCP</h3>
              <p className="text-xs text-text-muted leading-relaxed">
                One local MCP server exposes <code className="font-mono text-text">prep</code>,{' '}
                <code className="font-mono text-text">prep_search</code>,{' '}
                <code className="font-mono text-text">prep_impact</code>, and{' '}
                <code className="font-mono text-text">prep_audit</code> to every coding agent.
              </p>
              {!mcpSnippetSlot && onOpenConnectIde && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={onOpenConnectIde}
                  className="h-9 px-4 text-xs gap-1.5"
                >
                  <Plug className="w-3.5 h-3.5" aria-hidden="true" />
                  Copy MCP Config
                </Button>
              )}
            </div>
          </div>

          {mcpSnippetSlot && (
            <div className="pt-4 border-t border-border-subtle">{mcpSnippetSlot}</div>
          )}
        </section>
      )}

      {/* Top Hero: Repository & Pipeline Status, Progress Bars & Pending Queue */}
      {!isFirstRun && (
        <section
          data-testid="overview-freshness-card"
          aria-label="Repository freshness and pipeline queue"
          className="rounded-xl border border-border dark:border-primary/45 bg-surface shadow-sm overflow-hidden"
        >
          <div className="p-5 space-y-4">
            {/* Hero Top Row: Status & Primary Actions */}
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2.5">
                  <h2 className="text-sm font-semibold text-text">Graph Enrichment</h2>
                  <span
                    data-testid="overview-freshness-status"
                    className={cn(
                      'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border tabular-nums',
                      freshSummary.status === 'fresh' &&
                        'bg-success-muted text-success-foreground border-success/35',
                      freshSummary.status === 'stale' &&
                        'bg-warning-muted text-warning-foreground border-warning/40',
                      freshSummary.status === 'active' &&
                        'bg-primary/10 text-primary border-primary/30',
                      freshSummary.status === 'error' &&
                        'bg-error-muted text-error-foreground border-error/35',
                      freshSummary.status === 'empty' &&
                        'bg-surface-raised text-text-muted border-border',
                    )}
                  >
                    {freshSummary.status === 'fresh' && (
                      <CheckCircle2 className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                    )}
                    {freshSummary.status === 'stale' && (
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                    )}
                    {freshSummary.status === 'active' && (
                      <Loader2 className="w-3.5 h-3.5 shrink-0 motion-safe:animate-spin" aria-hidden="true" />
                    )}
                    {freshSummary.status === 'error' && (
                      <AlertCircle className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                    )}
                    <span>{freshSummary.title}</span>
                  </span>
                </div>
                <p className="text-xs text-text-muted">
                  {freshSummary.detail}
                  {freshness.lastBuildAt ? ` · Built ${formatRelativeTime(freshness.lastBuildAt)}` : ''}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                {!isPipelineBusyOrAlert && pendingCount > 0 && onRunPending && (
                  <Button
                    type="button"
                    size="sm"
                    onClick={onRunPending}
                    data-testid="overview-run-pending-btn"
                    className="h-8 px-3 text-xs gap-1.5 tabular-nums"
                  >
                    <Play className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Run ({pendingCount})</span>
                  </Button>
                )}

                {headline.isAlert && onOpenIncidentLogs && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={onOpenIncidentLogs}
                    className="h-8 px-2.5 text-xs gap-1 text-error-foreground border-error/35 hover:bg-error-muted"
                  >
                    Inspect logs
                    <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                  </Button>
                )}

                {onPauseOrResume &&
                  (headline.state === 'running' ||
                    headline.state === 'rebuilding' ||
                    headline.state === 'paused') && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={onPauseOrResume}
                      className="h-8 px-2.5 text-xs gap-1"
                    >
                      {headline.state === 'paused' ? (
                        <>
                          <Play className="w-3.5 h-3.5" aria-hidden="true" />
                          Resume
                        </>
                      ) : (
                        <>
                          <Pause className="w-3.5 h-3.5" aria-hidden="true" />
                          Pause
                        </>
                      )}
                    </Button>
                  )}

                {onOpenPipeline && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={onOpenPipeline}
                    data-testid="overview-open-pipeline-btn"
                    className="h-8 px-3 text-xs gap-1.5 tabular-nums"
                  >
                    <Activity className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Graph Scope{pendingCount > 0 ? ` (${pendingCount})` : ''}</span>
                  </Button>
                )}
              </div>
            </div>

            {/* Progress Bars: Bar 1 Structural Graph + Bar 2 Deep LLM Enrichment */}
            {(freshness.traceExists || freshness.traceEnabled) && totalFiles > 0 && (
              <div className="space-y-3 pt-3 border-t border-border-subtle">
                {/* Bar 1: Structural Graph & Embeddings */}
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-medium text-text">
                      Graph Scope
                    </span>
                    <span className="font-mono tabular-nums text-text-muted">
                      {tracedFiles.toLocaleString()}/{totalFiles.toLocaleString()} files traced (
                      <strong className="text-text">{displayCoveragePct.toFixed(1)}%</strong>)
                    </span>
                  </div>
                  <div
                    role="progressbar"
                    aria-label="Structural graph and embeddings coverage"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={Math.round(tracedPct)}
                    data-testid="overview-coverage-bar"
                    className="h-2 rounded-full bg-surface-raised overflow-hidden flex"
                  >
                    {tracedPct > 0 && (
                      <div
                        className="bg-success transition-[width] duration-300"
                        style={{ width: `${tracedPct}%` }}
                      />
                    )}
                    {modifiedPct > 0 && (
                      <div
                        className="bg-warning transition-[width] duration-300"
                        style={{ width: `${modifiedPct}%` }}
                      />
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-text-muted font-mono tabular-nums">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-success" aria-hidden="true" />
                      {tracedFiles.toLocaleString()} traced &amp; embedded
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-warning" aria-hidden="true" />
                      {traceStaleCount.toLocaleString()} stale
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-border" aria-hidden="true" />
                      {freshness.untracedCount.toLocaleString()} untraced
                    </span>
                    {freshness.graphNodes != null && (
                      <span className="text-text-subtle">
                        {freshness.graphNodes.toLocaleString()} graph nodes
                      </span>
                    )}
                  </div>
                </div>

                {/* Bar 2: Deep LLM Enrichment */}
                {totalEnrichable > 0 && (
                  <div className="space-y-1.5 pt-2 border-t border-border-subtle">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="font-medium text-text">Deep Enrichment</span>
                      <span className="font-mono tabular-nums text-text-muted">
                        {enrichedNodes.toLocaleString()}/{totalEnrichable.toLocaleString()} nodes{' '}
                        {freshness.deepComplete ? 'enriched & embedded' : 'enriched'} (
                        <strong className="text-text">{deepPct}%</strong>)
                      </span>
                    </div>
                    <div
                      role="progressbar"
                      aria-label="Deep LLM enrichment progress"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={deepPct}
                      data-testid="overview-deep-bar"
                      className="h-2 rounded-full bg-surface-raised overflow-hidden flex"
                    >
                      {deepPct > 0 && (
                        <div
                          className="bg-primary transition-[width] duration-300"
                          style={{ width: `${deepPct}%` }}
                        />
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Pending Files Preview Strip */}
            {pendingPreview.length > 0 && !stagesExpanded && (
              <div
                data-testid="overview-pending-files"
                className="pt-3 border-t border-border-subtle flex flex-wrap items-center gap-2"
              >
                <span className="text-xs font-medium text-text-muted shrink-0">
                  Queue:
                </span>
                {pendingPreview.map((item) => (
                  <span
                    key={`${item.kind}:${item.path}`}
                    className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md bg-surface-raised border border-border-subtle text-xs font-mono text-text max-w-[240px]"
                    title={`${item.kind === 'stale' ? 'Modified' : 'Untraced'}: ${item.path}`}
                  >
                    {item.kind === 'stale' ? (
                      <span className="w-1.5 h-1.5 rounded-full bg-warning shrink-0" aria-hidden="true" />
                    ) : (
                      <Clock className="w-3 h-3 text-text-muted shrink-0" aria-hidden="true" />
                    )}
                    <span className="truncate">{item.path}</span>
                  </span>
                ))}
                {onOpenPipeline && (
                  <button
                    type="button"
                    onClick={onOpenPipeline}
                    className="text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    {remainingPending > 0 ? `+${remainingPending} more in queue →` : 'View queue →'}
                  </button>
                )}
              </div>
            )}

            {/* Single-Click 15-Stage Pipeline Disclosure Bar (shown only when inline pipelineSlot is provided) */}
            {pipelineSlot && (
              <div className="pt-3 border-t border-border-subtle flex flex-wrap items-center justify-between gap-3">
                <button
                  type="button"
                  onClick={() => setStagesExpanded((v) => !v)}
                  aria-expanded={stagesExpanded}
                  data-testid="overview-toggle-stages-btn"
                  className="inline-flex items-center gap-2 text-xs font-medium text-text hover:text-primary transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                >
                  {stagesExpanded ? (
                    <ChevronDown className="w-4 h-4 text-text-muted shrink-0" aria-hidden="true" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-text-muted shrink-0" aria-hidden="true" />
                  )}
                  <span>{stagesExpanded ? 'Hide 15 stages' : 'Show 15 stages'}</span>
                </button>

                <div className="flex items-center gap-2">
                  <span
                    data-testid="overview-pipeline-headline"
                    className={cn(
                      'inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium border tabular-nums',
                      headline.isAlert
                        ? 'bg-error-muted text-error-foreground border-error/35'
                        : headline.state === 'paused'
                          ? 'bg-warning-muted text-warning-foreground border-warning/35'
                          : headline.state === 'running' ||
                              headline.state === 'rebuilding' ||
                              headline.state === 'queued'
                            ? 'bg-primary/10 text-primary border-primary/30'
                            : 'bg-surface-raised text-text-muted border-border-subtle',
                    )}
                  >
                    <span>{headline.label}</span>
                    {headline.detail && <span className="text-text-muted">· {headline.detail}</span>}
                  </span>
                  {stagesExpanded && (
                    <button
                      type="button"
                      data-testid="overview-close-stages-btn"
                      onClick={() => setStagesExpanded(false)}
                      aria-label="Close 15 stages"
                      title="Close 15 stages"
                      className="inline-flex items-center justify-center w-6 h-6 rounded-md text-text-muted hover:text-text hover:bg-surface-raised transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <X className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Kept mounted (hidden via CSS when collapsed) so Playwright smoke selectors
              like [data-testid="pipeline-panel"] and [data-testid^="pipeline-stage-row-"]
              stay deterministic and open in a single click. */}
          {pipelineSlot && (
            <div
              className={cn(
                'border-t border-border-subtle bg-background/45',
                stagesExpanded ? 'p-4' : 'sr-only',
              )}
            >
              {pipelineSlot}
            </div>
          )}
        </section>
      )}

      {/* Keep pipelineSlot mounted in DOM even during First-Run onboarding */}
      {isFirstRun && pipelineSlot && <div className="sr-only">{pipelineSlot}</div>}

      {/* Middle 2-Up Section: Inclusive RAG File Tree + Agent Supervision (MCP) */}
      <section
        aria-label="RAG scope and agent supervision"
        className="grid grid-cols-1 md:grid-cols-2 gap-5"
      >
        {/* Card 1: Inclusive RAG File Tree */}
        <div
          data-testid="overview-rag-scope-card"
          className="rounded-xl border border-border bg-surface shadow-sm transition-colors hover:border-primary/40 p-5 flex flex-col justify-between gap-4"
        >
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <FolderTree className="w-4 h-4 text-primary shrink-0" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-text truncate">Knowledge Scope</h2>
              </div>
              <span className="px-2 py-0.5 rounded-full bg-surface-raised border border-border-subtle text-xs font-medium text-text-muted shrink-0">
                {freshness.activeScopeName ?? 'Global'}
              </span>
            </div>

            {scopes && scopes.length > 0 && (
              <div className="space-y-2">
                <div data-testid="overview-scope-pills" className="flex flex-wrap items-center gap-1.5">
                  {scopes.map((scope) => {
                    const active = scope.id === (activeScopeId ?? 'global');
                    return (
                      <button
                        key={scope.id}
                        type="button"
                        aria-pressed={active}
                        onClick={() => onSelectScope?.(scope.id)}
                        className={cn(
                          'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs border transition-colors',
                          'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                          active
                            ? 'bg-primary/15 text-primary border-primary/40 font-medium'
                            : 'bg-surface-raised text-text-muted border-border hover:text-text hover:border-primary/35',
                        )}
                      >
                        <span>{scope.display_name}</span>
                        {scope.path_count > 0 && (
                          <span className="font-mono tabular-nums text-[11px] opacity-80">
                            {scope.path_count}
                          </span>
                        )}
                      </button>
                    );
                  })}
                  {onCreateScope && (
                    <button
                      type="button"
                      data-testid="overview-add-scope-btn"
                      onClick={() => setCreatingScope((v) => !v)}
                      className={cn(
                        'inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border border-dashed transition-colors',
                        'border-border text-text-muted hover:text-primary hover:border-primary/50',
                        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                      )}
                    >
                      <Plus className="w-3 h-3" aria-hidden="true" />
                      <span>New Scope</span>
                    </button>
                  )}
                </div>
                {creatingScope && onCreateScope && (
                  <form
                    className="flex items-center gap-1.5"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const trimmed = newScopeName.trim();
                      if (!trimmed) return;
                      void onCreateScope(trimmed);
                      setNewScopeName('');
                      setCreatingScope(false);
                    }}
                  >
                    <input
                      type="text"
                      value={newScopeName}
                      onChange={(e) => setNewScopeName(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Escape') {
                          e.stopPropagation();
                          setCreatingScope(false);
                          setNewScopeName('');
                        }
                      }}
                      autoFocus
                      placeholder="Scope name"
                      aria-label="New scope name"
                      className="flex-1 h-7 px-2 rounded-md border border-border bg-background text-xs text-text placeholder:text-text-subtle focus:outline-none focus:ring-2 focus:ring-primary"
                    />
                    <Button type="submit" size="sm" variant="outline" className="h-7 px-2.5 text-xs">
                      Create
                    </Button>
                  </form>
                )}
              </div>
            )}

            <dl className="grid grid-cols-3 gap-3 pt-2 border-t border-border-subtle text-xs">
              <div>
                <dt className="text-text-subtle">Included paths</dt>
                <dd className="font-mono tabular-nums font-medium text-text mt-0.5">
                  {includedPaths.length}
                </dd>
              </div>
              <div>
                <dt className="text-text-subtle">Chunks indexed</dt>
                <dd className="font-mono tabular-nums font-medium text-text mt-0.5">
                  {freshness.totalChunks != null ? freshness.totalChunks.toLocaleString() : '—'}
                </dd>
              </div>
              <div>
                <dt className="text-text-subtle">Excluded</dt>
                <dd className="font-mono tabular-nums font-medium text-text mt-0.5">
                  {freshness.excludedCount != null ? freshness.excludedCount.toLocaleString() : '0'}
                </dd>
              </div>
            </dl>

            {includedPaths.length > 0 ? (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {includedPaths.slice(0, 5).map((path) => (
                  <span
                    key={path}
                    className="px-2 py-0.5 rounded-md bg-surface-raised border border-border-subtle text-xs font-mono text-text truncate max-w-[180px]"
                    title={path}
                  >
                    {path}
                  </span>
                ))}
                {includedPaths.length > 5 && (
                  <span className="px-2 py-0.5 text-xs font-mono text-text-muted">
                    +{includedPaths.length - 5} more
                  </span>
                )}
              </div>
            ) : (
              <p className="text-xs text-text-muted leading-relaxed">
                No specific paths pinned — select folders or files in Knowledge Scope to focus
                codebase knowledge.
              </p>
            )}
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-border-subtle">
            <span className="text-xs text-text-muted">Path weights &amp; exclusions</span>
            {onOpenScope && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={onOpenScope}
                data-testid="overview-open-rag-tree-btn"
                className="h-8 px-3 text-xs gap-1.5"
              >
                <FolderTree className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Open Knowledge Scope</span>
              </Button>
            )}
          </div>
        </div>

        {/* Card 2: Agent Operations */}
        <div
          data-testid="overview-agent-card"
          className="rounded-xl border border-border bg-surface shadow-sm transition-colors hover:border-primary/40 p-5 flex flex-col justify-between gap-4"
        >
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-text">Agent Operations</h2>
              <span
                className={cn(
                  'inline-flex items-center gap-1.5 text-xs font-medium',
                  agent.served ? 'text-success-foreground' : 'text-warning-foreground',
                )}
              >
                {agent.served ? (
                  <>
                    <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Served over MCP</span>
                  </>
                ) : (
                  <>
                    <ShieldAlert className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>
                      {agent.activityStatus === 'locked' ? 'Locked (archived)' : 'Not served'}
                    </span>
                  </>
                )}
              </span>
            </div>

            {/* Honest stdio recency proxy — NEVER claims a live socket "Connected" state */}
            <p className="text-xs text-text-muted">
              {agent.lastCallAt ? (
                <>
                  Last agent call{' '}
                  <span className="font-mono tabular-nums text-text">
                    {formatRelativeTime(agent.lastCallAt)}
                  </span>
                  {agent.lastClientDisplay ? ` · ${agent.lastClientDisplay}` : ''}
                </>
              ) : (
                'No MCP calls recorded for this project yet.'
              )}
            </p>

            {/* Deterministic alerts: Not served / Empty-search streak */}
            {agent.alerts.length > 0 && (
              <div className="space-y-1.5">
                {agent.alerts.map((alert) => (
                  <div
                    key={alert.id}
                    role="alert"
                    className="flex items-center justify-between gap-2 rounded-md border border-warning/35 bg-warning-muted px-2.5 py-1.5 text-xs text-text"
                  >
                    <span className="flex items-center gap-1.5 min-w-0">
                      <AlertTriangle className="w-3.5 h-3.5 text-warning-foreground shrink-0" aria-hidden="true" />
                      <span className="truncate">{alert.message}</span>
                    </span>
                    {alert.id === 'not_served' && onEnableServe && (
                      <button
                        type="button"
                        onClick={onEnableServe}
                        className="shrink-0 font-medium text-primary hover:underline"
                      >
                        Enable
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}

            <dl className="grid grid-cols-3 gap-3 pt-2 border-t border-border-subtle text-xs">
              <div>
                <dt className="text-text-subtle">Calls (24h)</dt>
                <dd className="font-mono tabular-nums font-medium text-text mt-0.5">
                  {agent.calls24h}
                </dd>
              </div>
              <div>
                <dt className="text-text-subtle">Median latency</dt>
                <dd className="font-mono tabular-nums font-medium text-text mt-0.5">
                  {agent.p50LatencyMs != null
                    ? agent.p50LatencyMs >= 1000
                      ? `${(agent.p50LatencyMs / 1000).toFixed(1)}s`
                      : `${Math.round(agent.p50LatencyMs)}ms`
                    : '—'}
                </dd>
              </div>
              <div>
                <dt className="text-text-subtle">Observations</dt>
                <dd className="font-mono tabular-nums font-medium text-text mt-0.5">
                  {agent.observationsTotal}
                  {agent.observationsStale > 0 && (
                    <span className="text-warning-foreground ml-1">({agent.observationsStale} stale)</span>
                  )}
                </dd>
              </div>
            </dl>
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-border-subtle">
            <span className="text-xs text-text-muted truncate">
              {agent.unattributedCalls && agent.unattributedCalls > 0
                ? `${agent.unattributedCalls} calls missed project routing`
                : 'Local stdio & SSE telemetry'}
            </span>
            {onOpenConnectIde && (
              <button
                type="button"
                onClick={onOpenConnectIde}
                className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded shrink-0"
              >
                <Plug className="w-3.5 h-3.5" aria-hidden="true" />
                MCP Setup Snippet
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Bottom Section: Quick Search Jump Bar + Recent Agent Calls */}
      {!isFirstRun && onQuickSearch && (
        <form onSubmit={handleSearchSubmit} className="w-full">
          <label htmlFor="overview-quick-search" className="sr-only">
            Search {projectName} by meaning
          </label>
          <div className="relative flex items-center">
            <Search
              className="w-4 h-4 text-text-muted absolute left-3.5 pointer-events-none"
              aria-hidden="true"
            />
            <input
              id="overview-quick-search"
              type="search"
              value={searchDraft}
              onChange={(e) => setSearchDraft(e.target.value)}
              placeholder={`Search ${projectName} by meaning, symbol, or architectural question…`}
              className="w-full h-11 pl-10 pr-24 rounded-lg border border-border bg-surface shadow-sm text-sm text-text placeholder:text-text-subtle focus:outline-none focus:ring-2 focus:ring-primary focus:border-primary transition-colors"
            />
            <Button
              type="submit"
              size="sm"
              variant="outline"
              disabled={!searchDraft.trim()}
              className="absolute right-1.5 h-8 px-3 text-xs"
            >
              Search
            </Button>
          </div>
        </form>
      )}

      {/* Recent Agent Calls (Opt-in redacted previews — zero raw query text by default) */}
      {agent.recentCalls.length > 0 && (
        <section aria-label="Recent agent MCP calls" className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-text">Recent Agent Calls</h2>
            <span className="text-xs text-text-muted">
              Click a row to inspect redacted query summary
            </span>
          </div>

          <div className="rounded-xl border border-border divide-y divide-border-subtle bg-surface shadow-sm overflow-hidden">
            {agent.recentCalls.slice(0, 6).map((call, idx) => {
              const expanded = expandedCallIndex === idx;
              return (
                <div key={`${call.at}-${call.tool}-${idx}`} className="text-xs">
                  <button
                    type="button"
                    onClick={() => setExpandedCallIndex(expanded ? null : idx)}
                    aria-expanded={expanded}
                    className="w-full px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-left hover:bg-surface-raised/60 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <span className="font-medium text-text">{formatMcpToolTitle(call.tool)}</span>
                      {call.intent && (
                        <span className="px-1.5 py-0.5 rounded bg-surface-raised text-text-muted font-mono">
                          {call.intent}
                        </span>
                      )}
                      {call.error ? (
                        <span className="text-error-foreground font-medium">{call.error}</span>
                      ) : call.empty ? (
                        <span className="text-warning-foreground font-medium">empty</span>
                      ) : null}
                      <span className="text-text-muted truncate">{call.client}</span>
                    </div>

                    <div className="flex items-center gap-3 text-text-muted font-mono tabular-nums shrink-0">
                      <span>{call.result_chars.toLocaleString()} chars</span>
                      <span>
                        {call.elapsed_ms >= 1000
                          ? `${(call.elapsed_ms / 1000).toFixed(1)}s`
                          : `${Math.round(call.elapsed_ms)}ms`}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Clock className="w-3 h-3" aria-hidden="true" />
                        {formatRelativeTime(call.at)}
                      </span>
                    </div>
                  </button>

                  {expanded && (
                    <div className="px-4 py-2.5 bg-background/50 border-t border-border-subtle text-xs text-text-muted">
                      <span className="font-medium text-text mr-2">Redacted preview:</span>
                      <code className="font-mono text-text-muted break-all">
                        {call.query_preview || '(no query parameter)'}
                      </code>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
