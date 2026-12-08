import { useState } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import { RightAuxPane } from '../../components/workspace/RightAuxPane';
import type { RightAuxTab } from '../../components/workspace/types';
import { McpSnippetCard } from '../../components/dashboard/McpSnippetCard';

const meta: Meta<typeof RightAuxPane> = {
  title: 'Workspace/RightAuxPane',
  component: RightAuxPane,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof RightAuxPane>;

function AuxHarness({
  initialTab = 'logs',
  overlay = false,
}: {
  initialTab?: RightAuxTab;
  overlay?: boolean;
}) {
  const [tab, setTab] = useState<RightAuxTab>(initialTab);
  const [open, setOpen] = useState(true);

  return (
    <div className="flex h-[640px] bg-surface relative">
      <div className="flex-1 p-6 text-sm text-text-muted">
        Primary workspace stage content.
        {!open && (
          <button
            type="button"
            onClick={() => setOpen(true)}
            className="ml-3 text-xs text-primary underline"
          >
            Re-open inspector
          </button>
        )}
      </div>
      <RightAuxPane
        open={open}
        activeTab={tab}
        onTabChange={setTab}
        onClose={() => setOpen(false)}
        overlay={overlay}
      >
        {tab === 'connect' ? (
          <McpSnippetCard />
        ) : tab === 'logs' ? (
          <div className="font-mono text-xs text-text-muted space-y-1.5">
            <div>12:10:01 [info] daemon healthy on 127.0.0.1:8400</div>
            <div>12:10:09 [info] fast_sync completed in 8.4s</div>
            <div className="text-warning">12:11:44 [warn] cloud:default_ollama backed off to 4/10</div>
          </div>
        ) : tab === 'ai' ? (
          <div className="space-y-3 text-xs text-text-muted">
            <div className="font-semibold text-text">AI Gateway &amp; Concurrency</div>
            <div className="rounded-lg border border-border p-3 space-y-1 font-mono tabular-nums">
              <div className="flex justify-between">
                <span>cloud:default_ollama</span>
                <span className="text-success">4 / 10 ready</span>
              </div>
              <div className="flex justify-between">
                <span>local:embeddings</span>
                <span className="text-success">2 / 2 ready</span>
              </div>
            </div>
          </div>
        ) : (
          <div className="text-xs text-text-muted">
            Active contextual tab: <strong className="text-text">{tab}</strong>
          </div>
        )}
      </RightAuxPane>
    </div>
  );
}

export const InspectorTab: Story = {
  render: () => <AuxHarness initialTab="inspector" />,
};

export const LogsTab: Story = {
  render: () => <AuxHarness initialTab="logs" />,
};

export const AIGatewayTab: Story = {
  render: () => <AuxHarness initialTab="ai" />,
};

export const ConnectIDETab: Story = {
  render: () => <AuxHarness initialTab="connect" />,
};

export const OverlayNarrow: Story = {
  render: () => (
    <div className="max-w-[720px] border border-border overflow-hidden">
      <AuxHarness initialTab="logs" overlay />
    </div>
  ),
};
