import { useState } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import { PipelineDock, type PipelineDockGroupSummary } from '../../components/workspace/PipelineDock';
import { pipelineHeadline } from '../../components/trace/stageResolver';

const meta: Meta<typeof PipelineDock> = {
  title: 'Workspace/PipelineDock',
  component: PipelineDock,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof PipelineDock>;

const SAMPLE_DRAWER = (
  <div data-testid="pipeline-panel" className="grid grid-cols-1 lg:grid-cols-3 gap-5 lg:divide-x lg:divide-border text-xs">
    <div data-testid="pipeline-group-fast_sync" className="space-y-2">
      <div className="font-semibold uppercase tracking-wider text-text-muted">Fast Sync</div>
      <div className="rounded-md border border-border bg-surface p-2.5 space-y-1">
        <div>Structural Graph · 33,631 nodes</div>
        <div>Edge Discovery · 405 edges</div>
        <div>Fast Catalogue · 100%</div>
        <div>Relationship Validation · 0 issues</div>
        <div>Knowledge Embedding · 10,475 chunks</div>
      </div>
    </div>
    <div data-testid="pipeline-group-deep_enrichment" className="lg:pl-5 space-y-2">
      <div className="font-semibold uppercase tracking-wider text-text-muted">Deep Enrichment</div>
      <div className="rounded-md border border-border bg-surface p-2.5 space-y-1">
        <div>Deep Reasoning · 2,035/2,343</div>
        <div>Group Reasoning · 185 groups</div>
        <div>Module Synthesis · 692 modules</div>
        <div>Continuous Deepening · settled</div>
        <div>Deep Knowledge Embedding · ready</div>
      </div>
    </div>
    <div data-testid="pipeline-group-finalize" className="lg:pl-5 space-y-2">
      <div className="font-semibold uppercase tracking-wider text-text-muted">Finalize</div>
      <div className="rounded-md border border-border bg-surface p-2.5 space-y-1">
        <div>Atlas Building · 692 segments</div>
        <div>Rules Generation · generated</div>
        <div>Concept Seeding · active</div>
        <div>Structural Audit · 4 findings</div>
        <div>Immune System · 12 antibodies</div>
      </div>
    </div>
  </div>
);

function DockHarness({
  initialExpanded = false,
  initialRunning = false,
  pendingCount = 0,
  stale = false,
  groups,
}: {
  initialExpanded?: boolean;
  initialRunning?: boolean;
  pendingCount?: number;
  stale?: boolean;
  groups: PipelineDockGroupSummary[];
}) {
  const [expanded, setExpanded] = useState(initialExpanded);
  const [running, setRunning] = useState(initialRunning);
  const [autoRun, setAutoRun] = useState(false);

  const headline = running
    ? pipelineHeadline({
        live: {
          fast_sync: {
            project_id: 'p1',
            group: 'fast_sync',
            phase: 'running',
            current_stage: 'catalogue',
            current_stage_index: 3,
            total_stages: 5,
            started_at: 1,
            finished_at: null,
            error: null,
            stage_results: { structural: 'completed', inferred_edges: 'completed' },
          },
          deep_enrichment: null,
          finalize: null,
        },
      })
    : pipelineHeadline({
        lastRuns: {
          fast_sync: { source: 'journal', run_id: 'r1', status: 'completed', finished_at: 1, stage_results: { structural: 'completed' }, error: null },
          deep_enrichment: null,
          finalize: null,
        },
      });

  return (
    <div className="min-h-[340px] bg-background">
      <PipelineDock
        headline={headline}
        pendingCount={pendingCount}
        stale={stale}
        autoRun={autoRun}
        onToggleAutoRun={setAutoRun}
        onRunOrPause={() => setRunning((v) => !v)}
        expanded={expanded}
        onExpandedChange={setExpanded}
        groups={groups}
        onOpenQueue={() => {}}
      >
        {SAMPLE_DRAWER}
      </PipelineDock>
      <div className="p-6 text-xs text-text-muted">
        Stage body stays directly accessible underneath whether the pipeline bar is minified or expanded.
      </div>
    </div>
  );
}

export const MinifiedFresh: Story = {
  render: () => (
    <DockHarness
      groups={[
        { id: 'fast_sync', label: 'Fast Sync', state: 'complete', detail: '5/5' },
        { id: 'deep_enrichment', label: 'Deep Enrichment', state: 'complete', detail: '5/5' },
        { id: 'finalize', label: 'Finalize', state: 'complete', detail: '5/5' },
      ]}
    />
  ),
};

export const MinifiedStalePending: Story = {
  render: () => (
    <DockHarness
      pendingCount={55}
      stale
      groups={[
        { id: 'fast_sync', label: 'Fast Sync', state: 'warning', detail: '3/5' },
        { id: 'deep_enrichment', label: 'Deep Enrichment', state: 'idle', detail: '5/5' },
        { id: 'finalize', label: 'Finalize', state: 'idle', detail: '5/5' },
      ]}
    />
  ),
};

export const MinifiedRunningLive: Story = {
  render: () => (
    <DockHarness
      initialRunning
      groups={[
        { id: 'fast_sync', label: 'Fast Sync', state: 'running', detail: '2/5' },
        { id: 'deep_enrichment', label: 'Deep Enrichment', state: 'idle', detail: '0/5' },
        { id: 'finalize', label: 'Finalize', state: 'idle', detail: '0/5' },
      ]}
    />
  ),
};

export const ExpandedThreeColumn: Story = {
  render: () => (
    <DockHarness
      initialExpanded
      pendingCount={12}
      stale
      groups={[
        { id: 'fast_sync', label: 'Fast Sync', state: 'complete', detail: '5/5' },
        { id: 'deep_enrichment', label: 'Deep Enrichment', state: 'idle', detail: '4/5' },
        { id: 'finalize', label: 'Finalize', state: 'idle', detail: '5/5' },
      ]}
    />
  ),
};
