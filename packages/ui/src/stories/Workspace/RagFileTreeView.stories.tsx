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
        }}
        includedCount={3}
        excludedCount={12}
        pendingPipelineCount={55}
        onOpenPipelineQueue={() => {}}
      />
    </div>
  ),
};
