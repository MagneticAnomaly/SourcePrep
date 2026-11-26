import type { Meta, StoryObj } from '@storybook/react';
import { UnifiedScopeView } from '../../components/workspace/UnifiedScopeView';
import { sampleFileTree } from '../../components/project/FolderTree';
import type { TraceCoverageFile, TraceCoverageSummary } from '../../types';

const meta: Meta<typeof UnifiedScopeView> = {
  title: 'Workspace/UnifiedScopeView',
  component: UnifiedScopeView,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof UnifiedScopeView>;

const HEALTHY_SUMMARY: TraceCoverageSummary = {
  total: 2358,
  traced: 2348,
  untraced: 0,
  stale: 0,
  excluded: 10,
  coverage_pct: 99.6,
  last_build_at: new Date(Date.now() - 10 * 60_000).toISOString(),
};

const PENDING_SUMMARY: TraceCoverageSummary = {
  total: 2358,
  traced: 2333,
  untraced: 15,
  stale: 10,
  excluded: 12,
  coverage_pct: 98.9,
  last_build_at: new Date(Date.now() - 45 * 60_000).toISOString(),
};

const NOW_ISO = new Date().toISOString();

const UNTRACED: TraceCoverageFile[] = [
  { path: 'packages/ui/src/components/workspace/WorkspaceShell.tsx', language: 'typescript', size: 11200, modified: NOW_ISO, created: NOW_ISO },
  { path: 'packages/ui/src/components/workspace/OverviewCanvas.tsx', language: 'typescript', size: 15400, modified: NOW_ISO, created: NOW_ISO },
];

const STALE: TraceCoverageFile[] = [
  { path: 'packages/ui/src/components/trace/stageResolver.ts', language: 'typescript', size: 14800, modified: NOW_ISO, created: NOW_ISO },
];

const EXCLUDED: TraceCoverageFile[] = [
  { path: 'tests/eval/real_repos/okhttp-kotlin/IdnaMappingTable.txt', language: 'text', size: 420000, modified: NOW_ISO, created: NOW_ISO },
];

export const HealthyCoverage: Story = {
  render: () => (
    <div className="h-[680px]">
      <UnifiedScopeView
        folderTreeProps={{
          data: sampleFileTree,
          includedPaths: new Set(['src', 'packages/ui']),
          excludedPaths: new Set(['node_modules', 'dist']),
          bare: true,
        }}
        graphStructureProps={{
          summary: HEALTHY_SUMMARY,
          untracedFiles: [],
          staleFiles: [],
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

export const PendingAndExcluded: Story = {
  render: () => (
    <div className="h-[680px]">
      <UnifiedScopeView
        folderTreeProps={{
          data: sampleFileTree,
          includedPaths: new Set(['src', 'packages/ui']),
          excludedPaths: new Set(['tests/eval/real_repos']),
          bare: true,
        }}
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
