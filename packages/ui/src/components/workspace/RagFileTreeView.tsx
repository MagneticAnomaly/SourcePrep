import type { ReactNode } from 'react';
import { ArrowRight } from 'lucide-react';
import { FolderTreePanel, type FolderTreePanelProps } from '../project/FolderTreePanel';
import { cn } from '../../lib/utils';

export interface RagFileTreeViewProps {
  /** Inclusive RAG file tree (`FolderTreePanel`) props. */
  folderTreeProps: FolderTreePanelProps;
  /** Optional pinned files viewer rendered alongside the tree when files are pinned. */
  pinnedFilesSlot?: ReactNode;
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
  includedCount = 0,
  excludedCount = 0,
  pendingPipelineCount = 0,
  onOpenPipelineQueue,
  className,
}: RagFileTreeViewProps) {
  return (
    <div
      data-testid="rag-file-tree-view"
      className={cn('h-full min-h-0 flex flex-col bg-surface', className)}
    >
      <div className="px-5 py-3.5 border-b border-border-subtle bg-background/30 flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="min-w-0">
          <h2 className="text-sm font-semibold text-text">Inclusive RAG File Tree</h2>
          <p className="text-xs text-text-muted mt-0.5">
            Check folders or files to include them in RAG context, set path priority weights, or
            click the ban icon to exclude noise directories from indexing.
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
                  ? `Pipeline queue (${pendingPipelineCount})`
                  : 'Pipeline & ignore patterns'}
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
          <div className="lg:col-span-5 min-h-0 overflow-y-auto p-5 bg-background/20">
            {pinnedFilesSlot}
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
