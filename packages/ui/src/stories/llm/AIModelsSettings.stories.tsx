import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { AIModelsSettings } from '../../components/llm/AIModelsSettings';
import type {
  EndpointTestResult,
  LLMConfig,
  ModelSlotType,
  SavedEndpoint,
} from '../../types';

const meta: Meta<typeof AIModelsSettings> = {
  title: 'Dashboard/LLM/AIModelsSettings',
  component: AIModelsSettings,
  tags: ['autodocs'],
  parameters: {
    layout: 'padded',
  },
};

export default meta;
type Story = StoryObj<typeof AIModelsSettings>;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

const baseEndpoints: SavedEndpoint[] = [
  {
    id: 'local-ollama',
    name: 'Local Ollama',
    provider: 'ollama',
    url: 'http://localhost:11434',
  },
  {
    id: 'gpu-ollama',
    name: 'GPU Server',
    provider: 'ollama',
    url: 'http://192.168.1.100:11434',
  },
  {
    id: 'openai',
    name: 'OpenAI',
    provider: 'openai',
    url: 'https://api.openai.com/v1',
    api_key: '********',
  },
];

const baseConfig: LLMConfig = {
  embedding: {
    source: 'endpoint',
    endpoint_id: 'local-ollama',
    model: 'nomic-embed-text',
    hf_repo_id: 'nomic-ai/nomic-embed-text-v1.5',
    hf_downloaded: false,
    hf_download_progress: undefined,
  },
  small_model: {
    enabled: true,
    endpoint_id: 'local-ollama',
    model: 'qwen3:4b-instruct',
  },
  large_model: {
    enabled: true,
    endpoint_id: 'gpu-ollama',
    model: 'qwen3:8b',
  },
  code_model: {
    enabled: false,
  },
  saved_endpoints: baseEndpoints,
};

export const Default: Story = {
  render: () => {
    const [config, setConfig] = useState<LLMConfig>(baseConfig);
    const [availableModels, setAvailableModels] = useState<Record<string, string[]>>({
      'local-ollama': ['nomic-embed-text', 'qwen3:4b', 'qwen3:1.7b', 'gemma3:4b'],
      'gpu-ollama': ['qwen3:8b', 'qwen3:14b', 'qwen3:30b', 'qwen3-coder:30b'],
      openai: ['gpt-4.1-mini', 'gpt-4.1-nano', 'gpt-4.1'],
    });
    const [loadingModels, setLoadingModels] = useState<Record<string, boolean>>({});
    const [testingSlot, setTestingSlot] = useState<ModelSlotType | null>(null);
    const [testResults, setTestResults] = useState<Record<string, EndpointTestResult>>({});

    return (
      <AIModelsSettings
        config={config}
        onConfigChange={setConfig}
        availableModels={availableModels}
        loadingModels={loadingModels}
        testingSlot={testingSlot}
        testResults={testResults}
        onAddEndpoint={(ep) =>
          setConfig((prev) => ({
            ...prev,
            saved_endpoints: [
              ...prev.saved_endpoints,
              {
                id: `ep-${prev.saved_endpoints.length + 1}`,
                ...ep,
              },
            ],
          }))
        }
        onEditEndpoint={(endpoint) =>
          setConfig((prev) => ({
            ...prev,
            saved_endpoints: prev.saved_endpoints.map((e) => (e.id === endpoint.id ? endpoint : e)),
          }))
        }
        onDeleteEndpoint={(id) =>
          setConfig((prev) => ({
            ...prev,
            saved_endpoints: prev.saved_endpoints.filter((e) => e.id !== id),
          }))
        }
        onTestEndpoint={async (endpoint) => {
          await sleep(350);
          if (endpoint.provider === 'ollama') {
            return {
              success: true,
              message: 'Connected. Models loaded.',
              models: availableModels[endpoint.id] || [],
            };
          }
          if ((endpoint.provider === 'openai' || endpoint.provider === 'anthropic') && !endpoint.api_key) {
            return { success: false, message: 'Missing API key' };
          }
          return { success: true, message: 'Connected.' };
        }}
        onFetchModels={async (endpointId) => {
          setLoadingModels((prev) => ({ ...prev, [endpointId]: true }));
          await sleep(400);

          const modelsByEndpoint: Record<string, string[]> = {
            'local-ollama': ['nomic-embed-text', 'qwen3:4b', 'qwen3:1.7b', 'gemma3:4b'],
            'gpu-ollama': ['qwen3:8b', 'qwen3:14b', 'qwen3:30b', 'qwen3-coder:30b'],
            openai: ['gpt-4.1-mini', 'gpt-4.1-nano', 'gpt-4.1'],
          };

          setAvailableModels((prev) => ({
            ...prev,
            [endpointId]: modelsByEndpoint[endpointId] || [],
          }));
          setLoadingModels((prev) => ({ ...prev, [endpointId]: false }));
          return modelsByEndpoint[endpointId] || [];
        }}
        onTestModel={async (slotType) => {
          setTestingSlot(slotType);
          await sleep(450);
          const result: EndpointTestResult = { success: true, message: 'Test succeeded.' };
          setTestResults((prev) => ({ ...prev, [slotType]: result }));
          setTestingSlot(null);
          return result;
        }}
        onHFDownload={() => {
          setConfig((prev) => ({
            ...prev,
            embedding: {
              ...prev.embedding,
              source: 'huggingface',
              hf_downloaded: false,
              hf_download_progress: 0.35,
            },
          }));
        }}
      />
    );
  },
};

