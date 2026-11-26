/**
 * OpportunitiesPanel — Unified opportunity console (Phase 63).
 *
 * Shows all codebase improvement opportunities from the OpportunityManager:
 * health findings, spaghetti scores, advisor proposals, TODO items.
 *
 * Features:
 * - Priority, category, and source filters
 * - Dismiss / restore with optimistic updates
 * - Multi-format export (SARIF, JSON, CSV, Markdown, AI Prompt)
 * - Summary stats bar
 * - MCP-ready "Copy for AI" handoff
 */
import { useState, useMemo, useCallback, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  Lightbulb,
  RefreshCw,
  Loader2,
  Download,
  Copy,
  Bot,
  X,
  Eye,
  EyeOff,
  RotateCcw,
  FileText,
  Filter,
  ChevronDown,
  Cpu,
} from 'lucide-react';
import { Button } from '../primitives/Button';
import { cn } from '../../lib/utils';

// ── Types ──────────────────────────────────────────────────────

export interface OpportunityItem {
  id: string;
  title: string;
  description: string;
  category: string;
  priority: string;
  severity: string;
  effort: string;
  source: string;
  analyzer: string;
  state: string;
  affected_files: string[];
  suggested_action: string;
  evidence: string;
  mcp_command: string;
  created_at: string;
  dismissed_at: string;
}

export interface OpportunitiesSummary {
  total: number;
  dismissed: number;
  critical: number;
  warning: number;
  info: number;
  actionable_count: number;
  last_refresh: string | null;
  by_priority: Record<string, number>;
  by_category: Record<string, number>;
  by_source: Record<string, number>;
  by_analyzer: Record<string, number>;
  by_severity: Record<string, number>;
  top_analyzers: { analyzer: string; count: number }[];
}

export interface AgentStatusData {
  enabled: boolean;
  auto_scan?: boolean;
  cooldown_seconds?: number;
  running_task: string | null;
  last_scan_at: string | null;
  last_scan_delta?: {
    new_findings: Array<{ title: string; severity: string }>;
    resolved_findings: Array<{ title: string; severity: string }>;
    unchanged_count: number;
    is_first_scan?: boolean;
  } | null;
  gate?: {
    agent_active: boolean;
    active_task: string | null;
  };
}

export interface OpportunitiesPanelProps {
  items: OpportunityItem[];
  summary: OpportunitiesSummary | null;
  loading: boolean;
  refreshing: boolean;
  error: string | null;
  onRefresh: () => void;
  onDismiss: (itemId: string) => void;
  onRestore: (itemId: string) => void;
  onExport: (format: string) => void;
  categoryFilter: string | null;
  onCategoryFilterChange: (c: string | null) => void;
  priorityFilter: string | null;
  onPriorityFilterChange: (p: string | null) => void;
  sourceFilter: string | null;
  onSourceFilterChange: (s: string | null) => void;
  showDismissed: boolean;
  onShowDismissedChange: (b: boolean) => void;
  /** Phase 66: Pi agent status from pipeline status API */
  agentStatus?: AgentStatusData | null;
  className?: string;
}

// ── Style constants ────────────────────────────────────────────

const PRIORITY_COLORS: Record<string, string> = {
  P0: 'bg-red-500/15 text-red-700 dark:text-red-300',
  P1: 'bg-amber-500/15 text-amber-800 dark:text-amber-300',
  P2: 'bg-blue-500/15 text-blue-700 dark:text-blue-300',
  P3: 'bg-surface-raised text-text-muted border border-border-subtle',
};

const SEVERITY_COLORS: Record<string, string> = {
  critical: 'bg-red-500/15 text-red-700 dark:text-red-300',
  warning: 'bg-amber-500/15 text-amber-800 dark:text-amber-300',
  info: 'bg-blue-500/15 text-blue-700 dark:text-blue-300',
  suggestion: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
};

