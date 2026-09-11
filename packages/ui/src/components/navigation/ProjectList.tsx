import type { ReactNode } from 'react';
import type { ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { FolderPlus, SlidersHorizontal } from 'lucide-react';
import { Button } from '../primitives/Button';
import { ProjectRowIndicators } from './ProjectRowIndicators';

export interface ProjectListProps {
  projects: ProjectSummary[];
  selectedProjectId?: string;
  onProjectSelect: (projectId: string) => void;
  onAddProject: () => void;
  /**
   * Click-to-unarchive for a locked row. The operations panel offers the same
   * thing by name; this is the pre-existing shortcut and the only reason a
   * locked row responds to a click at all.
   */
  onUnarchiveProject?: (projectId: string) => void;
  /**
   * ID of the project that currently holds exclusive priority, if any.
   * Read-only. It is a list-level fact — it depends on the other rows — so the
   * list derives `deprioritized` per row and hands it to ProjectRowIndicators,
   * which owns the glyph.
   */
  exclusiveProjectId?: string | null;
  isPro?: boolean;
  /**
   * The sidebar is collapsed to its 64px rail (`Sidebar.tsx:86` — `w-16`). The
   * rows stay, because a collapsed sidebar must still be able to switch
   * projects; the sidebar chrome this component hosts does not fit at that width
   * and is suppressed. It is suppressed here as well as at the call site: the
   * call site stops the components mounting, this stops any other caller laying
   * out a rail it cannot fill.
   */
  collapsed?: boolean;
  /** Open or close the operations panel for a project. Receives the project id. */
  onToggleOperations?: (projectId: string) => void;
  /**
   * Id of the project whose operations panel is open, or null.
   *
   * The panel binds to its own project, not to `selectedProjectId` (contract
   * §8): a locked row can never become the selected row on the Free tier
   * (`handleClick`, `:72-82`, returns before `onClick()`), so a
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
  onUnarchive?: () => void;
  /** Whether another project holds exclusive priority. */
  deprioritized?: boolean;
  /** Opens or closes this row's operations panel. Absent = no trigger. */
  onToggleOperations?: () => void;
  /** Whether this row's operations panel is the one currently open. */
  operationsOpen?: boolean;
  /** Render the 64px rail row instead of the full row. */
  collapsed?: boolean;
}

/**
 * ProjectListItem - Single project row in the sidebar.
 *
 * The row reports; the operations panel changes. The only control on the row
 * besides the name is the operations trigger.
 */
function ProjectListItem({ project, selected, isPro, onClick, onUnarchive, deprioritized, onToggleOperations, operationsOpen, collapsed = false }: ProjectListItemProps) {
  const rawStatus = project.activity_status ?? 'active';
  // In Pro tier, there are no locked projects — only active/inactive.
  // Force any stale locked from a race condition to "inactive".
  const status = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;
  const isLocked = status === 'locked';
  const isInactive = status === 'inactive';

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

  // ── The 64px rail ───────────────────────────────────────────────────────
  // A different layout, not a filter over the expanded row. At `w-16`
  // (Sidebar.tsx:86) the content box is 64 − 8 (`px-1`) − 2 (`border-l-2`) =
  // 54px, against 28px under the expanded row's `px-4` + `border-l-4`. The three
  // parts stack — identity, then the report, then the one control — and the
  // strip wraps at this width rather than overflowing into `overflow-hidden`.
  if (collapsed) {
    const monogram = project.name.trim().slice(0, 2).toUpperCase() || '?';
    return (
      <div
        data-project-id={project.id}
        className={cn(
          'w-full px-1 py-2 border-b border-border group relative overflow-hidden',
          'hover:bg-surface-raised transition-colors cursor-pointer',
          selected ? 'bg-surface-raised border-l-2 border-l-primary' : 'border-l-2 border-l-transparent',
          // Contract §4, carried forward from Task 1 verbatim: --background is
          // the one ground token that differs from the list's --surface in BOTH
          // themes, and the rail carries the cue where the fill delta is thin.
          // ProjectList.tokens.test.ts extracts the FIRST locked-row background
          // branch in this file and resolves it through the real token tables,
          // so this string and the expanded row's must stay byte-identical --
          // and no comment in this file may spell that branch out literally, or
          // the extractor matches the comment instead of the code.
          isLocked && 'bg-background hover:bg-background border-l-border',
          isInactive && 'opacity-90',
        )}
        // No role, no tabIndex, no onKeyDown, no aria-label on the wrapper
        // (contract §9). A container with role="button" drops its descendants'
        // semantics and a container aria-label replaces them outright — either
        // one silences the indicator strip, which is the whole reason the rail
        // is worth keeping. The click here is a mouse convenience for the row
        // background; the keyboard path is the monogram button.
        onClick={handleClick}
      >
        <div className="flex flex-col items-center gap-1 relative z-10">
          {/* Contract §9: the collapsed row keeps an abbreviated visible label
              plus title={project.name}, so identity is never hidden entirely.
              The aria-label here is on a leaf control and overrides only the
              monogram — the strip is its sibling, not its child. */}
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); handleClick(); }}
            aria-label={project.name}
            title={project.name}
            className={cn(
              'w-full text-center text-[11px] font-medium uppercase tracking-wide',
              'bg-transparent border-0 p-0 rounded-sm text-text-muted hover:text-text transition-colors',
              'focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary',
              isLocked && 'opacity-40',
            )}
          >
            {monogram}
          </button>

          <ProjectRowIndicators
            project={project}
            isPro={isPro}
            deprioritized={deprioritized}
            collapsed
          />

          {onToggleOperations && (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onToggleOperations(); }}
              aria-label={`Project operations for ${project.name}`}
              aria-expanded={!!operationsOpen}
              title="Project operations"
              className={cn(
                'p-0.5 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-all relative z-20 pointer-events-auto',
                // The same calm rule as the expanded row (contract §8): permanent
                // on the selected row, on the row whose panel is open, and on
                // locked rows, which cannot be selected and would otherwise have
                // no reachable controls at all.
                !(selected || operationsOpen || isLocked) && 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100',
              )}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      data-project-id={project.id}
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
      // row holds a real button — the name below — and the operations trigger,
      // and interactive content inside role="button" is invalid ARIA. It was
      // also concretely wrong: a keypress on a nested control bubbled to the
      // row's own handler (stopPropagation on a click handler does not
      // intercept a keydown) AND fired the control's default activation, two
      // handlers per keystroke; and the handler never called preventDefault,
      // so Space scrolled the sidebar.
      // The click below stays as a mouse convenience for the row background.
      // The keyboard path is the name button.
      onClick={handleClick}
    >
      {isLocked && (
        /* Positioning host for the padlock only - no fill. It sits at
           z-0 beneath the row content (`relative z-10`), so it cannot dim
           anything; the content's own `opacity-40` does that. A second
           wash in the row's own ground token would composite to zero. The
           recess lives on the row element's isLocked branch. */
        <div className="absolute inset-0 z-0 flex items-center justify-center pointer-events-none" />
      )}
      <div className="flex items-center justify-between gap-2 relative z-10">
        <div className={cn("flex items-center gap-1.5 min-w-0", isLocked && "opacity-40")}>
          {/* Contract §9: selection is a real <button>, so the operations
              trigger is a sibling rather than a control nested inside a
              role="button" div. The row's accessible name still comes from
              its text content — never from an aria-label, which would
              override every indicator beside it. */}
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); handleClick(); }}
            title={project.path}
            className="font-medium text-sm truncate max-w-[200px] text-left bg-transparent border-0 p-0 rounded-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary"
          >
            {project.name}
          </button>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <ProjectRowIndicators
            project={project}
            isPro={isPro}
            deprioritized={deprioritized}
          />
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
                // controls have to sit above it.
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
        </div>
      </div>
      <span className={cn("text-xs text-text-muted truncate block mt-1 relative z-10", isLocked && "opacity-40")}>
        {project.path}
      </span>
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
  onUnarchiveProject,
  exclusiveProjectId,
  isPro = false,
  onToggleOperations,
  operationsProjectId = null,
  collapsed = false,
  extraActions,
  beforeActions,
  className,
}: ProjectListProps) {
  return (
    <div className={cn('flex flex-col h-full bg-surface overflow-hidden relative', className)}>
      {/* Scrollable Project List */}
      <div className="flex-1 overflow-y-auto">
        {projects.length === 0 ? (
          collapsed ? (
            <div className="px-1 py-4 text-center text-text-muted text-sm" title="No projects yet">
              <span aria-hidden="true">—</span>
              <span className="sr-only">No projects yet</span>
            </div>
          ) : (
            <div className="p-4 text-center text-text-muted text-sm italic py-8">
              No projects yet
            </div>
          )
        ) : (
          projects.map((project) => (
            <ProjectListItem
              key={project.id}
              project={project}
              selected={project.id === selectedProjectId}
              isPro={isPro}
              onClick={() => onProjectSelect(project.id)}
              onUnarchive={onUnarchiveProject ? () => onUnarchiveProject(project.id) : undefined}
              deprioritized={!!exclusiveProjectId && exclusiveProjectId !== project.id}
              onToggleOperations={onToggleOperations ? () => onToggleOperations(project.id) : undefined}
              operationsOpen={operationsProjectId === project.id}
              collapsed={collapsed}
            />
          ))
        )}
      </div>
      {/* The rail has no room for the sidebar chrome this component hosts. The
          call site gates the same two props on the same flag, which is what
          stops the queue and the second gateway from mounting at all; this is
          the backstop for every other caller. */}
      {!collapsed && beforeActions && (
        <div className="flex-shrink-0 border-t border-border">
          {beforeActions}
        </div>
      )}
      <div className={cn('px-2 py-2 border-t border-border flex gap-1.5', collapsed && 'justify-center')}>
        {collapsed ? (
          <Button
            onClick={onAddProject}
            variant="outline"
            size="icon-sm"
            className="bg-surface hover:bg-surface-raised"
            icon={FolderPlus}
            aria-label="Add project"
            title="Add project"
          />
        ) : (
          <>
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
          </>
        )}
      </div>
    </div>
  );
}
