import type { ReactNode } from 'react';
import type { ProjectSummary } from '../../types';
import type { PipelineHeadline } from '../trace/stageResolver';
import { cn } from '../../lib/utils';
import { FolderPlus, SlidersHorizontal, Lock, ArchiveRestore } from 'lucide-react';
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
   * When true, renders a calm 1-dot deterministic status indicator per row
   * (driven by `projectHeadlines[id]` or `project.status`) instead of the
   * 6-column indicator matrix.
   */
  compactStatusMode?: boolean;
  /** Single-source pipeline headlines per project id (from `pipelineHeadline()`). */
  projectHeadlines?: Record<string, PipelineHeadline>;
  /** Optional stateless render slot for a per-row overflow menu (e.g. `ProjectRowOverflowMenu`). */
  renderRowAction?: (
    project: ProjectSummary,
    ctx: { isLocked: boolean; selected: boolean },
  ) => ReactNode;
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
  compactStatusMode?: boolean;
  headline?: PipelineHeadline;
  rowAction?: ReactNode;
  /** Whether another project holds exclusive priority. */
  deprioritized?: boolean;
  /** Opens or closes this row's operations panel. Absent = no trigger. */
  onToggleOperations?: () => void;
  /** Whether this row's operations panel is the one currently open. */
  operationsOpen?: boolean;
  /** Render the 64px rail row instead of the full row. */
  collapsed?: boolean;
}

function resolveRowDot(
  project: ProjectSummary,
  isLocked: boolean,
  headline?: PipelineHeadline,
): { color: string; label: string; pulse?: boolean } {
  if (isLocked) return { color: 'bg-text-subtle', label: 'Archived / locked' };
  if (headline) {
    switch (headline.state) {
      case 'failed':
      case 'stalled':
        return { color: 'bg-error', label: headline.label };
      case 'warning':
      case 'paused':
        return { color: 'bg-warning', label: headline.label };
      case 'running':
      case 'rebuilding':
      case 'pausing':
      case 'cancelling':
      case 'queued':
        return { color: 'bg-primary', label: headline.label, pulse: true };
      case 'completed':
      case 'idle':
      default:
        break;
    }
  }
  switch (project.status) {
    case 'building':
      return { color: 'bg-primary', label: 'Building', pulse: true };
    case 'error':
      return { color: 'bg-error', label: 'Error' };
    case 'stale':
      return { color: 'bg-warning', label: 'Stale' };
    case 'fresh':
      return { color: 'bg-success', label: 'Fresh' };
    default:
      return { color: 'bg-text-subtle', label: 'Not indexed' };
  }
}

/**
 * ProjectListItem - Single project row in the sidebar.
 *
 * The row reports; external surfaces change. Holds zero local state.
 */