const EFFORT_COLORS: Record<string, string> = {
  trivial: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
  small: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
  medium: 'bg-amber-500/15 text-amber-800 dark:text-amber-300',
  large: 'bg-red-500/15 text-red-700 dark:text-red-300',
};

const SEVERITY_BAR: Record<string, string> = {
  critical: 'bg-red-500',
  warning: 'bg-amber-500',
  info: 'bg-blue-500',
  suggestion: 'bg-emerald-500',
};

const PRIO_RANK: Record<string, number> = { P0: 0, P1: 1, P2: 2, P3: 3 };
const SEV_RANK: Record<string, number> = { critical: 0, warning: 1, info: 2, suggestion: 3 };

const SOURCE_LABELS: Record<string, string> = {
  health: 'Health Scanner',
  spaghetti: 'Spaghetti',
  advisor: 'Advisor',
  todo_scanner: 'TODOs',
  roadmap: 'Roadmap',
};

const EXPORT_FORMATS = [
  { id: 'ai_prompt', label: 'AI Prompt', icon: Bot },
  { id: 'sarif', label: 'SARIF', icon: FileText },
  { id: 'json', label: 'JSON', icon: Download },
  { id: 'csv', label: 'CSV', icon: Download },
  { id: 'md', label: 'Markdown', icon: FileText },
];

// ── Sub-components ─────────────────────────────────────────────

function Badge({ text, colorClass }: { text: string; colorClass: string }) {
  if (!text) return null;
  return (
    <span className={cn('inline-flex items-center rounded px-1.5 py-0.5 text-xs font-semibold uppercase tracking-wide', colorClass)}>
      {text}
    </span>
  );
}

