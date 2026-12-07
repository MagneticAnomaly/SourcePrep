import { useState } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import { ProjectHeader } from '../../components/workspace/ProjectHeader';
import type { ProjectHeaderMetadata } from '../../components/workspace/types';
import { pipelineHeadline } from '../../components/trace/stageResolver';

const meta: Meta<typeof ProjectHeader> = {
  title: 'Workspace/ProjectHeader',
  component: ProjectHeader,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof ProjectHeader>;

function HeaderHarness({
  initialMeta,
  compact = false,
  alertCount = 0,
}: {
  initialMeta: ProjectHeaderMetadata;
  compact?: boolean;
  alertCount?: number;
}) {
  const [served, setServed] = useState(initialMeta.served);
  const [autoRun, setAutoRun] = useState(initialMeta.autoRun);
  const [auxOpen, setAuxOpen] = useState(false);

  return (
    <div className="bg-surface min-h-[160px]">
      <ProjectHeader
        compact={compact}
        alertCount={alertCount}
        auxOpen={auxOpen}
        meta={{ ...initialMeta, served, autoRun }}
        onToggleServe={setServed}
        onToggleAutoRun={setAutoRun}
        onRunOrPause={() => {}}
        onToggleAux={() => setAuxOpen((v) => !v)}
        onOpenPipeline={() => {}}
        onOpenRagTree={() => {}}
        onSyncNow={() => {}}
        onSetPriority={() => {}}
        onSetPipelineMode={() => {}}
        onLaunchArcheologyPreflight={() => {}}
        onArchive={() => {}}
        onDelete={() => {}}
      />
    </div>
  );
}

const BASE_META: ProjectHeaderMetadata = {
  projectName: 'SourcePrep',
  projectPath: '/Volumes/4TB-BAD/HumanAI/CoDRAG',
  branch: 'main',
  served: true,
  autoRun: false,
  priority: 'none',
  pipelineMode: 'production',
  headline: pipelineHeadline({}),
  freshness: {
    stale: false,
    pendingPipelineCount: 0,
    traceStaleCount: 0,
    untracedCount: 0,
    ragStaleCount: 0,
    tracedFiles: 2397,
    totalFiles: 2397,
    indexExists: true,
    traceExists: true,
  },
  includedRagCount: 3,
};

export const Steady: Story = {
  render: () => <HeaderHarness initialMeta={BASE_META} />,
};

export const StalePending55: Story = {
  render: () => (
    <HeaderHarness
      initialMeta={{
        ...BASE_META,
        autoRun: true,
        freshness: {
          stale: true,
          pendingPipelineCount: 55,
          traceStaleCount: 10,
          untracedCount: 45,
          ragStaleCount: 0,
          tracedFiles: 2342,
          totalFiles: 2397,
          indexExists: true,
          traceExists: true,
        },
      }}
    />
  ),
};

export const Running: Story = {
  render: () => (
    <HeaderHarness
      initialMeta={{
        ...BASE_META,
        autoRun: true,
        headline: pipelineHeadline({
          live: {
            fast_sync: null,
            deep_enrichment: {
              project_id: 'p1',
              group: 'deep_enrichment',
              phase: 'running',
              current_stage: 'enrichment',
              current_stage_index: 0,
              total_stages: 5,
              started_at: Date.now() / 1000 - 30,
              finished_at: null,
              error: null,
              stage_results: {},
            },
            finalize: null,
          },
        }),
      }}
    />
  ),
};

export const NotServed: Story = {
  render: () => (
    <HeaderHarness
      alertCount={1}
      initialMeta={{ ...BASE_META, served: false }}
    />
  ),
};

export const WithArcheologyAndSync: Story = {
  render: () => (
    <HeaderHarness
      initialMeta={{
        ...BASE_META,
        branch: 'feat/plan-b',
        branchRestoredFrom: 'main',
        archeology: {
          enabled: true,
          snapshot_complete: true,
          cluster_count: 6,
          clusters: [],
          protocol_count: 4,
          reflexion: { convergences: 42, divergences: 1, absences: 0, convergence_rate: 0.96 },
          manifest: {},
          stale: false,
        },
        syncStatus: {
          enabled: true,
          is_syncing: false,
          behind_minutes: 0,
          last_sync_at: Math.floor(Date.now() / 1000),
          last_sync_commit: '2a341bc11ff0',
          remote_version: 1,
          remote_timestamp: Math.floor(Date.now() / 1000),
          error: null,
        },
      }}
    />
  ),
};

export const NarrowWrap: Story = {
  render: () => (
    <div className="max-w-[640px] border border-border">
      <HeaderHarness compact alertCount={2} initialMeta={BASE_META} />
    </div>
  ),
};
