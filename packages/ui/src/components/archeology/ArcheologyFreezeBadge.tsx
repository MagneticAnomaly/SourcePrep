import { useState, useRef, useEffect, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { Snowflake, ShieldCheck, Eye, ClipboardCopy, RefreshCw, AlertTriangle } from 'lucide-react';
import type { ArcheologyStatus } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';

export interface ArcheologyFreezeBadgeProps {
  /** Archeology snapshot status from GET /pipeline/status (`archeology` block). */
  status: ArcheologyStatus | undefined;
  /** Open the Subsystem Blueprints view. */
  onViewBlueprints?: () => void;
  /** Copy the MCP agent prompt snippet for this project's archeology surface. */
  onCopyMcpSnippet?: () => void;
  /** Re-launch the pre-flight modal for a fresh snapshot. */
  onRerun?: () => void;
  /** Render a compact header label (e.g. "Archeology: Frozen"). */
  compact?: boolean;
  className?: string;
}

/**
 * ArcheologyFreezeBadge
 *
 * Header pill shown when a project has an active or completed archeology snapshot.
 * Its quick-action menu is portaled to `document.body` so CSS containment or
 * sticky header overflow never clips or mis-anchors it.
 */
export function ArcheologyFreezeBadge({
  status,
  onViewBlueprints,
  onCopyMcpSnippet,
  onRerun,
  compact = false,
  className,
}: ArcheologyFreezeBadgeProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const [coords, setCoords] = useState({ top: 0, right: 12 });

  const updatePosition = useCallback(() => {
    if (!triggerRef.current) return;
    const rect = triggerRef.current.getBoundingClientRect();
    setCoords({
      top: rect.bottom + 6,
      right: Math.max(8, window.innerWidth - rect.right),
    });
  }, []);

  useEffect(() => {
    if (!open) return;
    updatePosition();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    const onOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (triggerRef.current?.contains(target) || menuRef.current?.contains(target)) return;
      setOpen(false);
    };
    const onViewport = () => updatePosition();
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onOutside);
    window.addEventListener('resize', onViewport);
    window.addEventListener('scroll', onViewport, true);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onOutside);
      window.removeEventListener('resize', onViewport);
      window.removeEventListener('scroll', onViewport, true);
    };
  }, [open, updatePosition]);

  if (!status?.enabled) return null;

  const stale = status.stale;
  const frozen = status.snapshot_complete && !stale;

  const label = compact
    ? frozen
      ? 'Archeology: Frozen'
      : stale
        ? 'Archeology: Stale'
        : 'Archeology: Building'
    : frozen
      ? 'Archeology Snapshot: Complete (Frozen)'
      : stale
        ? 'Archeology Snapshot: Stale'
        : 'Archeology Snapshot: Building';

  const items: Array<{
    key: string;
    label: string;
    icon: React.ReactNode;
    action?: () => void;
  }> = [
    {
      key: 'view',
      label: 'View Subsystem Blueprints',
      icon: <Eye className="w-3.5 h-3.5" aria-hidden="true" />,
      action: onViewBlueprints,
    },
    {
      key: 'copy',
      label: 'Copy MCP Agent Prompt Snippet',
      icon: <ClipboardCopy className="w-3.5 h-3.5" aria-hidden="true" />,
      action: onCopyMcpSnippet,
    },
    {
      key: 'rerun',
      label: 'Re-Run Archeology Snapshot…',
      icon: <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />,
      action: onRerun,
    },
  ];

  return (
    <div className={cn('relative inline-flex', className)}>
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        title={
          stale
            ? 'Archeology snapshot is stale — built from an earlier tree'
            : 'Archeology snapshot is complete and frozen'
        }
        className={cn(
          'inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium rounded-md border transition-colors',
          'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
          stale
            ? 'bg-warning/10 text-warning border-warning/30 hover:bg-warning/15'
            : 'bg-primary/10 text-primary border-primary/30 hover:bg-primary/15',
        )}
        data-testid="archeology-freeze-badge"
      >
        {stale ? (
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
        ) : (
          <Snowflake className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
        )}
        <span className="truncate max-w-[220px]">{label}</span>
        {!stale && status.snapshot_complete && (
          <ShieldCheck className="w-3.5 h-3.5 shrink-0 opacity-80" aria-hidden="true" />
        )}
      </button>

      {open &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            ref={menuRef}
            role="menu"
            aria-label="Archeology snapshot actions"
            style={{ top: coords.top, right: coords.right }}
            className="fixed z-[90] min-w-[260px] bg-surface border border-border rounded-lg shadow-lg overflow-hidden"
          >
            <div className="p-2.5 border-b border-border-subtle space-y-1">
              <span className="block text-xs font-semibold text-text">
                Archeology Snapshot
              </span>
              {stale && (
                <span className="block text-xs text-warning">
                  Built from an earlier tree — re-run to refresh.
                </span>
              )}
              {status.reflexion && (
                <span className="block text-xs text-text-muted tabular-nums">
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
                  role="menuitem"
                  variant="ghost"
                  size="sm"
                  className="w-full justify-start gap-2 text-xs"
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
          </div>,
          document.body,
        )}
    </div>
  );
}
