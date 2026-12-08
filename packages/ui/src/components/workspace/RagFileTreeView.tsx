import { useState, useEffect, useRef, type ReactNode } from 'react';
import { ArrowRight, X } from 'lucide-react';
import { FolderTreePanel, type FolderTreePanelProps } from '../project/FolderTreePanel';
import { GraphStructurePanel, type GraphStructurePanelProps } from '../trace/GraphStructurePanel';
import { cn } from '../../lib/utils';

export interface RagFileTreeViewProps {
  /** Inclusive RAG file tree (`FolderTreePanel`) props. */
  folderTreeProps: FolderTreePanelProps;
  /** Co-located Graph Scope (`GraphStructurePanel` — Queue + exclude Patterns). */
  graphStructureProps?: GraphStructurePanelProps;
  /** Optional pinned files viewer rendered alongside the tree when files are pinned. */
  pinnedFilesSlot?: ReactNode;
  onClearPinnedFiles?: () => void;
  includedCount?: number;
  excludedCount?: number;
  pendingPipelineCount?: number;
  onOpenPipelineQueue?: () => void;
  className?: string;
}

/**
 * RagFileTreeView
 *
 * Dedicated full-height Knowledge Scope workspace pairing the Inclusive RAG
 * File Tree (`FolderTreePanel`) with named scope pills on the left and
 * co-located `Graph Scope` (Queue & exclude Patterns) / `Pinned Files` on the right.
 */
export function RagFileTreeView({
  folderTreeProps,
  graphStructureProps,
  pinnedFilesSlot,
  onClearPinnedFiles,
  includedCount = 0,
  excludedCount = 0,
  pendingPipelineCount = 0,
  onOpenPipelineQueue,
  className,
}: RagFileTreeViewProps) {
  const hasPinned = Boolean(pinnedFilesSlot);
  const hasGraphScope = Boolean(graphStructureProps);
  const [rightTab, setRightTab] = useState<'graph' | 'pinned'>(hasPinned ? 'pinned' : 'graph');
  const prevHasPinnedRef = useRef(hasPinned);

  useEffect(() => {
    if (hasPinned && !prevHasPinnedRef.current) {
      setRightTab('pinned');
    } else if (!hasPinned && rightTab === 'pinned') {
      setRightTab('graph');
    }
    prevHasPinnedRef.current = hasPinned;
  }, [hasPinned, rightTab]);

  const showRightSplit = hasGraphScope || hasPinned;
  const activeRightPane: 'graph' | 'pinned' =
    hasPinned && (rightTab === 'pinned' || !hasGraphScope) ? 'pinned' : 'graph';

  return (
    <div
      data-testid="rag-file-tree-view"
      className={cn('h-full min-h-0 flex flex-col bg-background', className)}
    >
      <div className="px-5 py-3.5 border-b border-border-subtle bg-surface flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-text">Knowledge Scope</h2>
          <p className="text-xs text-text-muted mt-0.5">
            Switch or create named scopes, include or weight folders for retrieval, and manage Queue &amp; exclude Patterns.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0 text-xs">
          <span className="text-text-muted font-mono tabular-nums">
            {includedCount} included · {excludedCount} excluded
          </span>
          {!hasGraphScope && onOpenPipelineQueue && (
            <button
              type="button"
              onClick={onOpenPipelineQueue}
              data-testid="rag-tree-open-pipeline-btn"
              className="inline-flex items-center gap-1 font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
            >
              <span>
                {pendingPipelineCount > 0
                  ? `Graph Scope (${pendingPipelineCount})`
                  : 'Graph Scope'}
              </span>
              <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {showRightSplit ? (
        <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-border">
          <div className="lg:col-span-7 min-h-0 overflow-y-auto p-5">
            <FolderTreePanel {...folderTreeProps} />
          </div>
          <div className="lg:col-span-5 min-h-0 flex flex-col bg-background/20">
            <div className="flex items-center justify-between gap-2 px-5 py-2.5 border-b border-border-subtle bg-surface shrink-0">
              {hasGraphScope && hasPinned ? (
                <div role="tablist" aria-label="Scope details" className="flex items-center gap-1">
                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeRightPane === 'graph'}
                    onClick={() => setRightTab('graph')}
                    className={cn(
                      'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors',
                      activeRightPane === 'graph'
                        ? 'bg-primary/12 text-primary'
                        : 'text-text-muted hover:text-text hover:bg-surface-raised',
                    )}
                  >
                    <span>Graph Scope</span>
                    {pendingPipelineCount > 0 && (
                      <span className="px-1.5 py-0.5 rounded-full bg-warning-muted text-warning-foreground text-[11px] font-mono tabular-nums">
                        {pendingPipelineCount}
                      </span>
                    )}
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={activeRightPane === 'pinned'}
                    onClick={() => setRightTab('pinned')}
                    className={cn(
                      'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium transition-colors',
                      activeRightPane === 'pinned'
                        ? 'bg-primary/12 text-primary'
                        : 'text-text-muted hover:text-text hover:bg-surface-raised',
                    )}
                  >
                    <span>Pinned Files</span>
                  </button>
                </div>
              ) : activeRightPane === 'graph' ? (
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-xs font-semibold text-text">Graph Scope</span>
                  {pendingPipelineCount > 0 && (
                    <span className="px-1.5 py-0.5 rounded-full bg-warning-muted text-warning-foreground text-[11px] font-mono tabular-nums">
                      {pendingPipelineCount}
                    </span>
                  )}
                </div>
              ) : (
                <span className="text-xs font-semibold text-text">Pinned Files</span>
              )}

              {activeRightPane === 'pinned' && onClearPinnedFiles && (
                <button
                  type="button"
                  data-testid="rag-pinned-close"
                  onClick={onClearPinnedFiles}
                  aria-label="Close Pinned Files"
                  title="Close Pinned Files"
                  className="inline-flex items-center justify-center w-6 h-6 rounded-md text-text-muted hover:text-text hover:bg-surface-raised transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <X className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto p-4">
              {activeRightPane === 'pinned' ? (
                pinnedFilesSlot
              ) : (
                <GraphStructurePanel {...graphStructureProps!} />
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="flex-1 min-h-0 overflow-y-auto p-5 max-w-5xl w-full">
          <FolderTreePanel {...folderTreeProps} />
        </div>
      )}
    </div>
  );
}
