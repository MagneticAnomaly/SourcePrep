import type { Meta, StoryObj } from '@storybook/react';
import type { CliScript } from '../../components/console/cli-types';
import { TerminalDemoRenderer } from './TerminalDemoRenderer';
import { variants } from './demo-variants';

function getVariantScript(id: string): CliScript {
  const match = variants.find((v) => v.id === id);
  if (!match) {
    throw new Error(`Unknown demo variant: ${id}`);
  }
  return match.script;
}

const meta: Meta<typeof TerminalDemoRenderer> = {
  title: 'Website/Demos/AnimatedCLI',
  component: TerminalDemoRenderer,
  parameters: {
    layout: 'centered',
    docs: {
      description: {
        component:
          'Recovered Terminal CLI playback renderer showing SourcePrep MCP tool calls in a terminal frame.',
      },
    },
  },
};

export default meta;
type Story = StoryObj<typeof TerminalDemoRenderer>;

/** Semantic search demo — discovers existing RetryPolicy before duplicating it */
export const SemanticSearch: Story = {
  args: {
    script: getVariantScript('search-retry-reuse'),
    autoPlay: true,
    theme: 'dark',
    className: 'w-full max-w-5xl',
    contentClassName: 'min-h-[360px] max-h-[440px]',
  },
};

/** Impact analysis demo — catches 7 active callers before deleting a helper */
export const ImpactAnalysis: Story = {
  args: {
    script: getVariantScript('impact-delete-unused'),
    autoPlay: true,
    theme: 'dark',
    className: 'w-full max-w-5xl',
    contentClassName: 'min-h-[360px] max-h-[440px]',
  },
};

/** Overview demo — one-screen architectural map from prep */
export const ProjectOverview: Story = {
  args: {
    script: getVariantScript('prep-tldr-overview'),
    autoPlay: true,
    theme: 'dark',
    className: 'w-full max-w-5xl',
    contentClassName: 'min-h-[360px] max-h-[440px]',
  },
};

/** Audit enrichment demo — ranks findings by blast radius and concept rules */
export const AuditEnrichment: Story = {
  args: {
    script: getVariantScript('audit-pr-sanity-check'),
    autoPlay: true,
    theme: 'dark',
    className: 'w-full max-w-5xl',
    contentClassName: 'min-h-[360px] max-h-[440px]',
  },
};

/** Claude theme variant — error-string search jump to source */
export const ClaudeTheme: Story = {
  args: {
    script: getVariantScript('search-max-connections'),
    autoPlay: true,
    theme: 'claude',
    className: 'w-full max-w-5xl',
    contentClassName: 'min-h-[360px] max-h-[440px]',
  },
};
