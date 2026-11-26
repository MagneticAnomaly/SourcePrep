import { useState } from 'react';
import { AlertCircle, AlertTriangle, Info, X, ChevronDown, ChevronUp } from 'lucide-react';
import { cn } from '../../lib/utils';
import type { BannerKind, WorkspaceBanner } from './types';

export interface BannerStackProps {
  banners: WorkspaceBanner[];
  className?: string;
}

const PRIORITY_ORDER: Record<BannerKind, number> = {
  daemon_lost: 0,
  stale_daemon: 1,
  update: 2,
  project_limit: 3,
};

function severityStyle(severity: WorkspaceBanner['severity']) {
  switch (severity) {
    case 'error':
      return {
        bar: 'bg-error/12 border-error/30 text-text',
        icon: <AlertCircle className="w-4 h-4 text-error shrink-0" aria-hidden="true" />,
        action: 'bg-error text-primary-foreground hover:opacity-90',
      };
    case 'warning':
      return {
        bar: 'bg-warning/12 border-warning/30 text-text',
        icon: <AlertTriangle className="w-4 h-4 text-warning shrink-0" aria-hidden="true" />,
        action: 'bg-surface border border-border text-text hover:bg-surface-raised',
      };
    case 'info':
    default:
      return {
        bar: 'bg-primary/10 border-primary/25 text-text',
        icon: <Info className="w-4 h-4 text-primary shrink-0" aria-hidden="true" />,
        action: 'bg-primary text-primary-foreground hover:bg-primary-hover',
      };
  }
}

/**
 * BannerStack
 *
 * In-flow single-slot priority notice bar above `WorkspaceShell`.
 * Replaces the four overlapping `position: fixed; top: 0` banners so chrome
 * and sidebar controls are never occluded.
 */
export function BannerStack({ banners, className }: BannerStackProps) {
  const [expanded, setExpanded] = useState(false);

  if (!banners.length) return null;

  const sorted = [...banners].sort(
    (a, b) => (PRIORITY_ORDER[a.kind] ?? 99) - (PRIORITY_ORDER[b.kind] ?? 99),
  );
  const primary = sorted[0];
  const overflow = sorted.slice(1);
  const visible = expanded ? sorted : [primary];

  return (
    <div
      className={cn('w-full flex flex-col shrink-0 z-30', className)}
      aria-label="System notices"
    >
      {visible.map((banner, idx) => {
        const tone = severityStyle(banner.severity);
        const isFirst = idx === 0;
        return (
          <div
            key={banner.id}
            role="alert"
            data-testid={banner.testId ?? `banner-${banner.kind}`}
            className={cn(
              'w-full border-b px-4 py-2 text-xs flex flex-wrap items-center justify-between gap-2',
              tone.bar,
            )}
          >
            <div className="flex items-center gap-2 min-w-0 flex-1">
              {tone.icon}
              <span className="font-medium leading-snug">{banner.message}</span>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {banner.actionLabel && banner.onAction && (
                <button
                  type="button"
                  onClick={banner.onAction}
                  className={cn(
                    'px-2.5 py-1 rounded-md text-xs font-medium transition-colors',
                    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                    tone.action,
                  )}
                >
                  {banner.actionLabel}
                </button>
              )}

              {isFirst && overflow.length > 0 && (
                <button
                  type="button"
                  onClick={() => setExpanded((v) => !v)}
                  aria-expanded={expanded}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-xs font-medium text-text-muted hover:text-text hover:bg-surface/60 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {expanded ? (
                    <>
                      Hide extra
                      <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" />
                    </>
                  ) : (
                    <>
                      +{overflow.length} more
                      <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
                    </>
                  )}
                </button>
              )}

              {banner.dismissible && banner.onDismiss && (
                <button
                  type="button"
                  onClick={banner.onDismiss}
                  aria-label="Dismiss notice"
                  title="Dismiss"
                  className="p-1 rounded-md text-text-muted hover:text-text hover:bg-surface/60 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <X className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