/**
 * Legacy mapped-mode configs migrate to the tiered picker on load —
 * the migration notice explains that blocks were replaced by the slot cards.
 */
export const MigratedFromMapped: Story = {
  render: () => {
    const [config, setConfig] = useState<LLMConfig>({
      ...baseConfig,
      assignment_mode: 'mapped',
      assignment_blocks: [
        { id: 'block-1', endpoint_id: 'gpu-ollama', model: 'qwen3:8b', tasks: ['enrichment', 'clustering'] },
      ],
    });
    return (
      <AIModelsSettings
        config={config}
        onConfigChange={setConfig}
        availableModels={{
          'local-ollama': ['nomic-embed-text', 'qwen3:4b'],
          'gpu-ollama': ['qwen3:8b', 'qwen3:14b', 'qwen3-coder:30b'],
          openai: ['gpt-4.1-mini', 'gpt-4.1'],
        }}
        onAddEndpoint={() => {}}
        onEditEndpoint={() => {}}
        onDeleteEndpoint={() => {}}
        onTestEndpoint={async () => ({ success: true, message: 'Connected.' })}
        onFetchModels={async () => []}
        onTestModel={async () => ({ success: true, message: 'Test succeeded.' })}
        onHFDownload={() => {}}
      />
    );
  },
};

/**
 * Tier 4 configured: the frontier archeology slots with an explicit
 * coordinator and a sub-200k context-window warning on the worker.
 */
export const ArcheologyConfigured: Story = {
  render: () => {
    const [config, setConfig] = useState<LLMConfig>({
      ...baseConfig,
      frontier_archeology_model: {
        enabled: true,
        endpoint_id: 'gpu-ollama',
        model: 'qwen3:14b',
      },
      frontier_archeology_coordinator_model: {
        enabled: true,
        endpoint_id: 'gpu-ollama',
        model: 'qwen3:8b',
        inherit_from_worker: false,
      },
    });
    return (
      <AIModelsSettings
        config={config}
        onConfigChange={setConfig}
        availableModels={{
          'local-ollama': ['nomic-embed-text', 'qwen3:4b'],
          'gpu-ollama': ['qwen3:8b', 'qwen3:14b', 'qwen3:30b', 'qwen3-coder:30b'],
          openai: ['gpt-4.1-mini', 'gpt-4.1'],
        }}
        modelDetails={{
          'gpu-ollama': [
            { name: 'qwen3:14b', context_tokens: 128_000 },
            { name: 'qwen3:8b', context_tokens: 128_000 },
            { name: 'qwen3:30b', context_tokens: 262_144 },
          ],
        }}
        onAddEndpoint={() => {}}
        onEditEndpoint={() => {}}
        onDeleteEndpoint={() => {}}
        onTestEndpoint={async () => ({ success: true, message: 'Connected.' })}
        onFetchModels={async () => []}
        onTestModel={async () => ({ success: true, message: 'Test succeeded.' })}
        onHFDownload={() => {}}
      />
    );
  },
};
