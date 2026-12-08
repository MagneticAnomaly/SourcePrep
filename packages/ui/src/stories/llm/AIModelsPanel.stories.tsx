import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { AIModelsPanel } from '../../components/llm/models';
import type { LLMConfig } from '../../types';

const endpoints = [
  { id: 'local', name: 'Default Ollama', provider: 'ollama' as const, url: 'http://localhost:11434', local_concurrency: 1, cloud_concurrency: 2 },
  { id: 'cloud', name: 'Ollama Cloud', provider: 'ollama' as const, url: 'https://ollama.com', plan_tier: 'pro', cloud_concurrency: 3 },
];

const models = {
  local: ['gemma3:12b', 'gemma3:27b', 'qwen3-coder:30b', 'nomic-embed-text'],
  cloud: ['kimi-k2.5:cloud', 'gemini-3-flash-preview:cloud', 'qwen3-coder-next:cloud'],
};

const details = {
  local: [
    { name: 'gemma3:12b', context_tokens: 131072 },
    { name: 'gemma3:27b', context_tokens: 131072 },
    { name: 'qwen3-coder:30b', context_tokens: 262144 },
  ],
  cloud: [
    { name: 'kimi-k2.5:cloud', context_tokens: 262144 },
    { name: 'gemini-3-flash-preview:cloud', context_tokens: 1048576 },
  ],
};

function Story({ initial }: { initial: LLMConfig }) {
  const [config, setConfig] = useState(initial);
  return (
    <div className="max-w-3xl p-8">
      <AIModelsPanel
        config={config}
        onConfigChange={setConfig}
        onAddEndpoint={(ep) => setConfig((c) => ({ ...c, saved_endpoints: [...c.saved_endpoints, { ...ep, id: `ep-${Date.now()}` }] }))}
        onEditEndpoint={(ep) => setConfig((c) => ({ ...c, saved_endpoints: c.saved_endpoints.map((e) => (e.id === ep.id ? ep : e)) }))}
        onDeleteEndpoint={(id) => setConfig((c) => ({ ...c, saved_endpoints: c.saved_endpoints.filter((e) => e.id !== id) }))}
        onTestEndpoint={async () => ({ success: true, message: 'ok' })}
        onFetchModels={async (id) => models[id as keyof typeof models] ?? []}
        onTestModel={async () => ({ success: true, message: 'ok' })}
        onHFDownload={() => undefined}
        availableModels={models}
        modelDetails={details}
      />
    </div>
  );
}

const meta: Meta<typeof Story> = {
  title: 'LLM/AIModelsPanel',
  component: Story,
};
export default meta;
type S = StoryObj<typeof Story>;

export const SimpleLocal: S = {
  args: {
    initial: {
      embedding: { source: 'huggingface', hf_downloaded: true },
      small_model: { enabled: true, endpoint_id: 'local', model: 'gemma3:12b' },
      large_model: { enabled: false },
      code_model: { enabled: false },
      saved_endpoints: [endpoints[0]],
    },
  },
};

export const Hybrid: S = {
  args: {
    initial: {
      embedding: { source: 'huggingface', hf_downloaded: true },
      small_model: { enabled: true, endpoint_id: 'local', model: 'gemma3:12b' },
      large_model: { enabled: true, endpoint_id: 'cloud', model: 'kimi-k2.5:cloud' },
      code_model: { enabled: false },
      coordinator_model: { enabled: true, endpoint_id: 'cloud', model: 'gemini-3-flash-preview:cloud', inherit_from_large: false },
      frontier_archeology_model: { enabled: true, endpoint_id: 'local', model: 'gemma3:27b' },
      saved_endpoints: endpoints,
    },
  },
};

export const FirstRun: S = {
  args: {
    initial: {
      embedding: { source: 'huggingface' },
      small_model: { enabled: false },
      large_model: { enabled: false },
      code_model: { enabled: false },
      saved_endpoints: [],
    },
  },
};
