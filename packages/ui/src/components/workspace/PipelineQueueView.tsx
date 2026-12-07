import type { ReactNode } from 'react';
import { GraphStructurePanel, type GraphStructurePanelProps } from '../trace/GraphStructurePanel';
import { cn } from '../../lib/utils';

export interface PipelineQueueViewProps {
  /** Full 3x5 `<GraphEnrichmentPipeline />` stage controls and status view. */
  pipelineSlot: ReactNode;
  /** Pending queue, stale/untraced file lists, ignore patterns & coverage (`GraphStructurePanel`). */
  graphStructureProps: GraphStructurePanelProps;
  className?: string;
}

/**
 * PipelineQueueView
 *
 * Pairs the 15-stage Enrichment Pipeline beside the Pending Queue, Coverage,
 * and Ignore Patterns (`GraphStructurePanel`) in a balanced two-column view.
 */
export function PipelineQueueView({
  pipelineSlot,
  graphStructureProps,
  className,
}: PipelineQueueViewProps) {
  return (
    <div
      data-testid="pipeline-queue-view"
      className={cn(
        'h-full min-h-0 grid grid-cols-1 xl:grid-cols-12 divide-y xl:divide-y-0 xl:divide-x divide-border bg-surface',
        className,
      )}
    >
      {/* Left: 3x5 Enrichment Pipeline */}
      <section aria-label="Enrichment pipeline stages" className="xl:col-span-7 min-h-0 flex flex-col">
        <div className="px-5 py-3 border-b border-border-subtle bg-background/30 shrink-0">
          <h2 className="text-sm font-semibold text-text">Enrichment Pipeline</h2>
          <p className="text-xs text-text-muted mt-0.5">
            Fast Sync, Deep Enrichment, and Finalize stage status and controls
          </p>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto p-4">{pipelineSlot}</div>
      </section>

      {/* Right: Pending Queue, Coverage & Ignore Patterns */}
      <section aria-label="Pending queue and coverage" className="xl:col-span-5 min-h-0 flex flex-col">
        <div className="px-5 py-3 border-b border-border-subtle bg-background/30 shrink-0">
          <h2 className="text-sm font-semibold text-text">Pending Queue &amp; Coverage</h2>
          <p className="text-xs text-text-muted mt-0.5">
            Modified and untraced files waiting for pipeline execution, plus ignore patterns
          </p>
        </div>
        <div className="flex-1 min-h-0 overflow-y-auto p-4">
          <GraphStructurePanel {...graphStructureProps} />
        </div>
      </section>
    </div>
  );
}
