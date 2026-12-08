import type { Meta, StoryObj } from '@storybook/react';
import { RagFileTreeView } from '../../components/workspace/RagFileTreeView';
import { sampleFileTree } from '../../components/project/FolderTree';

const meta: Meta<typeof RagFileTreeView> = {
  title: 'Workspace/RagFileTreeView',
  component: RagFileTreeView,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof RagFileTreeView>;

export const InclusiveTree: Story = {
  render: () => (
    <div className="h-[680px]">
      <RagFileTreeView
        folderTreeProps={{
          data: sampleFileTree,
          includedPaths: new Set(['src', 'packages/ui', 'docs']),
          excludedPaths: new Set(['node_modules', 'dist', 'tests']),
          bare: true,
          scopes: [
            { id: 'global', display_name: 'Global', path_count: 3, assigned_to_role: null },
            { id: 'frontend', display_name: 'Frontend UI', path_count: 2, assigned_to_role: null },
          ],
          activeScopeId: 'global',
          onSetActiveScope: () => {},
          onCreateScope: async () => null,
        }}
        graphStructureProps={{
          summary: {
            total: 2397,
            traced: 2342,
            untraced: 45,
            stale: 10,
            excluded: 12,
            coverage_pct: 97.7,
            last_build_at: null,
          },
          untracedFiles: [],
          staleFiles: [],
          excludedFiles: [],
          building: false,
          loading: false,
          traceExists: true,
          onTraceAll: () => {},
          onRetraceStale: () => {},
          onAddExcludePattern: () => {},
          onRemoveExcludePattern: () => {},
          onRefresh: () => {},
        }}
        includedCount={3}
        excludedCount={12}
        pendingPipelineCount={55}
      />
    </div>
  ),
};
