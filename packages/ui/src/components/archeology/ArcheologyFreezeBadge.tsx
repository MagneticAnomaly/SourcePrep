import { useState, useRef, useEffect, useCallback } from 'react';
import { Snowflake, ShieldCheck, Eye, ClipboardCopy, RefreshCw, AlertTriangle } from 'lucide-react';
import type { ArcheologyStatus } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';

export interface ArcheologyFreezeBadgeProps {
  /** Archeology snapshot status from GET /pipeline/status (`archeology` block). */
  status: ArcheologyStatus | undefined;
  /** Open the Subsystem Blueprints panel (registry id 'subsystem-blueprints'). */
  onViewBlueprints?: () => void;
  /** Copy the MCP agent prompt snippet for this project's archeology surface. */
  onCopyMcpSnippet?: () => void;
  /** Re-launch the pre-flight modal for a fresh snapshot. */
  onRerun?: () => void;
  className?: string;
}

/**
 * ArcheologyFreezeBadge (Plan 2026-09-08 §5.5, addendum B4)
 *
 * Header badge shown when a project has a completed archeology snapshot.
 * The "Frozen" state derives from the manifest via /pipeline/status —
 * the UI holds no separate frozen flag. When the snapshot is stale
 * (any indexed file changed since the snapshot was built, addendum C3)
 * the badge shows a warning treatment; staleness never auto-repairs —
 * re-run is explicit through the pre-flight modal.
 */
export function ArcheologyFreezeBadge({
  status,
  onViewBlueprints,
  onCopyMcpSnippet,
  onRerun,
  className,
}: ArcheologyFreezeBadgeProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const [dropdownStyle, setDropdownStyle] = useState<React.CSSProperties>({});

  const updatePosition = useCallback(() => {
    if (!rootRef.current) return;
    const rect = rootRef.current.getBoundingClientRect();
    setDropdownStyle({
      position: 'fixed' as const,
      top: rect.bottom + 6,
      right: Math.max(8, window.innerWidth - rect.right),
      minWidth: 260,
      zIndex: 50,
    });
  }, []);

  useEffect(() => {
    if (open) updatePosition();
  }, [open, updatePosition]);

  if (!status?.enabled) return null;

  const stale = status.stale;
  const frozen = status.snapshot_complete && !stale;

  const items: Array<{
    key: string;
    label: string;
    icon: React.ReactNode;
    action?: () => void;
  }> = [
    {
      key: 'view',
      label: 'View Subsystem Blueprints',
      icon: <Eye className="w-3.5 h-3.5" />,
      action: onViewBlueprints,
    },
    {
      key: 'copy',
      label: 'Copy MCP Agent Prompt Snippet',
      icon: <ClipboardCopy className="w-3.5 h-3.5" />,
      action: onCopyMcpSnippet,
    },
    {
      key: 'rerun',
      label: 'Re-Run Archeology Snapshot…',
      icon: <RefreshCw className="w-3.5 h-3.5" />,
      action: onRerun,
    },
  ];

  return (
    <div ref={rootRef} className={cn('relative', className)}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        title={
          stale
            ? 'Archeology snapshot is stale — built from an earlier tree'
            : 'Archeology snapshot is complete and frozen'
        }
        className={cn(
          'flex items-center gap-1.5 px-2 py-1 text-xs font-medium rounded-md border transition-colors',
          stale
            ? 'bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800'
            : 'bg-violet-50 dark:bg-violet-900/30 text-violet-700 dark:text-violet-300 border-violet-200 dark:border-violet-800',
        )}
        data-testid="archeology-freeze-badge"
      >
        {stale ? (
          <AlertTriangle className="w-3.5 h-3.5" />
        ) : (
          <Snowflake className="w-3.5 h-3.5" />
        )}
        <span>
          {frozen
            ? 'Archeology Snapshot: Complete (Frozen)'
            : stale
              ? 'Archeology Snapshot: Stale'
              : 'Archeology Snapshot: Building'}
        </span>
        {!stale && status.snapshot_complete && (
          <ShieldCheck className="w-3 h-3 opacity-70" />
        )}
      </button>

      {open && (
        <>
          {/* Backdrop */}
          <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />

          {/* Quick-action popover — fixed position to escape overflow parents */}
          <div
            style={dropdownStyle}
            className="bg-surface border border-border rounded-lg shadow-lg overflow-hidden"
          >
            <div className="p-2 border-b border-border space-y-0.5">
              <span className="block text-xs font-medium text-text-muted uppercase tracking-wide">
                Archeology Snapshot
              </span>
              {stale && (
                <span className="block text-[11px] text-amber-600 dark:text-amber-400">
                  Built from an earlier tree — re-run to refresh.
                </span>
              )}
              {status.reflexion && (
                <span className="block text-[11px] text-text-muted">
                  Convergence {Math.round((status.reflexion.convergence_rate ?? 0) * 100)}%
                  {' · '}
                  {status.reflexion.divergences} divergences
                  {' · '}
                  {status.reflexion.absences} absences
                </span>
              )}
            </div>
            <div className="p-1">
              {items.map((item) => (
                <Button
                  key={item.key}
                  variant="ghost"
                  size="sm"
                  className="w-full justify-start gap-2"
                  disabled={!item.action}
                  onClick={() => {
                    setOpen(false);
                    item.action?.();
                  }}
                  data-testid={`archeology-action-${item.key}`}
                >
                  {item.icon}
                  {item.label}
                </Button>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