function ProjectListItem({
  project,
  selected,
  isPro,
  onClick,
  onUnarchive,
  compactStatusMode = false,
  headline,
  rowAction,
  deprioritized,
  onToggleOperations,
  operationsOpen,
  collapsed = false,
}: ProjectListItemProps) {
  const rawStatus = project.activity_status ?? 'active';
  // In Pro tier, there are no locked projects — only active/inactive.
  // Force any stale locked from a race condition to "inactive".
  const status = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;
  const isLocked = status === 'locked';
  const isInactive = status === 'inactive';
  const dot = resolveRowDot(project, isLocked, headline);

  const handleClick = () => {
    if (isLocked && !isPro) {
      if (onUnarchive) {
        onUnarchive();
      }
      return;
    }
    onClick();
  };

  if (collapsed) {
    const monogram = project.name.trim().slice(0, 2).toUpperCase() || '?';
    return (
      <div
        data-project-id={project.id}
        className={cn(
          'w-full px-1 py-2 border-b border-border group relative overflow-hidden',
          'hover:bg-surface-raised transition-colors cursor-pointer',
          selected ? 'bg-surface-raised' : undefined,
          // Contract §4: keep locked-row ground distinct in both themes.
          isLocked && 'bg-background hover:bg-background border-l-border',
          isInactive && 'opacity-90',
        )}
        onClick={handleClick}
      >
        <div className="flex flex-col items-center gap-1 relative z-10">
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); handleClick(); }}
            aria-label={project.name}
            title={project.name}
            className={cn(
              'w-full text-center text-xs font-medium uppercase tracking-wide',
              'bg-transparent border-0 p-0 rounded-sm text-text-muted hover:text-text transition-colors',
              'focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary',
              isLocked && 'opacity-40',
            )}
          >
            {monogram}
          </button>

          {compactStatusMode ? (
            <span
              className={cn('w-2 h-2 rounded-full', dot.color, dot.pulse && 'motion-safe:animate-pulse')}
              title={dot.label}
              aria-label={dot.label}
            />
          ) : (
            <ProjectRowIndicators
              project={project}
              isPro={isPro}
              deprioritized={deprioritized}
              collapsed
            />
          )}

          {onToggleOperations && (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onToggleOperations(); }}
              aria-label={`Project operations for ${project.name}`}
              aria-expanded={!!operationsOpen}
              title="Project operations"
              className={cn(
                'p-0.5 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-all relative z-20 pointer-events-auto',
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
        selected ? 'bg-surface-raised' : undefined,
        isLocked && 'bg-background hover:bg-background border-l-border',
        isInactive && 'opacity-90',
      )}
      onClick={handleClick}
    >
      {isLocked && (
        <div className="absolute inset-0 z-0 flex items-center justify-center pointer-events-none" />
      )}
      <div className="flex items-center justify-between gap-2 relative z-10">
        <div className={cn('flex items-center gap-1.5 min-w-0', isLocked && 'opacity-40')}>
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); handleClick(); }}
            title={project.path}
            className="font-medium text-sm truncate max-w-[200px] text-left bg-transparent border-0 p-0 rounded-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary"
          >
            {project.name}
          </button>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {compactStatusMode ? (
            <span
              className="inline-flex items-center gap-1 text-xs text-text-muted"
              title={dot.label}
            >
              {isLocked ? (
                <Lock className="w-3.5 h-3.5 text-text-subtle" aria-label="Archived / locked" />
              ) : (
                <span
                  className={cn(
                    'w-2 h-2 rounded-full shrink-0',
                    dot.color,
                    dot.pulse && 'motion-safe:animate-pulse',
                  )}
                  aria-label={dot.label}
                />
              )}
            </span>
          ) : (
            <ProjectRowIndicators
              project={project}
              isPro={isPro}
              deprioritized={deprioritized}
            />
          )}

          {onToggleOperations ? (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onToggleOperations(); }}
              aria-label={`Project operations for ${project.name}`}
              aria-expanded={!!operationsOpen}
              title="Project operations"
              className={cn(
                'p-1 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-all relative z-20 pointer-events-auto',
                !(selected || operationsOpen || isLocked) && 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100',
              )}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
            </button>
          ) : rowAction ? (
            rowAction
          ) : isLocked && onUnarchive ? (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onUnarchive(); }}
              aria-label={`Unarchive ${project.name}`}
              title={`Unarchive ${project.name}`}
              className="p-1 rounded hover:bg-surface-raised text-primary transition-colors relative z-20 pointer-events-auto focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary"
            >
              <ArchiveRestore className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          ) : null}
        </div>
      </div>
      <span className={cn('text-xs text-text-muted truncate block mt-1 relative z-10 font-mono', isLocked && 'opacity-40')}>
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
  compactStatusMode = false,
  projectHeadlines,
  renderRowAction,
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
          projects.map((project) => {
            const rawStatus = project.activity_status ?? 'active';
            const effectiveStatus = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;
            const isLocked = effectiveStatus === 'locked';
            const selected = project.id === selectedProjectId;
            return (
              <ProjectListItem
                key={project.id}
                project={project}
                selected={selected}
                isPro={isPro}
                onClick={() => onProjectSelect(project.id)}
                onUnarchive={onUnarchiveProject ? () => onUnarchiveProject(project.id) : undefined}
                compactStatusMode={compactStatusMode}
                headline={projectHeadlines?.[project.id]}
                rowAction={renderRowAction ? renderRowAction(project, { isLocked, selected }) : undefined}
                deprioritized={!!exclusiveProjectId && exclusiveProjectId !== project.id}
                onToggleOperations={onToggleOperations ? () => onToggleOperations(project.id) : undefined}
                operationsOpen={operationsProjectId === project.id}
                collapsed={collapsed}
              />
            );
          })
        )}
      </div>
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
