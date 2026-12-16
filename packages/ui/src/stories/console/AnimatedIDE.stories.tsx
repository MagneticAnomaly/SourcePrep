import type { Meta, StoryObj } from '@storybook/react';
import type { CliScript } from '../../components/console/cli-types';
import { IDEDemoRenderer } from './IDEDemoRenderer';
import { variants } from './demo-variants';

function getVariantScript(id: string): CliScript {
  const match = variants.find((v) => v.id === id);
  if (!match) {
    throw new Error(`Unknown demo variant: ${id}`);
  }
  return match.script;
}

const meta: Meta<typeof IDEDemoRenderer> = {
  title: 'Website/Demos/AnimatedIDE',
  component: IDEDemoRenderer,
  parameters: {
    layout: 'centered',
    docs: {
      description: {
        component:
          'Recovered IDE split-view playback renderer with a code editor (left) and agent chat sidebar (right).',
      },
    },
  },
};

export default meta;
type Story = StoryObj<typeof IDEDemoRenderer>;

/** Default IDE demo — fixes mobile double-submit with an isSubmitting guard */
export const Default: Story = {
  args: {
    script: getVariantScript('ide-double-submit-fix'),
    autoPlay: true,
    className: 'w-full max-w-5xl',
  },
};

/** Live pipeline updates — discovers and reuses existing useWebSocket hook */
export const LivePipelineUpdates: Story = {
  args: {
    script: getVariantScript('ide-live-pipeline-updates'),
    autoPlay: true,
    className: 'w-full max-w-5xl',
  },
};

/** Loading skeleton — matches existing <Skeleton /> convention across pages */
export const LoadingSkeleton: Story = {
  args: {
    script: getVariantScript('ide-loading-skeleton'),
    autoPlay: true,
    className: 'w-full max-w-5xl',
  },
};

/** CSV export — reuses existing exportToCsv() helper instead of duplicating */
export const CsvExport: Story = {
  args: {
    script: getVariantScript('ide-add-csv-export'),
    autoPlay: true,
    className: 'w-full max-w-5xl',
  },
};

/** Design tokens — enforces team Token-Only Colors constraint */
export const DesignTokens: Story = {
  args: {
    script: getVariantScript('ide-color-tokens-rule'),
    autoPlay: true,
    className: 'w-full max-w-5xl',
  },
};

/** Paused — shows the IDE in its initial idle state */
export const Paused: Story = {
  args: {
    script: getVariantScript('ide-double-submit-fix'),
    autoPlay: false,
    className: 'w-full max-w-5xl',
  },
};
