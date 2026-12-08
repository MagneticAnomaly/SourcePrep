import { useState, useRef, useEffect, useCallback, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import {
  GitBranch,
  Play,
  Pause,
  Terminal,
  MoreHorizontal,
  Sparkles,
  Archive,
  ArchiveRestore,
  Trash2,
  Star,
  Layers,
  Check,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  FolderTree,
  Loader2,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { Toggle } from '../primitives/Toggle';
import { Button } from '../primitives/Button';
import { TeamSyncIndicator } from '../team/TeamSyncIndicator';
import { ArcheologyFreezeBadge } from '../archeology/ArcheologyFreezeBadge';
import type { PipelineMode, PriorityLevel } from '../../types';
import type { ProjectHeaderMetadata } from './types';

export interface ProjectHeaderProps {
  meta: ProjectHeaderMetadata;
  /** True when the Right Auxiliary Pane is currently open. */
  auxOpen?: boolean;
  /** True when Graph Enrichment (`pipeline`) stage view is currently open. */
  pipelineActive?: boolean;
  /** True when Knowledge Scope (`scope`) stage view is currently open. */
  ragTreeActive?: boolean;
  /** Number of live alert triggers (displayed on the Logs / Inspector toggle). */
  alertCount?: number;
  /** Narrow/200%-zoom mode (< 960px): folds secondary chips into `⋯` menu. */
  compact?: boolean;
  onToggleServe: (served: boolean) => void;
  onToggleAutoRun?: (enabled: boolean) => void;
  onRunOrPause?: () => void;
  runActionDisabled?: boolean;
  /** Optional primary view tabs rendered directly inside ProjectHeader. */
  tabsSlot?: ReactNode;
  onToggleAux: () => void;
  onOpenPipeline?: () => void;
  onOpenRagTree?: () => void;
  onSyncNow?: () => void | Promise<void>;
  onViewBlueprints?: () => void;
  onCopyArcheologySnippet?: () => void;
  onRerunArcheology?: () => void;
  onLaunchArcheologyPreflight?: () => void;
  onSetPriority?: (level: PriorityLevel) => void;
  onSetPipelineMode?: (mode: PipelineMode) => void;
  onArchive?: () => void;
  onUnarchive?: () => void;
  onDelete?: () => void;
  className?: string;
}

const PRIORITY_OPTIONS: Array<{ value: PriorityLevel; label: string }> = [
  { value: 'none', label: 'Standard' },
  { value: 'boost', label: 'Boost' },
  { value: 'exclusive', label: 'Exclusive' },
];

const MODE_OPTIONS: Array<{ value: PipelineMode; label: string }> = [
  { value: 'production', label: 'Production' },
  { value: 'reverse_engineer', label: 'Reverse-engineer' },
];

/**
 * ProjectHeader
 *
 * Sticky `min-h-[52px] flex-wrap` top bar for the active project:
 * - Surfaces the 3 daily per-project controls (`Serve over MCP`, `Auto-run`,
 *   `Run / Pause`) directly inline, retiring the 352px second left sidebar.
 * - Houses the always-present Inspector / Logs toggle (calm-state drawer entry)
 *   carrying the live alert count badge.
 * - Folds infrequent lifecycle actions (`Priority`, `Pipeline Mode`,
 *   `Archeology`, `Archive`, `Delete`) and narrow-viewport secondary chips into
 *   a portaled `⋯` menu.
 */
export function ProjectHeader({
  meta,
  auxOpen = false,
  pipelineActive = false,
  ragTreeActive = false,
  alertCount = 0,
  compact = false,
  onToggleServe,
  onToggleAutoRun,
  onRunOrPause,
  runActionDisabled = false,
  tabsSlot,
  onToggleAux,
  onOpenPipeline,
  onOpenRagTree,
  onSyncNow,
  onViewBlueprints,
  onCopyArcheologySnippet,
  onRerunArcheology,
  onLaunchArcheologyPreflight,
  onSetPriority,
  onSetPipelineMode,
  onArchive,
  onUnarchive,
  onDelete,
  className,
}: ProjectHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [headerNarrow, setHeaderNarrow] = useState(false);
  const [wrapTabs, setWrapTabs] = useState(false);
  const [coords, setCoords] = useState({ top: 0, right: 12 });
  const headerRef = useRef<HTMLElement>(null);
  const menuBtnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = headerRef.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width ?? 0;
      if (width > 0) {
        setHeaderNarrow(width < 760);
        setWrapTabs(width < 980);
      }
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const isCompact = compact || headerNarrow;

  const updateMenuPos = useCallback(() => {
    if (!menuBtnRef.current) return;
    const rect = menuBtnRef.current.getBoundingClientRect();
    setCoords({
      top: rect.bottom + 6,
      right: Math.max(12, window.innerWidth - rect.right),
    });
  }, []);

  useEffect(() => {
    if (!menuOpen) return;
    updateMenuPos();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        setMenuOpen(false);
        menuBtnRef.current?.focus();
      }
    };
    const onOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (menuBtnRef.current?.contains(target) || menuRef.current?.contains(target)) return;
      setMenuOpen(false);
    };
    window.addEventListener('resize', updateMenuPos);
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onOutside);
    return () => {
      window.removeEventListener('resize', updateMenuPos);
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onOutside);
    };
  }, [menuOpen, updateMenuPos]);

  const headlineState = meta.headline?.state;
  const isRunning =
    headlineState === 'running' ||
    headlineState === 'rebuilding' ||
    headlineState === 'pausing' ||
    headlineState === 'queued';
  const isPaused = headlineState === 'paused';

  const pendingCount = meta.freshness?.pendingPipelineCount ?? 0;
  const runLabel = isRunning
    ? 'Pause'
    : isPaused
      ? 'Resume'
      : pendingCount > 0
        ? `Run (${pendingCount})`
        : 'Run';

  const freshnessPill = (() => {
    const f = meta.freshness;
    if (!f) return null;
    if (f.coverageLoading && !f.stale && f.pendingPipelineCount === 0) {
      return {
        tone: 'neutral' as const,
        text: 'Checking files…',
      };
    }
    if (!f.indexExists && !f.traceExists) {
      return {
        tone: 'neutral' as const,
        text: 'Not indexed',
      };
    }
    const isStale = f.pendingPipelineCount > 0 || f.stale || f.ragStaleCount > 0;
    if (isStale) {
      let text: string;
      if (f.pendingPipelineCount > 0 && (f.traceStaleCount > 0 || f.stale || f.ragStaleCount > 0)) {
        text = `Stale · ${f.pendingPipelineCount} file${f.pendingPipelineCount === 1 ? '' : 's'} to run`;
      } else if (f.pendingPipelineCount > 0) {
        text = `${f.pendingPipelineCount} file${f.pendingPipelineCount === 1 ? '' : 's'} to run`;
      } else {
        const changed = f.ragStaleCount || 1;
        text = `Stale · ${changed} file${changed === 1 ? '' : 's'} changed`;
      }
      return { tone: 'warning' as const, text };
    }
    return {
      tone: 'fresh' as const,
      text: `Fresh${f.tracedFiles != null ? ` · ${f.tracedFiles.toLocaleString()} traced` : ''}`,
    };
  })();

  const headerRowContent = (
    <>
      {/* Left: Project identity + quiet status chips */}
      <div className="flex items-center gap-2.5 min-w-0">
        <h1
          className="text-sm font-semibold text-text truncate max-w-[220px]"
          title={meta.projectPath ?? meta.projectName}
        >
          {meta.projectName}
        </h1>

        {!isCompact && meta.branch && (
          <span
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-surface-raised border border-border-subtle text-xs font-mono text-text-muted max-w-[140px]"
            title={`Git branch: ${meta.branch}`}
          >
            <GitBranch className="w-3 h-3 shrink-0" aria-hidden="true" />
            <span className="truncate">{meta.branch}</span>
            {meta.branchRestoredFrom && (
              <span
                className="text-primary font-sans font-medium ml-0.5"
                title={`Restored from ${meta.branchRestoredFrom}`}
              >
                · Restored
              </span>
            )}
          </span>
        )}

        {!isCompact && meta.archeology?.enabled && (
          <ArcheologyFreezeBadge
            status={meta.archeology}
            compact
            onViewBlueprints={onViewBlueprints}
            onCopyMcpSnippet={onCopyArcheologySnippet}
            onRerun={onRerunArcheology}
          />
        )}

        {!tabsSlot && (meta.headline && (isRunning || meta.headline.isAlert || isPaused) ? (
          onOpenPipeline ? (
            <button
              type="button"
              onClick={onOpenPipeline}
              aria-pressed={pipelineActive}
              data-testid="header-pipeline-pill"
              title={pipelineActive ? 'Close Graph Enrichment (return to Overview)' : 'Open Graph Enrichment'}
              className={cn(
                'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border tabular-nums transition-colors',
                'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                pipelineActive && 'ring-1 ring-primary/50',
                meta.headline.isAlert
                  ? 'bg-error-muted text-error-foreground border-error/35 hover:bg-error/20'
                  : isPaused
                    ? 'bg-warning-muted text-warning-foreground border-warning/35 hover:bg-warning/20'
                    : 'bg-primary/10 text-primary border-primary/30 hover:bg-primary/20',
              )}
            >
              {meta.headline.isAlert ? (
                <AlertCircle className="w-3 h-3 shrink-0" aria-hidden="true" />
              ) : isRunning ? (
                <Loader2 className="w-3 h-3 shrink-0 motion-safe:animate-spin" aria-hidden="true" />
              ) : null}
              <span>{meta.headline.label}</span>
            </button>
          ) : (
            <span
              data-testid="header-pipeline-pill"
              className={cn(
                'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border tabular-nums',
                meta.headline.isAlert
                  ? 'bg-error-muted text-error-foreground border-error/35'
                  : isPaused
                    ? 'bg-warning-muted text-warning-foreground border-warning/35'
                    : 'bg-primary/10 text-primary border-primary/30',
              )}
            >
              {meta.headline.isAlert ? (
                <AlertCircle className="w-3 h-3 shrink-0" aria-hidden="true" />
              ) : isRunning ? (
                <Loader2 className="w-3 h-3 shrink-0 motion-safe:animate-spin" aria-hidden="true" />
              ) : null}
              <span>{meta.headline.label}</span>
            </span>
          )
        ) : freshnessPill ? (
          onOpenPipeline ? (
            <button
              type="button"
              onClick={onOpenPipeline}
              aria-pressed={pipelineActive}
              data-testid="header-freshness-pill"
              title={pipelineActive ? 'Close Graph Enrichment (return to Overview)' : 'Open Graph Enrichment'}
              className={cn(
                'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border tabular-nums transition-colors',
                'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                pipelineActive && 'ring-1 ring-primary/50',
                freshnessPill.tone === 'warning'
                  ? 'bg-warning-muted text-warning-foreground border-warning/40 hover:bg-warning/20'
                  : freshnessPill.tone === 'fresh'
                    ? 'bg-success-muted text-success-foreground border-success/35 hover:bg-success/20'
                    : 'bg-surface-raised text-text-muted border-border hover:text-text',
              )}
            >
              {freshnessPill.tone === 'warning' ? (
                <AlertTriangle className="w-3 h-3 shrink-0" aria-hidden="true" />
              ) : freshnessPill.tone === 'fresh' ? (
                <CheckCircle2 className="w-3 h-3 shrink-0" aria-hidden="true" />
              ) : null}
              <span>{freshnessPill.text}</span>
            </button>
          ) : (
            <span
              data-testid="header-freshness-pill"
              className={cn(
                'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border tabular-nums',
                freshnessPill.tone === 'warning'
                  ? 'bg-warning-muted text-warning-foreground border-warning/40'
                  : freshnessPill.tone === 'fresh'
                    ? 'bg-success-muted text-success-foreground border-success/35'
                    : 'bg-surface-raised text-text-muted border-border',
              )}
            >
              {freshnessPill.tone === 'warning' ? (
                <AlertTriangle className="w-3 h-3 shrink-0" aria-hidden="true" />
              ) : freshnessPill.tone === 'fresh' ? (
                <CheckCircle2 className="w-3 h-3 shrink-0" aria-hidden="true" />
              ) : null}
              <span>{freshnessPill.text}</span>
            </span>
          )
        ) : null)}
      </div>

      {/* Inline Project Views Tabs (wide stage when tabsSlot is provided) */}
      {tabsSlot && !wrapTabs && !compact && (
        <div className="min-w-0 flex items-center">{tabsSlot}</div>
      )}

      {/* Right: Serve over MCP + Optional Run/Auto-run + Process Logs + Lifecycle menu */}
      <div className="flex flex-wrap items-center gap-2.5">
        {/* Serve over MCP */}
        <div className="flex items-center gap-2">
          <Toggle
            id="project-header-serve-toggle"
            checked={meta.served}
            onChange={onToggleServe}
            disabled={meta.isLocked}
            size="sm"
          />
          <label
            htmlFor="project-header-serve-toggle"
            title="Expose this project's index to connected tools."
            className="text-xs font-medium text-text-muted whitespace-nowrap cursor-pointer"
          >
            Serve over MCP
          </label>
        </div>

        {/* Auto-run (shown only when header owns pipeline controls instead of PipelineDock) */}
        {!tabsSlot && onToggleAutoRun && (
          <div className="flex items-center gap-2">
            <Toggle
              id="project-header-autorun-toggle"
              checked={meta.autoRun}
              onChange={onToggleAutoRun}
              disabled={meta.isLocked}
              size="sm"
            />
            <label
              htmlFor="project-header-autorun-toggle"
              title="Auto-run incremental builds"
              className="text-xs font-medium text-text-muted whitespace-nowrap cursor-pointer"
            >
              Auto-run
            </label>
          </div>
        )}

        {/* Single Run / Pause CTA (shown only when header owns pipeline controls instead of PipelineDock) */}
        {!tabsSlot && onRunOrPause && (!meta.autoRun || isRunning || isPaused || pendingCount > 0) && (
          <Button
            type="button"
            size="sm"
            variant={isRunning ? 'outline' : 'default'}
            onClick={onRunOrPause}
            disabled={runActionDisabled || meta.isLocked}
            className="h-8 px-3 text-xs gap-1.5 tabular-nums"
            data-testid="header-run-button"
          >
            {isRunning ? (
              <Pause className="w-3.5 h-3.5" aria-hidden="true" />
            ) : (
              <Play className="w-3.5 h-3.5" aria-hidden="true" />
            )}
            <span>{runLabel}</span>
          </Button>
        )}

        {/* Quick jump to Knowledge Scope (standalone header fallback when tabsSlot is omitted) */}
        {!tabsSlot && !isCompact && onOpenRagTree && (
          <button
            type="button"
            onClick={onOpenRagTree}
            aria-pressed={ragTreeActive}
            title={ragTreeActive ? 'Close Knowledge Scope (return to Overview)' : 'Open Knowledge Scope (g f)'}
            data-testid="header-rag-tree-button"
            className={cn(
              'inline-flex items-center gap-1.5 h-8 px-2.5 rounded-md border text-xs font-medium transition-colors',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              ragTreeActive
                ? 'bg-primary/12 text-primary border-primary/35'
                : 'border-border bg-surface text-text-muted hover:text-text hover:bg-surface-raised',
            )}
          >
            <FolderTree className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
            <span>Knowledge Scope</span>
            {meta.includedRagCount != null && meta.includedRagCount > 0 && (
              <span className="px-1.5 py-0.5 rounded-full bg-surface-raised text-text-muted text-xs font-mono tabular-nums">
                {meta.includedRagCount}
              </span>
            )}
          </button>
        )}

        {!isCompact && meta.syncStatus?.enabled && (
          <TeamSyncIndicator status={meta.syncStatus} onSyncNow={onSyncNow} />
        )}

        {/* Always-present Inspector / Logs toggle */}
        <button
          type="button"
          onClick={onToggleAux}
          aria-pressed={auxOpen}
          aria-label={
            alertCount > 0
              ? `Toggle Process Logs and inspector (${alertCount} active alerts)`
              : 'Toggle Process Logs and inspector'
          }
          title="Process Logs & Inspector (Ctrl+` or g l)"
          data-testid="header-logs-toggle"
          className={cn(
            'inline-flex items-center gap-1.5 h-8 px-2.5 rounded-md border text-xs font-medium transition-colors',
            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
            auxOpen
              ? 'bg-primary/12 text-primary border-primary/35'
              : alertCount > 0
                ? 'bg-error/10 text-error border-error/30 hover:bg-error/15'
                : 'bg-surface text-text-muted border-border hover:text-text hover:bg-surface-raised',
          )}
        >
          <Terminal className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
          <span>Process Logs</span>
          {alertCount > 0 && (
            <span className="inline-flex items-center justify-center min-w-[18px] h-[18px] px-1 rounded-full bg-error text-primary-foreground text-xs font-semibold tabular-nums">
              {alertCount}
            </span>
          )}
        </button>

        {/* Project Lifecycle `⋯` Menu */}
        <button
          ref={menuBtnRef}
          type="button"
          onClick={() => setMenuOpen((v) => !v)}
          aria-label={`More options for ${meta.projectName}`}
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          data-testid="header-project-menu"
          className={cn(
            'inline-flex items-center justify-center h-8 w-8 rounded-md border border-border text-text-muted hover:text-text hover:bg-surface-raised transition-colors',
            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
            menuOpen && 'bg-surface-raised text-text',
          )}
        >
          <MoreHorizontal className="w-4 h-4" aria-hidden="true" />
        </button>
      </div>
    </>
  );

  return (
    <header
      ref={headerRef}
      data-testid="project-header"
      className={cn(
        'sticky top-0 z-20 border-b border-border bg-surface/95 backdrop-blur-sm',
        className,
      )}
    >
      <div className="min-h-[52px] px-4 py-1.5 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        {headerRowContent}
      </div>

      {tabsSlot && (wrapTabs || compact) && (
        <div className="px-4 border-t border-border-subtle bg-surface/60 overflow-x-auto">
          {tabsSlot}
        </div>
      )}

      {/* Portaled Project Lifecycle Popover */}
      {menuOpen &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            ref={menuRef}
            role="menu"
            aria-label={`Project lifecycle options for ${meta.projectName}`}
            style={{ top: coords.top, right: coords.right }}
            className="fixed z-[90] w-64 rounded-lg border border-border bg-surface shadow-lg overflow-hidden text-xs text-text"
          >
            {/* Folded narrow-viewport context */}
            {isCompact && (meta.branch || meta.syncStatus?.enabled || onOpenRagTree) && (
              <div className="px-3 py-2 border-b border-border-subtle space-y-1.5 bg-background/60">
                {meta.branch && (
                  <div className="flex items-center justify-between gap-2 text-text-muted">
                    <span>Branch</span>
                    <code className="font-mono text-text truncate max-w-[140px]">{meta.branch}</code>
                  </div>
                )}
                {onOpenRagTree && (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setMenuOpen(false);
                      onOpenRagTree();
                    }}
                    className="w-full text-left font-medium text-primary hover:underline"
                  >
                    Open Knowledge Scope
                  </button>
                )}
                {meta.syncStatus?.enabled && onSyncNow && (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setMenuOpen(false);
                      void onSyncNow();
                    }}
                    className="w-full text-left font-medium text-primary hover:underline"
                  >
                    Sync remote index now
                  </button>
                )}
              </div>
            )}

            {/* Priority */}
            {onSetPriority && (
              <div className="p-2 border-b border-border-subtle">
                <div className="px-1.5 pb-1.5 font-semibold text-text-muted flex items-center gap-1.5">
                  <Star className="w-3.5 h-3.5" aria-hidden="true" />
                  Scheduler priority
                </div>
                <div className="grid grid-cols-3 gap-1">
                  {PRIORITY_OPTIONS.map((opt) => {
                    const active = meta.priority === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        role="menuitemradio"
                        aria-checked={active}
                        onClick={() => {
                          onSetPriority(opt.value);
                          setMenuOpen(false);
                        }}
                        className={cn(
                          'px-2 py-1 rounded text-xs font-medium transition-colors',
                          active
                            ? 'bg-primary text-primary-foreground'
                            : 'bg-surface-raised text-text-muted hover:text-text',
                        )}
                      >
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Pipeline mode */}
            {onSetPipelineMode && (
              <div className="p-2 border-b border-border-subtle">
                <div className="px-1.5 pb-1.5 font-semibold text-text-muted flex items-center gap-1.5">
                  <Layers className="w-3.5 h-3.5" aria-hidden="true" />
                  Pipeline profile
                </div>
                {MODE_OPTIONS.map((opt) => {
                  const active = meta.pipelineMode === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      role="menuitemradio"
                      aria-checked={active}
                      onClick={() => {
                        onSetPipelineMode(opt.value);
                        setMenuOpen(false);
                      }}
                      className="flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left hover:bg-surface-raised transition-colors"
                    >
                      <span>{opt.label}</span>
                      {active && <Check className="w-3.5 h-3.5 text-primary" aria-hidden="true" />}
                    </button>
                  );
                })}
              </div>
            )}

            {/* Actions */}
            <div className="p-1.5 space-y-0.5">
              {onLaunchArcheologyPreflight && (
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    onLaunchArcheologyPreflight();
                  }}
                  className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-surface-raised transition-colors"
                >
                  <Sparkles className="w-3.5 h-3.5 text-primary" aria-hidden="true" />
                  <span>Reverse-engineering pre-flight…</span>
                </button>
              )}

              {meta.isLocked && onUnarchive ? (
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    onUnarchive();
                  }}
                  className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-surface-raised transition-colors"
                >
                  <ArchiveRestore className="w-3.5 h-3.5 text-primary" aria-hidden="true" />
                  <span>Unarchive project</span>
                </button>
              ) : (
                onArchive && (
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setMenuOpen(false);
                      onArchive();
                    }}
                    className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-surface-raised transition-colors"
                  >
                    <Archive className="w-3.5 h-3.5 text-text-muted" aria-hidden="true" />
                    <span>Archive project</span>
                  </button>
                )
              )}

              {onDelete && (
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setMenuOpen(false);
                    onDelete();
                  }}
                  className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-error hover:bg-error/10 transition-colors"
                >
                  <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Delete project…</span>
                </button>
              )}
            </div>
          </div>,
          document.body,
        )}
    </header>
  );
}
