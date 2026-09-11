import { useState, type ReactNode } from 'react';
import type { ProjectSummary, PriorityLevel } from '../../types';
import { cn } from '../../lib/utils';
import { FolderPlus, X, Lock, Star, SlidersHorizontal } from 'lucide-react';
import { Button } from '../primitives/Button';
import { Toggle } from '../primitives/Toggle';

export interface ProjectListProps {
  projects: ProjectSummary[];
  selectedProjectId?: string;
  onProjectSelect: (projectId: string) => void;
  onAddProject: () => void;
  onDeleteProject?: (projectId: string, purge?: boolean) => void;
  onArchiveProject?: (projectId: string) => void;
  onUnarchiveProject?: (projectId: string) => void;
  onToggleActive?: (projectId: string, active: boolean, touch?: boolean) => void;
  onToggleStar?: (projectId: string, isStarred: boolean) => void;
  /** Called when user clicks the star to cycle priority. */
  onCyclePriority?: (projectId: string) => void;
  /** ID of the project that currently holds exclusive priority (for red star state). */
  exclusiveProjectId?: string | null;
  isPro?: boolean;
  /** Open or close the operations panel for a project. Receives the project id. */
  onToggleOperations?: (projectId: string) => void;
  /**
   * Id of the project whose operations panel is open, or null.
   *
   * The panel binds to its own project, not to `selectedProjectId` (contract
   * §8): a locked row can never become the selected row on the Free tier
   * (`handleClick`, `:75-85`, returns before `onClick()`), so a
   * selection-gated panel would leave an archived project with no lifecycle
   * controls at all once the row's own delete and archive are removed.
   */
  operationsProjectId?: string | null;
  extraActions?: ReactNode;
  beforeActions?: ReactNode;
  className?: string;
}

export interface ProjectListItemProps {
  project: ProjectSummary;
  selected: boolean;
  isPro: boolean;
  onClick: () => void;
  onDelete?: (purge?: boolean) => void;
  onArchive?: () => void;
  onUnarchive?: () => void;
  onToggleActive?: (active: boolean) => void;
  onToggleStar?: (isStarred: boolean) => void;
  onCyclePriority?: () => void;
  /** Whether another project holds exclusive priority (shows red deprioritized star). */
  isDeprioritized?: boolean;
  /** Opens or closes this row's operations panel. Absent = no trigger. */
  onToggleOperations?: () => void;
  /** Whether this row's operations panel is the one currently open. */
  operationsOpen?: boolean;
}

/**
 * ProjectListItem - Single project row in the sidebar
 */
