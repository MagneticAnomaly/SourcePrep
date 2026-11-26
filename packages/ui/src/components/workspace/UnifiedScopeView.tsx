import { FolderTreePanel, type FolderTreePanelProps } from '../project/FolderTreePanel';
import { GraphStructurePanel, type GraphStructurePanelProps } from '../trace/GraphStructurePanel';
import { cn } from '../../lib/utils';

export interface UnifiedScopeViewProps {
  /** Manual Scope (`file-tree` / `FolderTreePanel` props). */
  folderTreeProps: FolderTreePanelProps;
  /** Pipeline Coverage, Pending/Stale Queue, Exclude Patterns & Update/Rescan (`GraphStructurePanel` props). */
  graphStructureProps: GraphStructurePanelProps;
  className?: string;
}

/**
 * UnifiedScopeView
 *
 * Places Manual Knowledge Scope (`FolderTreePanel`) beside Pipeline Coverage,
 * Pending/Stale Queue, Exclude Patterns, and Update/Rescan (`GraphStructurePanel`)
 * with unambiguous denominators so the two scope surfaces never contradict one another.
 */
export function UnifiedScopeView({
  folderTreeProps,
  graphStructureProps,
  className,
}: UnifiedScopeViewProps) {
  return (
    <div
      data-testid="unified-scope-view"
      className={cn(
        'h-full min-h-0 grid grid-cols-1 lg:grid-cols-2 divide-y lg:divide-y-0 lg:divide-x divide-border bg-surface',
        className,
      )}
    >
      {/* Left: Manual Scope (included files, weights, named scopes) */}
      <section aria-label="Manual knowledge scope" className="min-h-0 flex flex-col">
        <div className="px-5 py-3 border-b border-border-subtle bg-background/30 shrink-0">
          <h2 className="text-sm font-semibold text-text">Manual Scope</h2>
          <p className="text-xs text-text-muted mt-0.5">
            Include/exclude paths, weights, and named scopes for this project.
          </p>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto p-4">
          <FolderTreePanel {...folderTreeProps} />
        </div>
      </section>

      {/* Right: Pipeline Coverage, Pending Queue, Exclude Patterns & Update */}
      <section aria-label="Pipeline coverage and queue" className="min-h-0 flex flex-col">
        <div className="px-5 py-3 border-b border-border-subtle bg-background/30 shrink-0">
          <h2 className="text-sm font-semibold text-text">Pipeline Coverage &amp; Queue</h2>
          <p className="text-xs text-text-muted mt-0.5">
            Traced vs. untraced files, pending retrace queue, and ignore patterns.
          </p>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto p-4">
          <GraphStructurePanel {...graphStructureProps} />
        </div>
      </section>
    </div>
  );
}
