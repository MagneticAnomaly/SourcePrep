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
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';
import { TOOL_TITLES } from '../console/mcp-display';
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
  /** Inline collapsible slot for `<GraphEnrichmentPipeline />` so `[data-testid="pipeline-panel"]` stays mounted in Overview. */
  pipelineSlot?: ReactNode;
  /** Embedded MCP Setup card (`McpSnippetCard`) shown inside First-Run Onboarding. */
  mcpSnippetSlot?: ReactNode;
  /** Trigger first-run index initialization (routed through `handleBuild` so Gate 1 runs!). */
  onInitializeIndex?: () => void;
  initializing?: boolean;
  /** Quick search jump bar submission → navigates to Explore › Search. */
  onQuickSearch?: (query: string) => void;
  /** Jump to Scope view. */
  onOpenScope?: () => void;
  /** Open Connect IDE setup (Right Aux Connect tab or Settings › Integrations). */
  onOpenConnectIde?: () => void;
  /** Open Logs / Incident view in Right Aux. */
  onOpenIncidentLogs?: () => void;
  /** Enable Serve over MCP inline when project is not served. */
  onEnableServe?: () => void;
  /** Optional Pause / Resume controls on the active pipeline banner. */
  onPauseOrResume?: () => void;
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
  const hasStale = freshness.stale || freshness.staleCount > 0 || freshness.untracedCount > 0;
  if (hasStale) {
    const parts: string[] = [];
    if (freshness.staleCount > 0) parts.push(`${freshness.staleCount} changed`);
    if (freshness.untracedCount > 0) parts.push(`${freshness.untracedCount} untraced`);
    return {
      status: 'stale',
      title: 'Index needs update',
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
 * Calm Claude Desktop-inspired workspace home (`max-w-4xl mx-auto`):
 * - First-Run 2-step Onboarding when `!indexExists && !traceExists`.
 * - Single-source `pipelineHeadline()` card + inline collapsible
 *   `<GraphEnrichmentPipeline />` mount (keeping `[data-testid="pipeline-panel"]`
 *   present in the DOM for Phase 145 Playwright smoke).
 * - 2-up Trust Digest (*Index & Scope Freshness* + *Honest Agent Supervision*).
 * - Quick Search jump bar straight into `Explore › Search`.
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
  onOpenScope,
  onOpenConnectIde,
  onOpenIncidentLogs,
  onEnableServe,
  onPauseOrResume,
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

  const isFirstRun = !freshness.indexExists && !freshness.traceExists && !isPipelineBusyOrAlert;
  const freshSummary = deriveFreshnessLine(freshness, headline);

  const handleSearchSubmit = (e: FormEvent) => {
    e.preventDefault();
    const q = searchDraft.trim();
    if (!q || !onQuickSearch) return;
    onQuickSearch(q);
  };

  return (
    <div
      data-testid="overview-canvas"
      className={cn('w-full max-w-4xl mx-auto px-6 py-7 space-y-7', className)}
    >
      {/* Quick Search Jump Bar */}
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
              className="w-full h-11 pl-10 pr-24 rounded-lg border border-border bg-background/60 text-sm text-text placeholder:text-text-subtle focus:outline-none focus:ring-2 focus:ring-primary focus:border-primary transition-colors"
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

      {/* First-Run 2-Step Onboarding */}
      {isFirstRun && (
        <section
          data-testid="first-run-onboarding"
          aria-label="Get started with SourcePrep"
          className="rounded-xl border border-border bg-background/50 p-6 space-y-6"
        >
          <div className="space-y-1.5">
            <h2 className="text-lg font-semibold text-text">
              Prepare {projectName} for your AI coding agents
            </h2>
            <p className="text-sm text-text-muted leading-relaxed max-w-2xl">
              Build a local structural graph and semantic index once, then connect Claude Code,
              Cursor, Windsurf, or Antigravity over MCP so your agent starts from the whole codebase.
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

      {/* 2-Up Ambient Trust Digest (Index & Scope + Honest Agent Supervision) */}
      <section
        aria-label="Ambient supervision summary"
        className="grid grid-cols-1 md:grid-cols-2 gap-5"
      >
        {/* Card 1: Index & Scope Freshness */}
        <div
          data-testid="overview-freshness-card"
          className="rounded-xl border border-border bg-background/40 p-5 flex flex-col justify-between gap-4"
        >
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-text">Index &amp; Scope</h2>
              <span
                className={cn(
                  'inline-flex items-center gap-1.5 text-xs font-medium',
                  freshSummary.status === 'fresh' && 'text-success',
                  freshSummary.status === 'stale' && 'text-warning',
                  freshSummary.status === 'active' && 'text-primary',
                  freshSummary.status === 'error' && 'text-error',
                  freshSummary.status === 'empty' && 'text-text-muted',
                )}
              >
                {freshSummary.status === 'fresh' && <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />}
                {freshSummary.status === 'stale' && <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" />}
                {freshSummary.status === 'active' && <Loader2 className="w-3.5 h-3.5 motion-safe:animate-spin" aria-hidden="true" />}
                {freshSummary.status === 'error' && <AlertCircle className="w-3.5 h-3.5" aria-hidden="true" />}
                <span>{freshSummary.title}</span>
              </span>
            </div>

            <p className="text-xs text-text-muted">{freshSummary.detail}</p>

            {/* Denominated metrics row */}
            <dl className="grid grid-cols-3 gap-3 pt-2 border-t border-border-subtle text-xs">
              <div>
                <dt className="text-text-subtle">Coverage</dt>
                <dd className="font-mono tabular-nums font-medium text-text mt-0.5">
                  {freshness.tracedFiles != null && freshness.totalFiles != null
                    ? `${freshness.tracedFiles}/${freshness.totalFiles}`
                    : freshness.coveragePct != null
                      ? `${freshness.coveragePct.toFixed(0)}%`
                      : '—'}
                </dd>
              </div>
              <div>
                <dt className="text-text-subtle">Chunks</dt>
                <dd className="font-mono tabular-nums font-medium text-text mt-0.5">
                  {freshness.totalChunks != null ? freshness.totalChunks.toLocaleString() : '—'}
                </dd>
              </div>
              <div>
                <dt className="text-text-subtle">Graph nodes</dt>
                <dd className="font-mono tabular-nums font-medium text-text mt-0.5">
                  {freshness.graphNodes != null ? freshness.graphNodes.toLocaleString() : '—'}
                </dd>
              </div>
            </dl>
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-border-subtle">
            <span className="text-xs text-text-muted font-mono tabular-nums">
              {freshness.lastBuildAt ? `Built ${formatRelativeTime(freshness.lastBuildAt)}` : 'No completed build'}
            </span>
            {onOpenScope && (
              <button
                type="button"
                onClick={onOpenScope}
                className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
              >
                <FolderTree className="w-3.5 h-3.5" aria-hidden="true" />
                Manage scope
              </button>
            )}
          </div>
        </div>

        {/* Card 2: Honest Agent Supervision (MCP) */}
        <div
          data-testid="overview-agent-card"
          className="rounded-xl border border-border bg-background/40 p-5 flex flex-col justify-between gap-4"
        >
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-text">Agent Supervision (MCP)</h2>
              <span
                className={cn(
                  'inline-flex items-center gap-1.5 text-xs font-medium',
                  agent.served ? 'text-success' : 'text-warning',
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
                    className="flex items-center justify-between gap-2 rounded-md border border-warning/35 bg-warning/10 px-2.5 py-1.5 text-xs text-text"
                  >
                    <span className="flex items-center gap-1.5 min-w-0">
                      <AlertTriangle className="w-3.5 h-3.5 text-warning shrink-0" aria-hidden="true" />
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
                    <span className="text-warning ml-1">({agent.observationsStale} stale)</span>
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
                Connect IDE
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Pipeline Headline + Inline Collapsible Stage Detail (keeps [data-testid="pipeline-panel"] live) */}
      <section
        aria-label="Enrichment pipeline status"
        className="rounded-xl border border-border bg-background/40 overflow-hidden"
      >
        <div className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => setStagesExpanded((v) => !v)}
            aria-expanded={stagesExpanded}
            className="flex items-center gap-2.5 text-left min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            {stagesExpanded ? (
              <ChevronDown className="w-4 h-4 text-text-muted shrink-0" aria-hidden="true" />
            ) : (
              <ChevronRight className="w-4 h-4 text-text-muted shrink-0" aria-hidden="true" />
            )}
            <Activity className="w-4 h-4 text-primary shrink-0" aria-hidden="true" />
            <span className="text-sm font-semibold text-text">Pipeline</span>
            <span
              data-testid="overview-pipeline-headline"
              className={cn(
                'inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium border tabular-nums',
                headline.isAlert
                  ? 'bg-error/10 text-error border-error/30'
                  : headline.state === 'paused'
                    ? 'bg-warning/10 text-warning border-warning/30'
                    : headline.state === 'running' || headline.state === 'rebuilding' || headline.state === 'queued'
                      ? 'bg-primary/10 text-primary border-primary/30'
                      : 'bg-surface-raised text-text-muted border-border-subtle',
              )}
            >
              <span>{headline.label}</span>
              {headline.detail && <span className="text-text-muted">· {headline.detail}</span>}
            </span>
          </button>

          <div className="flex items-center gap-2 shrink-0">
            {headline.isAlert && onOpenIncidentLogs && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={onOpenIncidentLogs}
                className="h-7 px-2.5 text-xs gap-1 text-error border-error/30 hover:bg-error/10"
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
                  className="h-7 px-2.5 text-xs gap-1"
                >
                  {headline.state === 'paused' ? (
                    <>
                      <Play className="w-3 h-3" aria-hidden="true" />
                      Resume
                    </>
                  ) : (
                    <>
                      <Pause className="w-3 h-3" aria-hidden="true" />
                      Pause
                    </>
                  )}
                </Button>
              )}
            <button
              type="button"
              onClick={() => setStagesExpanded((v) => !v)}
              className="text-xs font-medium text-text-muted hover:text-text px-2 py-1 rounded hover:bg-surface-raised transition-colors"
            >
              {stagesExpanded ? 'Hide stages' : 'Show stages'}
            </button>
          </div>
        </div>

        {/* Kept mounted (hidden via CSS when collapsed) so Playwright smoke selectors
            like [data-testid="pipeline-panel"] and [data-testid^="pipeline-stage-row-"]
            stay deterministic without cluttering calm steady state. */}
        {pipelineSlot && (
          <div
            className={cn(
              'border-t border-border-subtle bg-surface',
              stagesExpanded ? 'p-4' : 'sr-only',
            )}
          >
            {pipelineSlot}
          </div>
        )}
      </section>

      {/* Recent Agent Calls (Opt-in redacted previews — zero raw query text by default) */}
      {agent.recentCalls.length > 0 && (
        <section aria-label="Recent agent MCP calls" className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-text">Recent Agent Calls</h2>
            <span className="text-xs text-text-muted">
              Click a row to inspect redacted query summary
            </span>
          </div>

          <div className="rounded-xl border border-border divide-y divide-border-subtle bg-background/30 overflow-hidden">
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
                        <span className="text-error font-medium">{call.error}</span>
                      ) : call.empty ? (
                        <span className="text-warning font-medium">empty</span>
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
                    <div className="px-4 py-2.5 bg-surface border-t border-border-subtle text-xs text-text-muted">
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
