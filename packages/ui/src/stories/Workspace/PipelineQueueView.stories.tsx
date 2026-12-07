import type { Meta, StoryObj } from '@storybook/react';
import { PipelineQueueView } from '../../components/workspace/PipelineQueueView';
import type { TraceCoverageFile, TraceCoverageSummary } from '../../types';

const meta: Meta<typeof PipelineQueueView> = {
  title: 'Workspace/PipelineQueueView',
  component: PipelineQueueView,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof PipelineQueueView>;

const NOW_ISO = new Date().toISOString();

const PENDING_SUMMARY: TraceCoverageSummary = {
  total: 2397,
  traced: 2342,
  untraced: 45,
  stale: 10,
  excluded: 602,
  coverage_pct: 97.7,
  last_build_at: new Date(Date.now() - 20 * 60_000).toISOString(),
};

const UNTRACED: TraceCoverageFile[] = [
  { path: 'PRODUCT.md', language: 'markdown', size: 8200, modified: NOW_ISO, created: NOW_ISO },
  { path: 'docs/Phase145_Pipeline-UI-Reliability/README.md', language: 'markdown', size: 12400, modified: NOW_ISO, created: NOW_ISO },
];

const STALE: TraceCoverageFile[] = [
  { path: 'packages/ui/src/components/workspace/OverviewCanvas.tsx', language: 'typescript', size: 15400, modified: NOW_ISO, created: NOW_ISO },
];

const EXCLUDED: TraceCoverageFile[] = [
  { path: 'tests/eval/real_repos/okhttp-kotlin/IdnaMappingTable.txt', language: 'text', size: 420000, modified: NOW_ISO, created: NOW_ISO },
];

export const PendingAndStages: Story = {
  render: () => (
    <div className="h-[680px]">
      <PipelineQueueView
        pipelineSlot={
          <div data-testid="pipeline-panel" className="rounded-lg border border-border p-4 text-xs text-text-muted space-y-2">
            <div className="font-semibold text-text">Fast Sync · Deep Enrichment · Finalize</div>
            <div>3 groups × 5 stages mounted expanded beside the Pending Queue.</div>
          </div>
        }
        graphStructureProps={{
          summary: PENDING_SUMMARY,
          untracedFiles: UNTRACED,
          staleFiles: STALE,
          excludedFiles: EXCLUDED,
          building: false,
          loading: false,
          traceExists: true,
          onTraceAll: () => {},
          onRetraceStale: () => {},
          onAddExcludePattern: () => {},
          onRemoveExcludePattern: () => {},
          onRefresh: () => {},
        }}
      />
    </div>
  ),
};