function CopyBtn({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = useCallback(() => {
    navigator.clipboard.writeText(text).then(() => { setCopied(true); setTimeout(() => setCopied(false), 2000); });
  }, [text]);
  return (
    <Button variant="ghost" size="sm" onClick={handleCopy} className="gap-1.5 text-xs">
      <Copy className="h-3.5 w-3.5" />{copied ? 'Copied!' : label}
    </Button>
  );
}

// ── Phase 66: Agent Status Banner ──────────────────────────────

function AgentStatusBanner({ agent }: { agent: AgentStatusData }) {
  if (!agent.enabled) return null;

  const isRunning = !!agent.running_task;
  const delta = agent.last_scan_delta;
  const newCount = delta?.new_findings?.length ?? 0;
  const resolvedCount = delta?.resolved_findings?.length ?? 0;
  const hasDelta = newCount > 0 || resolvedCount > 0;

  // Time ago helper
  const timeAgo = (iso: string | null): string => {
    if (!iso) return 'never';
    const seconds = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
    if (seconds < 60) return 'just now';
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
    return `${Math.floor(seconds / 86400)}d ago`;
  };

  return (
    <div className="flex flex-wrap items-center gap-2 px-4 py-2 border-b border-border-subtle bg-violet-500/10">
      <Cpu className={cn('h-3.5 w-3.5 text-violet-700 dark:text-violet-300', isRunning && 'animate-spin')} />
      <span className="text-xs font-semibold text-violet-700 dark:text-violet-300 uppercase tracking-wide">Pi Agent</span>

      {isRunning ? (
        <span className="text-xs text-text-muted flex items-center gap-1">
          <Loader2 className="h-3 w-3 animate-spin" />
          Running: {agent.running_task}
        </span>
      ) : (
        <span className="text-xs text-text-muted">
          Last scan: {timeAgo(agent.last_scan_at)}
        </span>
      )}

      {hasDelta && !isRunning && (
        <div className="flex items-center gap-1.5 ml-auto">
          {newCount > 0 && (
            <span className="inline-flex items-center gap-0.5 rounded-full bg-red-500/15 px-2 py-0.5 text-xs font-semibold tabular-nums text-red-700 dark:text-red-300">
              +{newCount} new
            </span>
          )}
          {resolvedCount > 0 && (
            <span className="inline-flex items-center gap-0.5 rounded-full bg-emerald-500/15 px-2 py-0.5 text-xs font-semibold tabular-nums text-emerald-700 dark:text-emerald-300">
              −{resolvedCount} resolved
            </span>
          )}
          {delta && delta.unchanged_count > 0 && (
            <span className="text-xs tabular-nums text-text-subtle">
              {delta.unchanged_count} unchanged
            </span>
          )}
        </div>
      )}

      {delta?.is_first_scan && !isRunning && (
        <span className="text-xs text-text-subtle ml-auto">Initial baseline scan</span>
      )}
    </div>
  );
}

function SummaryBar({ summary }: { summary: OpportunitiesSummary }) {
  const total = summary.total;
  if (total === 0) return null;

  const segs = [
    { key: 'critical', count: summary.critical, color: SEVERITY_BAR.critical },
    { key: 'warning', count: summary.warning, color: SEVERITY_BAR.warning },
    { key: 'info', count: summary.info, color: SEVERITY_BAR.info },
  ].filter(s => s.count > 0);

  return (
    <div className="space-y-2">
      <div className="flex h-1.5 overflow-hidden rounded-full bg-surface-raised">
        {segs.map(({ key, count, color }) => (
          <div key={key} className={cn('h-full', color)} style={{ width: `${(count / total) * 100}%` }} />
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-3 text-xs tabular-nums">
        <div className="flex gap-3 text-text-muted">
          {segs.map(({ key, count, color }) => (
            <span key={key} className="flex items-center gap-1.5">
              <span className={cn('inline-block h-2 w-2 rounded-full', color)} />
              {count} {key}
            </span>
          ))}
        </div>
        {summary.actionable_count > 0 && (
          <span className="font-semibold text-amber-800 dark:text-amber-300">
            {summary.actionable_count} actionable
          </span>
        )}
        {summary.dismissed > 0 && (
          <span className="flex items-center gap-1 text-text-subtle">
            <EyeOff className="h-3 w-3" />
            {summary.dismissed} dismissed
          </span>
        )}
      </div>
      {/* Analyzer breakdown */}
      {summary.top_analyzers && summary.top_analyzers.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {summary.top_analyzers.map(({ analyzer, count }) => (
            <span
              key={analyzer}
              className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-surface-raised px-2 py-0.5 text-xs text-text-muted font-medium"
            >
              {analyzer.replace(/_/g, ' ')}
              <span className="font-semibold tabular-nums text-text">{count}</span>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function OpportunityCard({
  item,
  onDismiss,
  onRestore,
}: {
  item: OpportunityItem;
  onDismiss: (id: string) => void;
  onRestore: (id: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const isDismissed = item.state === 'dismissed';

  return (
    <div
      className={cn(
        'border-b border-border-subtle px-4 py-3.5 transition-colors',
        isDismissed ? 'opacity-60' : 'hover:bg-surface-raised/50',
      )}
    >
      <div className="flex items-start gap-3">
        {/* Severity indicator */}
        <div
          className={cn(
            'mt-1 shrink-0 w-1 h-8 rounded-full',
            SEVERITY_BAR[item.severity] || SEVERITY_BAR.info,
          )}
        />

        <div className="flex-1 min-w-0 flex flex-col gap-2">
          {/* Title row */}
          <div className="flex items-start justify-between gap-3">
            <button
              type="button"
              aria-expanded={expanded}
              className="text-left text-sm font-medium leading-snug text-text hover:text-primary transition-colors"
              onClick={() => setExpanded(!expanded)}
            >
              {item.title}
            </button>
            <div className="flex shrink-0 items-center gap-1.5">
              <Badge text={item.priority} colorClass={PRIORITY_COLORS[item.priority] || PRIORITY_COLORS.P2} />
              <Badge text={item.severity} colorClass={SEVERITY_COLORS[item.severity] || SEVERITY_COLORS.info} />
              <Badge text={item.effort} colorClass={EFFORT_COLORS[item.effort] || EFFORT_COLORS.medium} />
            </div>
          </div>

          {/* Meta row */}
          <div className="flex flex-wrap items-center gap-2 text-xs text-text-muted">
            <span className="font-mono text-xs bg-surface-raised border border-border-subtle px-1.5 py-0.5 rounded text-text-muted">
              {item.id}
            </span>
            <span className="text-xs text-text-subtle">
              {SOURCE_LABELS[item.source] || item.source}
            </span>
            {item.affected_files.length > 0 && (
              <span className="truncate font-mono text-xs text-text-muted">
                {item.affected_files.length} file{item.affected_files.length > 1 ? 's' : ''}
              </span>
            )}
          </div>

          {/* Suggested action */}
          {item.suggested_action && !expanded && (
            <div className="rounded-md bg-surface-raised/60 px-3 py-2 text-xs text-text-muted border border-border-subtle">
              <span className="font-semibold text-text">Action:</span> {item.suggested_action}
            </div>
          )}

          {/* Expanded details */}
          {expanded && (
            <div className="space-y-2 mt-1">
              {item.description && (
                <p className="text-xs text-text-muted leading-relaxed">{item.description}</p>
              )}
              {item.suggested_action && (
                <div className="rounded-md bg-surface-raised/60 px-3 py-2 text-xs text-text-muted border border-border-subtle">
                  <span className="font-semibold text-text">Action:</span> {item.suggested_action}
                </div>
              )}
              {item.affected_files.length > 0 && (
                <div className="rounded-md bg-surface-raised/60 px-3 py-2 text-xs font-mono text-text-muted border border-border-subtle">
                  {item.affected_files.slice(0, 5).map(f => (
                    <div key={f} className="truncate">{f}</div>
                  ))}
                  {item.affected_files.length > 5 && (
                    <div className="text-text-subtle">+{item.affected_files.length - 5} more</div>
                  )}
                </div>
              )}
              {item.mcp_command && (
                <div className="flex items-center gap-2">
                  <CopyBtn text={item.mcp_command} label="Copy MCP Command" />
                </div>
              )}
            </div>
          )}
        </div>

        {/* Dismiss/Restore button */}
        <button
          type="button"
          className={cn(
            'mt-0.5 shrink-0 p-1 rounded transition-colors',
            isDismissed
              ? 'text-text-muted hover:text-emerald-700 dark:hover:text-emerald-300 hover:bg-emerald-500/10'
              : 'text-text-muted hover:text-red-700 dark:hover:text-red-300 hover:bg-red-500/10',
          )}
          onClick={() => isDismissed ? onRestore(item.id) : onDismiss(item.id)}
          title={isDismissed ? 'Restore' : 'Dismiss'}
          aria-label={isDismissed ? `Restore ${item.title}` : `Dismiss ${item.title}`}
        >
          {isDismissed ? <RotateCcw className="h-3.5 w-3.5" /> : <X className="h-3.5 w-3.5" />}
        </button>
      </div>
    </div>
  );
}

// ── Analyzer Group (collapsible) ───────────────────────────────

function AnalyzerGroup({
  analyzer,
  items,
  onDismiss,
  onRestore,
}: {
  analyzer: string;
  items: OpportunityItem[];
  onDismiss: (id: string) => void;
  onRestore: (id: string) => void;
}) {
  // Default: expand critical/warning groups, collapse info/suggestion
  const hasHighSeverity = items.some(i => i.severity === 'critical' || i.severity === 'warning');
  const [expanded, setExpanded] = useState(hasHighSeverity);

  // Severity counts for the header
  const sevCounts: Record<string, number> = {};
  for (const i of items) sevCounts[i.severity] = (sevCounts[i.severity] || 0) + 1;

  return (
    <div className="border-b border-border">
      <button
        type="button"
        aria-expanded={expanded}
        className="w-full flex items-center justify-between px-4 py-2.5 hover:bg-surface-raised/50 transition-colors"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-center gap-2.5">
          <ChevronDown
            className={cn(
              'h-3.5 w-3.5 text-text-muted transition-transform',
              !expanded && '-rotate-90',
            )}
          />
          <span className="text-xs font-semibold text-text capitalize">
            {analyzer.replace(/_/g, ' ')}
          </span>
          <span className="text-xs tabular-nums text-text-muted bg-surface-raised border border-border-subtle rounded-full px-2 py-0.5 font-medium">
            {items.length}
          </span>
        </div>
        <div className="flex items-center gap-1">
          {Object.entries(sevCounts).map(([sev, count]) => (
            <Badge
              key={sev}
              text={`${count} ${sev}`}
              colorClass={SEVERITY_COLORS[sev] || SEVERITY_COLORS.info}
            />
          ))}
        </div>
      </button>
      {expanded && (
        <div>
          {items.map(item => (
            <OpportunityCard
              key={item.id}
              item={item}
              onDismiss={onDismiss}
              onRestore={onRestore}
            />
          ))}
        </div>
      )}
    </div>
  );
}

// ── Portaled Menu Overlay (escapes overflow-hidden stage containers) ──

function PortaledMenu({
  open,
  anchorRef,
  align = 'left',
  minWidth = 140,
  onClose,
  children,
}: {
  open: boolean;
  anchorRef: React.RefObject<HTMLElement | null>;
  align?: 'left' | 'right';
  minWidth?: number;
  onClose: () => void;
  children: React.ReactNode;
}) {
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);

  useEffect(() => {
    if (!open) return;

    const updatePos = () => {
      const rect = anchorRef.current?.getBoundingClientRect();
      if (!rect) return;
      const vw = typeof window !== 'undefined' ? window.innerWidth : 1280;
      const rawLeft = align === 'right' ? rect.right - minWidth : rect.left;
      const clampedLeft = Math.max(8, Math.min(rawLeft, vw - minWidth - 8));
      setPos({ top: rect.bottom + 4, left: clampedLeft });
    };

    updatePos();

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }
    };

    window.addEventListener('resize', updatePos);
    window.addEventListener('scroll', updatePos, true);
    document.addEventListener('keydown', handleKeyDown, true);
    return () => {
      window.removeEventListener('resize', updatePos);
      window.removeEventListener('scroll', updatePos, true);
      document.removeEventListener('keydown', handleKeyDown, true);
    };
  }, [open, anchorRef, align, minWidth, onClose]);

  if (!open || !pos || typeof document === 'undefined') return null;

  return createPortal(
    <>
      <div
        className="fixed inset-0 z-[90]"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        role="menu"
        className="fixed z-[91] rounded-md border border-border bg-surface shadow-lg overflow-hidden"
        style={{ top: pos.top, left: pos.left, minWidth }}
      >
        {children}
      </div>
    </>,
    document.body,
  );
}

// ── Filter dropdown ────────────────────────────────────────────

function FilterDropdown({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string | null;
  options: { id: string; label: string; count?: number }[];
  onChange: (v: string | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);

  return (
    <div className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        className={cn(
          'flex items-center gap-1 px-2 py-1 text-xs font-medium rounded-md transition-colors border',
          value
            ? 'border-primary/50 bg-primary/10 text-primary'
            : 'border-border bg-surface-raised text-text-muted hover:text-text',
        )}
        onClick={() => setOpen((prev) => !prev)}
      >
        {value ? `${label}: ${value}` : label}
        <ChevronDown className="h-3 w-3" />
      </button>

      <PortaledMenu
        open={open}
        anchorRef={triggerRef}
        align="left"
        minWidth={150}
        onClose={() => setOpen(false)}
      >
        <button
          type="button"
          role="menuitem"
          className="w-full px-3 py-1.5 text-xs text-left text-text-muted hover:bg-surface-raised hover:text-text transition-colors"
          onClick={() => { onChange(null); setOpen(false); }}
        >
          All
        </button>
        {options.map(opt => (
          <button
            key={opt.id}
            type="button"
            role="menuitem"
            className={cn(
              'w-full px-3 py-1.5 text-xs text-left hover:bg-surface-raised transition-colors flex justify-between gap-3',
              value === opt.id ? 'text-primary font-medium' : 'text-text',
            )}
            onClick={() => { onChange(opt.id); setOpen(false); }}
          >
            <span>{opt.label}</span>
            {opt.count != null && <span className="tabular-nums text-text-muted">{opt.count}</span>}
          </button>
        ))}
      </PortaledMenu>
    </div>
  );
}

// ── Main Panel ─────────────────────────────────────────────────

export function OpportunitiesPanel({
  items,
  summary,
  loading,
  refreshing,
  error,
  onRefresh,
  onDismiss,
  onRestore,
  onExport,
  categoryFilter,
  onCategoryFilterChange,
  priorityFilter,
  onPriorityFilterChange,
  sourceFilter,
  onSourceFilterChange,
  showDismissed,
  onShowDismissedChange,
  agentStatus,
  className,
}: OpportunitiesPanelProps) {
  const [exportOpen, setExportOpen] = useState(false);
  const [groupByAnalyzer, setGroupByAnalyzer] = useState(false);
  const exportBtnRef = useRef<HTMLDivElement>(null);

  // Apply client-side filters
  const filteredItems = useMemo(() => {
    let result = items;

    if (!showDismissed) {
      result = result.filter(i => i.state !== 'dismissed');
    }
    if (categoryFilter) {
      result = result.filter(i => i.category === categoryFilter);
    }
    if (priorityFilter) {
      const maxPrio = PRIO_RANK[priorityFilter] ?? 9;
      result = result.filter(i => (PRIO_RANK[i.priority] ?? 9) <= maxPrio);
    }
    if (sourceFilter) {
      result = result.filter(i => i.source === sourceFilter);
    }

    // Sort: priority → severity
    result.sort((a, b) => {
      const pa = PRIO_RANK[a.priority] ?? 9;
      const pb = PRIO_RANK[b.priority] ?? 9;
      if (pa !== pb) return pa - pb;
      return (SEV_RANK[a.severity] ?? 9) - (SEV_RANK[b.severity] ?? 9);
    });

    return result;
  }, [items, showDismissed, categoryFilter, priorityFilter, sourceFilter]);

  // Group items by analyzer for the grouped view
  const groupedItems = useMemo(() => {
    if (!groupByAnalyzer) return null;
    const groups: Record<string, OpportunityItem[]> = {};
    for (const item of filteredItems) {
      const key = item.analyzer || 'unknown';
      if (!groups[key]) groups[key] = [];
      groups[key].push(item);
    }
    // Sort groups by highest-severity item in each group
    return Object.entries(groups).sort(([, a], [, b]) => {
      const sa = Math.min(...a.map(i => SEV_RANK[i.severity] ?? 9));
      const sb = Math.min(...b.map(i => SEV_RANK[i.severity] ?? 9));
      return sa - sb;
    });
  }, [filteredItems, groupByAnalyzer]);

  // Build filter options from data
  const categoryOptions = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const i of items) counts[i.category] = (counts[i.category] || 0) + 1;
    return Object.entries(counts).map(([id, count]) => ({ id, label: id, count })).sort((a, b) => b.count - a.count);
  }, [items]);

  const sourceOptions = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const i of items) counts[i.source] = (counts[i.source] || 0) + 1;
    return Object.entries(counts).map(([id, count]) => ({ id, label: SOURCE_LABELS[id] || id, count })).sort((a, b) => b.count - a.count);
  }, [items]);

  const prioOptions = [
    { id: 'P0', label: 'P0 — Critical' },
    { id: 'P1', label: 'P1 — Warning' },
    { id: 'P2', label: 'P2 — Info' },
    { id: 'P3', label: 'P3 — All' },
  ];

  const hasFilters = !!(categoryFilter || priorityFilter || sourceFilter);

  // Empty state
  if (!loading && items.length === 0 && !error) {
    return (
      <div className={cn('flex h-full flex-col items-center justify-center gap-4 bg-surface p-8 text-center text-text', className)}>
        <Lightbulb className={cn('h-12 w-12 text-text-subtle', refreshing && 'animate-pulse')} />
        <p className="text-sm font-medium text-text">
          {refreshing ? 'Scanning for opportunities...' : 'No opportunities yet'}
        </p>
        {!refreshing && (
          <>
            <p className="text-xs text-text-muted max-w-xs">
              Run a health scan to discover architecture issues, tech debt, naming problems, and more.
            </p>
            <Button variant="default" size="sm" onClick={onRefresh} className="gap-1.5 mt-2">
              <RefreshCw className="h-3.5 w-3.5" />
              Scan Now
            </Button>
          </>
        )}
      </div>
    );
  }

  return (
    <div className={cn('flex h-full flex-col bg-surface text-text', className)}>
      {/* ── Top bar: Actions ──────────────────────────────────── */}
      <div className="flex flex-wrap items-center justify-between border-b border-border bg-surface px-3 py-2 gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="default"
            size="sm"
            onClick={onRefresh}
            disabled={refreshing}
            className="gap-1 h-7 text-xs"
          >
            {refreshing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            {refreshing ? 'Scanning...' : 'Refresh'}
          </Button>

          {/* Filter buttons */}
          <div className="flex items-center gap-1.5">
            <Filter className="h-3.5 w-3.5 text-text-muted" />
            <FilterDropdown
              label="Priority"
              value={priorityFilter}
              options={prioOptions}
              onChange={onPriorityFilterChange}
            />
            <FilterDropdown
              label="Category"
              value={categoryFilter}
              options={categoryOptions}
              onChange={onCategoryFilterChange}
            />
            <FilterDropdown
              label="Source"
              value={sourceFilter}
              options={sourceOptions}
              onChange={onSourceFilterChange}
            />
          </div>

          {hasFilters && (
            <button
              type="button"
              className="text-xs font-medium text-primary hover:underline transition-colors"
              onClick={() => {
                onCategoryFilterChange(null);
                onPriorityFilterChange(null);
                onSourceFilterChange(null);
              }}
            >
              Clear filters
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {/* Dismissed toggle */}
          <button
            type="button"
            aria-pressed={showDismissed}
            className={cn(
              'flex items-center gap-1 px-2 py-1 text-xs rounded-md transition-colors tabular-nums',
              showDismissed ? 'text-text bg-surface-raised border border-border' : 'text-text-muted hover:text-text hover:bg-surface-raised',
            )}
            onClick={() => onShowDismissedChange(!showDismissed)}
            title={showDismissed ? 'Hide dismissed' : 'Show dismissed'}
          >
            {showDismissed ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
            {summary?.dismissed || 0}
          </button>

          {/* Group by analyzer toggle */}
          <button
            type="button"
            aria-pressed={groupByAnalyzer}
            className={cn(
              'flex items-center gap-1 px-2 py-1 text-xs font-medium rounded-md transition-colors border',
              groupByAnalyzer
                ? 'border-primary/50 bg-primary/10 text-primary'
                : 'border-border bg-surface-raised text-text-muted hover:text-text',
            )}
            onClick={() => setGroupByAnalyzer(!groupByAnalyzer)}
            title="Group items by analyzer"
          >
            Group
          </button>

          {/* Export dropdown */}
          <div className="relative" ref={exportBtnRef}>
            <Button
              variant="ghost"
              size="sm"
              aria-haspopup="menu"
              aria-expanded={exportOpen}
              onClick={() => setExportOpen((prev) => !prev)}
              className="gap-1 h-7 text-xs"
            >
              <Download className="h-3.5 w-3.5" />
              Export
              <ChevronDown className="h-3 w-3" />
            </Button>
            <PortaledMenu
              open={exportOpen}
              anchorRef={exportBtnRef}
              align="right"
              minWidth={150}
              onClose={() => setExportOpen(false)}
            >
              {EXPORT_FORMATS.map(fmt => {
                const Icon = fmt.icon;
                return (
                  <button
                    key={fmt.id}
                    type="button"
                    role="menuitem"
                    className="w-full px-3 py-2 text-xs text-left text-text hover:bg-surface-raised transition-colors flex items-center gap-2"
                    onClick={() => { onExport(fmt.id); setExportOpen(false); }}
                  >
                    <Icon className="h-3.5 w-3.5 text-text-muted" />
                    {fmt.label}
                  </button>
                );
              })}
            </PortaledMenu>
          </div>
        </div>
      </div>

      {/* ── Summary bar ──────────────────────────────────────── */}
      {summary && summary.total > 0 && (
        <div className="px-4 py-3 border-b border-border-subtle space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs text-text-muted tabular-nums">
              <span className="font-semibold text-text">{filteredItems.length}</span>
              {filteredItems.length !== summary.total && ` of ${summary.total}`} opportunities
            </span>
            {summary.last_refresh && (
              <span className="text-xs text-text-subtle">
                Last: {new Date(summary.last_refresh).toLocaleString()}
              </span>
            )}
          </div>
          <SummaryBar summary={summary} />
        </div>
      )}

      {/* ── Phase 66: Agent status banner ─────────────────── */}
      {agentStatus && <AgentStatusBanner agent={agentStatus} />}

      {/* ── Error bar ────────────────────────────────────────── */}
      {error && (
        <div className="px-4 py-2 bg-red-500/10 text-red-700 dark:text-red-300 text-xs border-b border-red-600/25 dark:border-red-400/30">
          {error}
        </div>
      )}

      {/* ── Loading state ────────────────────────────────────── */}
      {loading && items.length === 0 && (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 p-8">
          <Loader2 className="h-8 w-8 text-text-muted animate-spin" />
          <p className="text-xs text-text-muted">Loading opportunities...</p>
        </div>
      )}

      {/* ── Item list ────────────────────────────────────────── */}
      {filteredItems.length > 0 && (
        <div className="flex-1 overflow-auto">
          {groupByAnalyzer && groupedItems ? (
            // Grouped view
            groupedItems.map(([analyzer, groupItems]) => (
              <AnalyzerGroup
                key={analyzer}
                analyzer={analyzer}
                items={groupItems}
                onDismiss={onDismiss}
                onRestore={onRestore}
              />
            ))
          ) : (
            // Flat view
            filteredItems.map(item => (
              <OpportunityCard
                key={item.id}
                item={item}
                onDismiss={onDismiss}
                onRestore={onRestore}
              />
            ))
          )}
        </div>
      )}

      {/* ── Empty after filter ───────────────────────────────── */}
      {!loading && filteredItems.length === 0 && items.length > 0 && (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 p-8 text-center">
          <Filter className="h-8 w-8 text-text-subtle" />
          <p className="text-sm font-medium text-text">No matches</p>
          <p className="text-xs text-text-muted">
            {hasFilters
              ? 'Try adjusting filters or clearing them.'
              : 'All items are dismissed. Toggle dismiss visibility above.'}
          </p>
        </div>
      )}

      {/* ── Bottom helper ────────────────────────────────────── */}
      {filteredItems.length > 0 && (
        <div className="border-t border-border bg-surface-raised px-4 py-2 flex flex-wrap items-center justify-between gap-2 text-xs text-text-muted">
          <span>
            Export: <code className="font-mono text-text">prep opportunities --format sarif | json | csv | ai_prompt</code>
          </span>
          <span>
            MCP: <code className="font-mono text-text">prep_audit</code>
          </span>
        </div>
      )}
    </div>
  );
}
