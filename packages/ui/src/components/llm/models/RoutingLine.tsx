import { cn } from '../../../lib/utils';
import { StatusGlyph } from './StatusGlyph';
import type { RoleStatus } from './roles';

export interface RoutingStage {
  /** Pipeline vocabulary: Search, Sync, Enrich, Archeology. */
  label: string;
  /** What it runs on, short. */
  value: string;
  status: RoleStatus;
  /** Anchor id of the row that configures it. */
  target: string;
}

/**
 * Answers "which model feeds which part of the pipeline" in one band.
 * Stages read in pipeline order; each one links to the row that sets it.
 */
export function RoutingLine({ stages, onJump, className }: {
  stages: RoutingStage[];
  onJump: (target: string) => void;
  className?: string;
}) {
  return (
    <nav aria-label="Model routing" className={className}>
      <ol className="grid grid-cols-2 sm:grid-cols-4 gap-px overflow-hidden rounded-lg border border-border-subtle bg-border-subtle">
        {stages.map((s) => (
          <li key={s.label} className="min-w-0 bg-background">
            <button
              type="button"
              onClick={() => onJump(s.target)}
              className={cn(
                'flex w-full min-w-0 flex-col items-start gap-1 px-3 py-2.5 text-left transition-colors',
                'hover:bg-surface-raised/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary',
              )}
            >
              <span className="text-xs text-text-muted">{s.label}</span>
              <span className="flex w-full min-w-0 items-center gap-1.5">
                <StatusGlyph status={s.status} showLabel={false} />
                <span className={cn('truncate text-sm font-medium', s.status.kind === 'unset' ? 'text-text-muted' : 'text-text')}>
                  {s.value}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </nav>
  );
}
