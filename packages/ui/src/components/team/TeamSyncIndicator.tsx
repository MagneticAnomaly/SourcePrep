import { useState, useRef, useEffect, useCallback } from 'react';
import { Cloud, CloudOff, RefreshCw, AlertCircle, CheckCircle2 } from 'lucide-react';
import { createPortal } from 'react-dom';
import { cn } from '../../lib/utils';
import type { SyncStatus } from '../../types';
import { Button } from '../primitives/Button';

export interface TeamSyncIndicatorProps {
  status?: SyncStatus;
  /** Optional click action inside the popover to trigger an immediate sync. */
  onSyncNow?: () => void | Promise<void>;
  className?: string;
}

export function TeamSyncIndicator({ status, onSyncNow, className }: TeamSyncIndicatorProps) {
  const [open, setOpen] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [coords, setCoords] = useState({ top: 0, right: 16 });
  const triggerRef = useRef<HTMLButtonElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);

  const updatePosition = useCallback(() => {
    if (!triggerRef.current) return;
    const rect = triggerRef.current.getBoundingClientRect();
    setCoords({
      top: rect.bottom + 8,
      right: Math.max(12, window.innerWidth - rect.right),
    });
  }, []);

  useEffect(() => {
    if (!open) return;
    updatePosition();
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    const handlePointerDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (triggerRef.current?.contains(target) || popoverRef.current?.contains(target)) return;
      setOpen(false);
    };
    const handleViewport = () => updatePosition();
    document.addEventListener('keydown', handleKey);
    document.addEventListener('mousedown', handlePointerDown);
    window.addEventListener('resize', handleViewport);
    window.addEventListener('scroll', handleViewport, true);
    return () => {
      document.removeEventListener('keydown', handleKey);
      document.removeEventListener('mousedown', handlePointerDown);
      window.removeEventListener('resize', handleViewport);
      window.removeEventListener('scroll', handleViewport, true);
    };
  }, [open, updatePosition]);

  if (!status || !status.enabled) {
    return null;
  }

  let icon = <Cloud className="w-3.5 h-3.5 text-text-muted" aria-hidden="true" />;
  let label = 'Sync Enabled';
  let colorClass = 'text-text-muted bg-surface-raised border-border hover:border-primary/40';
  let detailText = 'Team remote sync is enabled; no sync recorded yet.';

  if (status.is_syncing || syncing) {
    icon = <RefreshCw className="w-3.5 h-3.5 motion-safe:animate-spin text-primary" aria-hidden="true" />;
    label = 'Syncing…';
    colorClass = 'text-primary bg-primary/10 border-primary/30';
    detailText = 'Downloading latest index from team remote store…';
  } else if (status.error) {
    icon = <CloudOff className="w-3.5 h-3.5 text-error" aria-hidden="true" />;
    label = 'Sync Error';
    colorClass = 'text-error bg-error/10 border-error/30';
    detailText = status.error;
  } else if (status.behind_minutes !== null && status.behind_minutes > 0) {
    icon = <AlertCircle className="w-3.5 h-3.5 text-warning" aria-hidden="true" />;
    label = 'Remote Ahead';
    colorClass = 'text-warning bg-warning/10 border-warning/30';
    const mins = Math.round(status.behind_minutes);
    detailText = `A newer team index is available (${mins} min ahead).`;
  } else if (status.last_sync_at) {
    icon = <CheckCircle2 className="w-3.5 h-3.5 text-success" aria-hidden="true" />;
    label = 'Synced';
    colorClass = 'text-success bg-success/10 border-success/30';
    const commit = status.last_sync_commit ? status.last_sync_commit.slice(0, 8) : 'unknown';
    detailText = `Up to date with team index (${commit}).`;
  }

  const handleSyncClick = async () => {
    if (!onSyncNow || syncing || status.is_syncing) return;
    setSyncing(true);
    try {
      await onSyncNow();
    } finally {
      setSyncing(false);
    }
  };

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={`Team sync status: ${label}`}
        className={cn(
          'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border transition-colors',
          'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
          colorClass,
          className,
        )}
      >
        {icon}
        <span>{label}</span>
      </button>

      {open &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            ref={popoverRef}
            role="dialog"
            aria-label="Team sync details"
            className="fixed z-[90] w-72 rounded-lg border border-border bg-surface p-3.5 text-xs text-text shadow-lg"
            style={{ top: coords.top, right: coords.right }}
          >
            <div className="flex items-center justify-between gap-2 pb-2 border-b border-border-subtle">
              <span className="font-semibold text-text">Team Remote Sync</span>
              <span className="text-text-muted">{label}</span>
            </div>
            <p className="mt-2.5 text-xs text-text-muted leading-relaxed">{detailText}</p>
            {status.last_sync_commit && (
              <div className="mt-2 flex items-center justify-between text-xs text-text-muted">
                <span>Commit</span>
                <code className="font-mono text-text">{status.last_sync_commit.slice(0, 10)}</code>
              </div>
            )}
            {status.last_sync_at && (
              <div className="mt-1 flex items-center justify-between text-xs text-text-muted">
                <span>Last sync</span>
                <span className="font-mono tabular-nums text-text">
                  {new Date(
                    status.last_sync_at > 1e12 ? status.last_sync_at : status.last_sync_at * 1000,
                  ).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </span>
              </div>
            )}
            {onSyncNow && (
              <div className="mt-3 pt-2.5 border-t border-border-subtle flex justify-end">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={handleSyncClick}
                  disabled={syncing || status.is_syncing}
                  className="h-7 px-2.5 text-xs gap-1.5"
                >
                  <RefreshCw className={cn('w-3.5 h-3.5', (syncing || status.is_syncing) && 'motion-safe:animate-spin')} />
                  {syncing || status.is_syncing ? 'Syncing…' : 'Sync Now'}
                </Button>
              </div>
            )}
          </div>,
          document.body,
        )}
    </>
  );
}
