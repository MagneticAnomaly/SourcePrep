import type { ReactNode } from 'react';
import { ArrowRight, X } from 'lucide-react';
import { FolderTreePanel, type FolderTreePanelProps } from '../project/FolderTreePanel';
import { cn } from '../../lib/utils';

export interface RagFileTreeViewProps {
  /** Inclusive RAG file tree (`FolderTreePanel`) props. */
  folderTreeProps: FolderTreePanelProps;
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
 * Dedicated full-height view for the Inclusive RAG File Tree (`FolderTreePanel`)
 * with clear include/weight/exclude instructions and a direct jump to the
 * pipeline pending queue & ignore patterns.
 */
export function RagFileTreeView({
  folderTreeProps,
  pinnedFilesSlot,
  onClearPinnedFiles,
  includedCount = 0,
  excludedCount = 0,
  pendingPipelineCount = 0,
  onOpenPipelineQueue,
  className,
}: RagFileTreeViewProps) {
  return (
    <div
      data-testid="rag-file-tree-view"
      className={cn('h-full min-h-0 flex flex-col bg-background', className)}
    >
      <div className="px-5 py-3.5 border-b border-border-subtle bg-surface flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-text">Knowledge Scope</h2>
          <p className="text-xs text-text-muted mt-0.5">
            Pick which files belong in your codebase knowledge. Boost or suppress folders with
            per-path weights, or exclude them from indexing.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0 text-xs">
          <span className="text-text-muted font-mono tabular-nums">
            {includedCount} included · {excludedCount} excluded
          </span>
          {onOpenPipelineQueue && (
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

      {pinnedFilesSlot ? (
        <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-border">
          <div className="lg:col-span-7 min-h-0 overflow-y-auto p-5">
            <FolderTreePanel {...folderTreeProps} />
          </div>
          <div className="lg:col-span-5 min-h-0 flex flex-col bg-background/20">
            <div className="flex items-center justify-between gap-2 px-5 py-2.5 border-b border-border-subtle bg-surface shrink-0">
              <span className="text-xs font-semibold text-text">Pinned Files</span>
              {onClearPinnedFiles && (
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
            <div className="flex-1 min-h-0 overflow-y-auto p-5">
              {pinnedFilesSlot}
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