function ProjectListItem({ project, selected, isPro, onClick, onDelete, onArchive, onUnarchive, onToggleActive, onToggleStar, onCyclePriority, isDeprioritized, onToggleOperations, operationsOpen }: ProjectListItemProps) {
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const rawStatus = project.activity_status ?? 'active';
  // In Pro tier, there are no locked projects — only active/inactive.
  // Force any stale locked from a race condition to "inactive".
  const status = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;
  const isLocked = status === 'locked';
  const isInactive = status === 'inactive';
  
  const isToggleChecked = status === 'active';
  // Pro: always toggleable. Free: can only toggle OFF projects ON (swap active slot), can't turn off the active one.
  const isToggleDisabled = (!isPro && isToggleChecked) || isLocked;

  const handleClick = () => {
    if (isLocked && !isPro) {
      // Locked projects on Free tier shouldn't be selectable
      // Instead, they might trigger an upsell modal (handled by parent or via unarchive)
      if (onUnarchive) {
        onUnarchive();
      }
      return;
    }
    onClick();
  };

  return (
    <div
      className={cn(
        'w-full text-left px-4 py-3 border-b border-border group relative overflow-hidden',
        'hover:bg-surface-raised transition-colors cursor-pointer',
        selected ? 'bg-surface-raised border-l-4 border-l-primary' : 'border-l-4 border-l-transparent',
        // --background is the one ground token that differs from the list's
        // --surface in BOTH themes; --muted is byte-identical to --surface in
        // dark (tokens/index.css:248 vs :235) and to --surface-raised in light
        // (:187 vs :175), so it would paint nothing. hover: is pinned too, or
        // hovering a locked row restores the ground it was recessed from. The
        // rail carries the cue in light, where the fill delta is only 2pt L.
        isLocked && 'bg-background hover:bg-background border-l-border',
        isInactive && 'opacity-90', // Slightly reduce opacity for paused/read-only
      )}
      // No role="button", no tabIndex, no onKeyDown here (contract §9). This
      // row holds real buttons — the name below, the star, the toggle, the
      // delete and the operations trigger — and interactive content inside
      // role="button" is invalid ARIA. It was also concretely wrong: a keypress
      // on a nested control bubbled to the row's own handler (stopPropagation
      // on a click handler does not intercept a keydown) AND fired the
      // control's default activation, two handlers per keystroke; and the
      // handler never called preventDefault, so Space scrolled the sidebar.
      // The click below stays as a mouse convenience for the row background.
      // The keyboard path is the name button.
      onClick={handleClick}
    >
      {confirmingDelete ? (
        <div className="flex flex-col gap-2 relative z-10" onClick={(e) => e.stopPropagation()}>
          <div className="text-xs text-text-muted">
            {isPro ? "Delete project?" : "Archive or Delete?"}
          </div>
          {!isPro && (
            <div className="text-[10px] text-text-muted leading-tight mb-1">
              Archiving locks the project but saves your index data. Deleting permanently wipes it.
            </div>
          )}
          <div className="flex flex-col gap-1.5">
            {!isPro && onArchive && !isLocked && (
              <Button
                variant="outline"
                size="sm"
                onClick={(e) => { 
                  e.stopPropagation(); 
                  onArchive(); 
                  setConfirmingDelete(false); 
                }}
                className="text-xs h-7 w-full justify-start gap-1.5"
              >
                <Lock className="w-3 h-3" /> Archive (Lock)
              </Button>
            )}
            <div className="flex items-center gap-1.5">
              <Button
                variant="destructive"
                size="sm"
                onClick={(e) => { 
                  e.stopPropagation(); 
                  onDelete?.(!isPro); // purge if not pro
                  setConfirmingDelete(false); 
                }}
                className="text-xs h-7 px-2 flex-1"
              >
                Delete {isPro ? "" : "& Purge"}
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={(e) => { e.stopPropagation(); setConfirmingDelete(false); }}
                className="text-xs h-7 px-2 flex-1"
              >
                Cancel
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <>
          {isLocked && (
            /* Positioning host for the padlock only - no fill. It sits at
               z-0 beneath the row content (`relative z-10`), so it cannot dim
               anything; the content's own `opacity-40` does that. A second
               wash in the row's own ground token would composite to zero. The
               recess lives on the row element's isLocked branch. */
            <div className="absolute inset-0 z-0 flex items-center justify-center pointer-events-none">
              <div className="bg-surface p-1.5 rounded-full shadow-sm border border-border text-text-muted">
                <Lock className="w-4 h-4" />
              </div>
            </div>
          )}
          <div className="flex items-center justify-between relative z-10">
            <div className={cn("flex items-center gap-1.5 min-w-0", isLocked && "opacity-40")}>
              {(onCyclePriority || onToggleStar) && (() => {
                // Resolve priority level from new field or legacy is_starred
                const level: PriorityLevel = project.priority_level
                  ?? (project.is_starred ? 'boost' : 'none');
                const isNone = level === 'none';
                const isBoost = level === 'boost';
                const isExclusive = level === 'exclusive';

                // Visual states for the star icon
                const starClass = cn(
                  'w-4 h-4 transition-all duration-200',
                  isDeprioritized && isNone
                    ? 'text-error opacity-60'  // Red outline — deprioritized
                    : isExclusive
                      ? 'fill-primary text-primary drop-shadow-[0_0_4px_hsl(var(--primary))]'  // Gold with glow
                      : isBoost
                        ? 'fill-primary text-primary'  // Filled gold
                        : 'text-text-muted group-hover/star:text-primary opacity-20 group-hover/star:opacity-100'  // Muted outline
                );

                const tooltip = isDeprioritized && isNone
                  ? 'Queued — another project has exclusive priority'
                  : isExclusive
                    ? 'Exclusive priority (click to remove)'
                    : isBoost
                      ? 'Boosted (click for exclusive priority)'
                      : 'Click to boost priority';

                return (
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      if (onCyclePriority) {
                        onCyclePriority();
                      } else if (onToggleStar) {
                        onToggleStar(!project.is_starred);
                      }
                    }}
                    className={cn(
                      'flex-shrink-0 group/star p-0.5 -ml-1 hover:bg-surface-raised rounded transition-colors',
                      isExclusive && 'ring-1 ring-primary/40 rounded-full',
                      isDeprioritized && isNone && 'opacity-60'
                    )}
                    title={tooltip}
                  >
                    <Star className={starClass} />
                  </button>
                );
              })()}
              {/* Contract §9: selection is a real <button>, so the operations
                  trigger is a sibling rather than a control nested inside a
                  role="button" div. The row's accessible name still comes from
                  its text content — never from an aria-label, which would
                  override every indicator Task 9 puts inside it. */}
              <button
                type="button"
                onClick={(e) => { e.stopPropagation(); handleClick(); }}
                title={project.path}
                className="font-medium text-sm truncate max-w-[200px] text-left bg-transparent border-0 p-0 rounded-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary"
              >
                {project.name}
              </button>
            </div>
            
            <div className="flex items-center gap-1">
              {onToggleOperations && (
                <button
                  type="button"
                  onClick={(e) => { e.stopPropagation(); onToggleOperations(); }}
                  aria-label={`Project operations for ${project.name}`}
                  aria-expanded={!!operationsOpen}
                  title="Project operations"
                  className={cn(
                    // relative z-20 / pointer-events-auto: a locked row's
                    // padlock host is an absolutely positioned sibling, so the
                    // controls have to sit above it — the same treatment the
                    // row's own delete button already uses.
                    'p-1 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-all relative z-20 pointer-events-auto',
                    // Calm by default; permanent on the selected row, on the row
                    // whose panel is open, and on locked rows — which cannot be
                    // selected and would otherwise have no reachable controls at
                    // all (contract §8).
                    !(selected || operationsOpen || isLocked) && 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100',
                  )}
                >
                  <SlidersHorizontal className="w-3.5 h-3.5" />
                </button>
              )}
              {!isLocked && onToggleActive && (
                <div onClick={(e) => e.stopPropagation()} className="px-1" title={isToggleDisabled ? 'Cannot deactivate active project on Free tier' : 'Toggle active status'}>
                  <Toggle
                    checked={isToggleChecked}
                    onChange={onToggleActive}
                    disabled={isToggleDisabled}
                    size="sm"
                  />
                </div>
              )}
              {onDelete && (
                <button
                  onClick={(e) => { e.stopPropagation(); setConfirmingDelete(true); }}
                  className={cn(
                    "p-1 hover:bg-surface-raised rounded text-text-muted hover:text-error transition-all relative z-20 pointer-events-auto",
                    !isLocked && "opacity-0 group-hover:opacity-100"
                  )}
                  title="Remove project"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
            </div>
          </div>
          <span className={cn("text-xs text-text-muted truncate block mt-1 relative z-10", isLocked && "opacity-40")}>
            {project.path}
          </span>
        </>
      )}
    </div>
  );
}

