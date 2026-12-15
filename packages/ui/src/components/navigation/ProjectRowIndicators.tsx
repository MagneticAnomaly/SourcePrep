import { CircleSlash, Link2Off, Lock, RefreshCw, Star } from 'lucide-react';
import type { ActivityStatus, PriorityLevel, ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { StatusBadge, STATUS_DOT_BASE } from '../status/StatusBadge';

export interface ProjectRowIndicatorsProps {
  /** The row's project. Nothing here mutates it. */
  project: ProjectSummary;
  /** True when a different project currently holds exclusive priority. */
  deprioritized?: boolean;
  /** True in the collapsed sidebar rail, where the strip wraps instead of overflowing. */
  collapsed?: boolean;
  className?: string;
}

const ACTIVITY_LABEL: Record<ActivityStatus, string> = {
  active: 'Active',
  inactive: 'Inactive',
  locked: 'Locked',
};

// Contract §5a: every mark clears 3:1 against both --surface grounds, computed,
// never estimated. Re-derive with
// `node packages/ui/scripts/check-indicator-contrast.mjs`.
const ACTIVITY_TONE: Record<Exclude<ActivityStatus, 'locked'>, string> = {
  active: 'bg-primary border-primary',
  inactive: 'bg-transparent border-text-muted',
};

const PRIORITY_LABEL: Record<Exclude<PriorityLevel, 'none'>, string> = {
  boost: 'Boosted priority',
  exclusive: 'Exclusive priority',
};

const AUTO_BUILD_LABEL = 'Auto-run on';
const AUTO_BUILD_EMPTY = 'Auto-run off';
const QUEUED_LABEL = 'Queued behind an exclusive project';
const QUEUED_EMPTY = 'Not queued behind an exclusive project';
const UNLINKED_LABEL = 'Project folder not found';
const UNLINKED_EMPTY = 'Project folder present';

interface SlotProps {
  /** Accessibility label for the empty slot. */
  emptyLabel: string;
  children: React.ReactNode;
  /** Whether the child is present. When false, only the empty slot is rendered. */
  present: boolean;
}

/**
 * A fixed cell that keeps its place whether the mark is present or not. Empty
 * slots are still focusable to a screen reader, announcing what is absent. The
 * grid gives every mark a permanent address so priority changes never push
 * another dot.
 */
function Slot({ children, emptyLabel, present }: SlotProps) {
  if (!present) {
    return (
      <span
        className="inline-flex items-center justify-center w-3.5 h-3.5"
        aria-label={emptyLabel}
        title={emptyLabel}
      />
    );
  }
  return (
    <span className="inline-flex items-center justify-center w-3.5 h-3.5">
      {children}
    </span>
  );
}

/**
 * The passive half of the project row: what is true about a project, with no
 * way to change any of it. Every mark has a fixed cell, so a priority star
 * appearing or disappearing never pushes the build dot or the activity dot.
 */
export function ProjectRowIndicators({
  project,
  deprioritized = false,
  collapsed = false,
  className,
}: ProjectRowIndicatorsProps) {
  // `locked` means archived, on every tier — the same rule the row applies.
  const activity: ActivityStatus = project.activity_status ?? 'active';
  const isLocked = activity === 'locked';

  const priority: PriorityLevel =
    project.priority_level ?? (project.is_starred ? 'boost' : 'none');

  const autoBuild = project.auto_rebuild_enabled ?? false;
  const statusKnown = project.status_known ?? false;
  const queued = deprioritized && priority === 'none';
  const unlinked = project.path_exists === false;

  const priorityLabel =
    priority === 'exclusive' ? PRIORITY_LABEL.exclusive : PRIORITY_LABEL.boost;
  const buildStatusLabel = statusKnown
    ? `Build status: ${project.status}`
    : 'Build status: not measured';

  return (
    <div
      className={cn(
        'grid shrink-0',
        // Expanded: six fixed columns — the four config marks, the hairline,
        // and the build mark. Collapsed: three columns, so the five marks wrap
        // 3 + 2 and the hairline is dropped.
        collapsed ? 'grid-cols-3 gap-1.5' : 'grid-cols-6 gap-1',
        className,
      )}
    >
      <Slot present emptyLabel={ACTIVITY_LABEL.locked}>
        {isLocked ? (
          <span title={ACTIVITY_LABEL.locked}>
            <Lock
              role="img"
              aria-label={ACTIVITY_LABEL.locked}
              className="w-3 h-3 text-text-muted"
            />
          </span>
        ) : (
          <span
            role="img"
            aria-label={ACTIVITY_LABEL[activity as Exclude<ActivityStatus, 'locked'>]}
            title={ACTIVITY_LABEL[activity as Exclude<ActivityStatus, 'locked'>]}
            className={cn(STATUS_DOT_BASE, ACTIVITY_TONE[activity as Exclude<ActivityStatus, 'locked'>])}
          />
        )}
      </Slot>
      <Slot present={unlinked} emptyLabel={UNLINKED_EMPTY}>
        <span title={UNLINKED_LABEL}>
          <Link2Off
            role="img"
            aria-label={UNLINKED_LABEL}
            className="w-3 h-3 text-error"
          />
        </span>
      </Slot>

      <Slot present={autoBuild} emptyLabel={AUTO_BUILD_EMPTY}>
        <span title={autoBuild ? AUTO_BUILD_LABEL : AUTO_BUILD_EMPTY}>
          <RefreshCw
            role="img"
            aria-label={AUTO_BUILD_LABEL}
            className="w-3 h-3 text-text-muted"
          />
        </span>
      </Slot>

      <Slot
        present={priority !== 'none'}
        emptyLabel="Priority: none"
      >
        <span title={priorityLabel}>
          <Star
            role="img"
            aria-label={priorityLabel}
            className={cn(
              'w-3 h-3 fill-primary text-primary',
              // Contract §4's corrected glow: --color-primary does not exist.
              priority === 'exclusive' && 'drop-shadow-[0_0_4px_hsl(var(--primary))]',
            )}
          />
        </span>
      </Slot>

      <Slot present={queued} emptyLabel={QUEUED_EMPTY}>
        <span title={queued ? QUEUED_LABEL : QUEUED_EMPTY}>
          <CircleSlash
            role="img"
            aria-label={QUEUED_LABEL}
            className="w-3 h-3 text-error"
          />
        </span>
      </Slot>

      {/* The hairline belongs to the build-status half: it separates what this
          project is configured with from what it is doing right now. It is
          visual only, never announced. */}
      {!collapsed && (
        <span
          aria-hidden="true"
          className="inline-block w-px h-3 bg-text-muted self-center justify-self-center"
        />
      )}

      <Slot
        present={statusKnown}
        emptyLabel="Build status: not measured"
      >
        <span title={buildStatusLabel}>
          <StatusBadge status={project.status} variant="dot" />
        </span>
      </Slot>
    </div>
  );
}
