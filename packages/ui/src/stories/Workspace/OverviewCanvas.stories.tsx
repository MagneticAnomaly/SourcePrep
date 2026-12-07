import type { Meta, StoryObj } from '@storybook/react';
import { OverviewCanvas } from '../../components/workspace/OverviewCanvas';
import { McpSnippetCard } from '../../components/dashboard/McpSnippetCard';
import { pipelineHeadline } from '../../components/trace/stageResolver';
import type { AgentActivityData, OverviewFreshnessSummary } from '../../components/workspace/types';

const meta: Meta<typeof OverviewCanvas> = {
  title: 'Workspace/OverviewCanvas',
  component: OverviewCanvas,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof OverviewCanvas>;

const FRESH: OverviewFreshnessSummary = {
  indexExists: true,
  traceEnabled: true,
  traceExists: true,
  stale: false,
  staleCount: 0,
  traceStaleCount: 0,
  ragStaleCount: 0,
  pendingPipelineCount: 0,
  untracedCount: 0,
  coveragePct: 99.4,
  tracedFiles: 2333,
  totalFiles: 2358,
  totalChunks: 14280,
  graphNodes: 33631,
  enrichedNodes: 2035,
  totalEnrichableNodes: 2343,
  deepComplete: true,
  includedPathsList: ['src', 'packages/ui', 'docs'],
  activeScopeName: 'Global',
  excludedCount: 12,
  lastBuildAt: new Date(Date.now() - 5 * 60_000).toISOString(),
};

const AGENT: AgentActivityData = {
  served: true,
  activityStatus: 'active',
  lastCallAt: Math.floor(Date.now() / 1000) - 180,
  lastClientDisplay: 'Claude Code',
  calls24h: 42,
  consecutiveEmptySearches: 0,
  p50LatencyMs: 1320,
  observationsTotal: 67,
  observationsFresh: 67,
  observationsStale: 0,
  recentCalls: [
    {
      at: Math.floor(Date.now() / 1000) - 180,
      tool: 'prep_search',
      intent: 'explain',
      empty: false,
      elapsed_ms: 1320,
      result_chars: 4820,
      client: 'Claude Code',
      query_preview: 'pipelineHeadline state precedence rules',
    },
    {
      at: Math.floor(Date.now() / 1000) - 600,
      tool: 'prep_impact',
      intent: 'trace',
      empty: false,
      elapsed_ms: 280,
      result_chars: 2110,
      client: 'Antigravity',
      query_preview: 'packages/ui/src/tokens/index.css',
    },
  ],
  alerts: [],
};

export const CalmFresh: Story = {
  args: {
    projectName: 'SourcePrep',
    headline: pipelineHeadline({
      lastRuns: {
        fast_sync: { source: 'journal', run_id: 'r1', status: 'completed', finished_at: 1, stage_results: { structural: 'completed' }, error: null },
        deep_enrichment: null,
        finalize: null,
      },
    }),
    freshness: FRESH,
    agent: AGENT,
    onQuickSearch: () => {},
    onOpenPipeline: () => {},
    onOpenScope: () => {},
    onOpenConnectIde: () => {},
  },
};

export const StalePending55Files: Story = {
  args: {
    projectName: 'SourcePrep',
    headline: pipelineHeadline({}),
    freshness: {
      ...FRESH,
      stale: true,
      staleCount: 10,
      traceStaleCount: 10,
      untracedCount: 45,
      pendingPipelineCount: 55,
      tracedFiles: 2342,
      totalFiles: 2397,
      coveragePct: 97.7,
      pendingFilesPreview: [
        { path: 'PRODUCT.md', kind: 'untraced' },
        { path: 'packages/ui/src/components/workspace/OverviewCanvas.tsx', kind: 'stale' },
        { path: 'src/prep/dashboard/src/App.tsx', kind: 'stale' },
        { path: 'docs/Phase145_Pipeline-UI-Reliability/README.md', kind: 'untraced' },
      ],
    },
    agent: AGENT,
    onQuickSearch: () => {},
    onOpenPipeline: () => {},
    onRunPending: () => {},
    onOpenScope: () => {},
    onOpenConnectIde: () => {},
  },
};

export const ActiveBuild: Story = {
  args: {
    projectName: 'SourcePrep',
    headline: pipelineHeadline({
      live: {
        fast_sync: null,
        deep_enrichment: {
          project_id: 'p1',
          group: 'deep_enrichment',
          phase: 'running',
          current_stage: 'clustering',
          current_stage_index: 2,
          total_stages: 5,
          started_at: Date.now() / 1000 - 95,
          finished_at: null,
          error: null,
          stage_results: { enrichment: 'completed', group_reasoning: 'completed' },
        },
        finalize: null,
      },
    }),
    freshness: FRESH,
    agent: AGENT,
    onQuickSearch: () => {},
    onPauseOrResume: () => {},
  },
};

export const PausedMidRun: Story = {
  args: {
    projectName: 'applifier',
    headline: pipelineHeadline({
      live: {
        fast_sync: null,
        deep_enrichment: {
          project_id: 'p2',
          group: 'deep_enrichment',
          phase: 'paused',
          current_stage: 'deepening',
          current_stage_index: 3,
          total_stages: 5,
          started_at: Date.now() / 1000 - 7200,
          finished_at: null,
          error: null,
          stage_results: { enrichment: 'completed', group_reasoning: 'completed', clustering: 'completed' },
        },
        finalize: null,
      },
    }),
    freshness: FRESH,
    agent: AGENT,
    onPauseOrResume: () => {},
  },
};

export const EmptySearchAlert: Story = {
  args: {
    projectName: 'SourcePrep',
    headline: pipelineHeadline({}),
    freshness: { ...FRESH, stale: true, staleCount: 9, untracedCount: 4 },
    agent: {
      ...AGENT,
      served: false,
      activityStatus: 'inactive',
      consecutiveEmptySearches: 3,
      unattributedCalls: 5,
      alerts: [
        { id: 'not_served', severity: 'warning', message: 'Not served over MCP — agents cannot query this project.' },
        { id: 'empty_search_streak', severity: 'warning', message: "The agent's last 3 searches returned nothing." },
      ],
    },
    onEnableServe: () => {},
    onOpenScope: () => {},
    onOpenConnectIde: () => {},
  },
};

export const FirstRun: Story = {
  args: {
    projectName: 'my-new-service',
    headline: pipelineHeadline({}),
    freshness: {
      indexExists: false,
      traceEnabled: true,
      traceExists: false,
      stale: false,
      staleCount: 0,
      untracedCount: 0,
      lastBuildAt: null,
    },
    agent: {
      ...AGENT,
      lastCallAt: null,
      calls24h: 0,
      observationsTotal: 0,
      observationsFresh: 0,
      recentCalls: [],
    },
    mcpSnippetSlot: <McpSnippetCard />,
    onInitializeIndex: () => {},
    onOpenConnectIde: () => {},
  },
};

export const GraphDisabled: Story = {
  args: {
    projectName: 'handbook-docs',
    headline: pipelineHeadline({}),
    freshness: {
      ...FRESH,
      traceEnabled: false,
      traceExists: false,
      coveragePct: null,
      tracedFiles: undefined,
      totalFiles: undefined,
      graphNodes: undefined,
    },
    agent: AGENT,
    onQuickSearch: () => {},
    onOpenScope: () => {},
  },
};