/**
 * ProjectList - List of registered projects in sidebar
 */
export function ProjectList({
  projects,
  selectedProjectId,
  onProjectSelect,
  onAddProject,
  onDeleteProject,
  onArchiveProject,
  onUnarchiveProject,
  onToggleActive,
  onToggleStar,
  onCyclePriority,
  exclusiveProjectId,
  isPro = false,
  onToggleOperations,
  operationsProjectId = null,
  extraActions,
  beforeActions,
  className,
}: ProjectListProps) {
  return (
    <div className={cn('flex flex-col h-full bg-surface overflow-hidden relative', className)}>
      {/* Scrollable Project List */}
      <div className="flex-1 overflow-y-auto">
        {projects.length === 0 ? (
          <div className="p-4 text-center text-text-muted text-sm italic py-8">
            No projects yet
          </div>
        ) : (
          projects.map((project) => (
            <ProjectListItem
              key={project.id}
              project={project}
              selected={project.id === selectedProjectId}
              isPro={isPro}
              onClick={() => onProjectSelect(project.id)}
              onDelete={onDeleteProject ? (purge) => onDeleteProject(project.id, purge) : undefined}
              onArchive={onArchiveProject ? () => onArchiveProject(project.id) : undefined}
              onUnarchive={onUnarchiveProject ? () => onUnarchiveProject(project.id) : undefined}
              onToggleActive={onToggleActive ? (active) => onToggleActive(project.id, active, !isPro) : undefined}
              onToggleStar={onToggleStar ? (isStarred) => onToggleStar(project.id, isStarred) : undefined}
              onCyclePriority={onCyclePriority ? () => onCyclePriority(project.id) : undefined}
              isDeprioritized={!!exclusiveProjectId && exclusiveProjectId !== project.id}
              onToggleOperations={onToggleOperations ? () => onToggleOperations(project.id) : undefined}
              operationsOpen={operationsProjectId === project.id}
            />
          ))
        )}
      </div>
      {beforeActions && (
        <div className="flex-shrink-0 border-t border-border">
          {beforeActions}
        </div>
      )}
      <div className="px-2 py-2 border-t border-border flex gap-1.5">
        <Button
          onClick={onAddProject}
          variant="outline"
          size="sm"
          className="flex-1 bg-surface hover:bg-surface-raised"
          icon={FolderPlus}
        >
          Add Project
        </Button>
        {extraActions && (
          <div className="flex-1 [&>div]:w-full [&_button:first-child]:w-full">
            {extraActions}
          </div>
        )}
      </div>
    </div>
  );
}
