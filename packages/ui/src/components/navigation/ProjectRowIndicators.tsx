import { CircleSlash, Lock, RefreshCw, Star } from 'lucide-react';
import type { ActivityStatus, PriorityLevel, ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { StatusBadge, STATUS_DOT_BASE } from '../status/StatusBadge';

export interface ProjectRowIndicatorsProps {
  /** The row's project. Nothing here mutates it. */
  project: ProjectSummary;
  /**
   * The account tier. Paid tiers have no locked state, so a project still
   * reported as locked is shown as inactive — the same rule the row applies to
   * its own styling and click behaviour. Required, so every call site is
   * checked rather than defaulted.
   */
  isPro: boolean;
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
//
//   bg-primary        5.17 light / 4.07 dark
//   border-text-muted 4.70 light / 5.78 dark
//
// The active tone is also pinned from the other side: StatusBadge's `dot`
// variant sits immediately beside this dot and its test asserts that no
// build-status tone resolves to it. --text-subtle was the draft's inactive
// tone and measures 2.71 on the light ground, which is the app's default
// theme, so it is out; --text-muted is the same grey one step darker and is
// mapped in both tailwind configs.
const ACTIVITY_TONE: Record<Exclude<ActivityStatus, 'locked'>, string> = {
  active: 'bg-primary border-primary',
  inactive: 'bg-transparent border-text-muted',
};

const PRIORITY_LABEL: Record<Exclude<PriorityLevel, 'none'>, string> = {
  boost: 'Boosted priority',
  exclusive: 'Exclusive priority',
};

// Contract §6. `config.auto_rebuild.enabled` is persisted intent; the live
// watcher starts from the separate `prep_index_auto_rebuild` flag
// (useTraceSystem.ts -> useProjectManager.ts). This glyph may report that
// auto-build is configured and nothing more.
const AUTO_BUILD_LABEL = 'Auto-build configured';

// Must not contain the word "priority": the tests assert the absence of a
// /priority/i indicator on rows whose own level is none, and the row's old
// tooltip ('Queued — another project has exclusive priority') would collide.
const QUEUED_LABEL = 'Queued behind an exclusive project';

/**
 * The passive half of the project row: what is true about a project, with no
 * way to change any of it. It takes no callbacks and renders no focusable
 * element. Every control the row used to carry now lives in the operations
 * panel.
 *
 * The strip reads left to right as *how this project is configured* — activity,
 * auto-build, priority, whether something else is holding it back — then a
 * hairline, then *what it is doing right now*.
 */
export function ProjectRowIndicators({
  project,
  isPro,
  deprioritized = false,
  collapsed = false,
  className,
}: ProjectRowIndicatorsProps) {
  // The same coercion the row applies, not a second rule: a project archived on
  // Free keeps activity_status 'locked' after an upgrade, and the row already
  // draws it un-scrimmed and selectable. The strip must agree with the row it
  // sits in. Anchor in ProjectList.tsx:
  //   const status = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;
  const rawActivity = project.activity_status ?? 'active';
  const activity: ActivityStatus =
    isPro && rawActivity === 'locked' ? 'inactive' : rawActivity;

  // Mirrors the row's own fallback exactly, so removing the star button in
  // Task 9 loses no row that only carries the legacy flag. Anchor:
  //   project.priority_level ?? (project.is_starred ? 'boost' : 'none')
  const priority: PriorityLevel =
    project.priority_level ?? (project.is_starred ? 'boost' : 'none');

  const autoBuild = project.auto_rebuild_enabled ?? false;

  // Contract §5: knowledge, not selection. projectStatuses is a never-cleared
  // per-id accumulator and buildingProjects is a live per-id set, so a status
  // that is known is truthful for any row, selected or not.
  const statusKnown = project.status_known ?? false;

  // Today's exact gate, preserved so the inversion is behaviour-neutral. The
  // scheduler actually holds every other project with an active stage, not only
  // the 'none' ones; widening this is a recorded decision, not a refactor.
  const queued = deprioritized && priority === 'none';

  return (
    <div
      className={cn(
        'flex items-center shrink-0',
        // The collapsed rail is w-16 (Sidebar.tsx); five 12px glyphs in a row
        // do not fit, so they wrap two-up instead of overflowing.
        collapsed ? 'flex-wrap justify-center gap-1' : 'gap-1.5',
        className,
      )}
    >
      {activity === 'locked' ? (
        <Lock
          role="img"
          aria-label={ACTIVITY_LABEL.locked}
          // text-muted, not text-subtle: 4.70 vs 2.71 on the light ground.
          className="w-3 h-3 text-text-muted shrink-0"
        />
      ) : (
        <span
          role="img"
          aria-label={ACTIVITY_LABEL[activity]}
          className={cn(STATUS_DOT_BASE, ACTIVITY_TONE[activity])}
        />
      )}

      {autoBuild && (
        <RefreshCw
          role="img"
          aria-label={AUTO_BUILD_LABEL}
          className="w-3 h-3 text-text-muted shrink-0"
        />
      )}

      {priority !== 'none' && (
        <Star
          role="img"
          aria-label={PRIORITY_LABEL[priority]}
          className={cn(
            'w-3 h-3 fill-primary text-primary shrink-0',
            // Contract §4's corrected form. --color-primary does not exist;
            // --primary holds a bare HSL triplet and must be wrapped at use.
            priority === 'exclusive' && 'drop-shadow-[0_0_4px_hsl(var(--primary))]',
          )}
        />
      )}

      {queued && (
        // Contract §5a names this mark: no opacity-60. The old row painted it
        // at .6 inside a button also at .6 — 1.63 light / 1.51 dark, the
        // faintest thing on the row by a wide margin — and this is the one
        // signal being preserved from the deleted star. Full strength measures
        // 3.78 / 3.88 on --surface and never drops below 3.25 on any ground.
        <CircleSlash
          role="img"
          aria-label={QUEUED_LABEL}
          className="w-3 h-3 text-error shrink-0"
        />
      )}

      {statusKnown && (
        <>
          {/* Two 10px circles that mean different things must not read as one
              control. bg-border is 1.33:1 on white — a rule nobody can see
              separates nothing — so the hairline is bg-text-muted at 4.70. In
              the wrapped rail a horizontal rule points the wrong way, so it is
              dropped rather than rotated. */}
          {!collapsed && (
            <span aria-hidden="true" className="inline-block w-px h-3 bg-text-muted shrink-0" />
          )}
          <StatusBadge status={project.status} variant="dot" />
        </>
      )}
    </div>
  );
}
