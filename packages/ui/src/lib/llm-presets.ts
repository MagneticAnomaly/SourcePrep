/**
 * Model recommendations + one-click stack presets.
 *
 * The slot cards in AIModelsSettings are the single source of truth for
 * assignment — the backend resolves every task through TASK_TO_SLOT, so a
 * "preset" here is just a coordinated write across the slot cards, not a
 * separate assignment mode.
 *
 * A1: presets never name a concrete model. They pick an endpoint per slot
 * and choose the first *recommended* model present on that endpoint's live
 * model list (falling back to the user's existing pick when it's listed,
 * then to whatever the endpoint reports first).
 */

import type { LLMConfig, LLMSlotConfig } from '../types';
import { isLocalProvider } from '../components/llm/provider-utils';

// Recommended models per slot.
// Phase 112: quality-first cloud-centric stack.
// Small + Coordinator share gemini-3-flash-preview:cloud (JSON-reliable,
// 1M ctx, no thinking overhead). Large = kimi-k2.5:cloud for deep reasoning.
// qwen3 base family removed (8b/14b/30b) in favor of the cloud stack or
// gemma3 for air-gapped fallback. qwen3-coder retained for code slot.
// Archeology slots prefer the same frontier/1M-class models — workers send
// whole subsystems per call.
// See docs/Phase112_Gemini/SWARM_UI_PLAN_v2.md §4.
const RECOMMENDED_MODELS: Record<string, string[]> = {
  embedding: ['nomic-embed-text', 'nomic-embed-code'],
  small: ['gemini-3-flash-preview:cloud', 'gemma3:12b'],
  large: ['kimi-k2.5:cloud', 'gemma3:27b'],
  coordinator: ['gemini-3-flash-preview:cloud', 'gemma3:27b'],
  code: ['qwen3-coder-next:cloud', 'qwen3-coder:30b'],
  frontier_archeology: ['kimi-k2.5:cloud', 'gemma3:27b'],
  frontier_archeology_coordinator: ['gemini-3-flash-preview:cloud', 'kimi-k2.5:cloud', 'gemma3:27b'],
};

/** Check if a model name matches an entry in the available list (handles ':latest' suffix) */
export function modelInList(model: string, list: string[]): boolean {
  return list.some(
    (m) => m === model || m === `${model}:latest` || model === `${m}:latest`
      || m.replace(/:latest$/, '') === model.replace(/:latest$/, '')
  );
}

/** Find the first recommended model present in the available list */
export function findRecommended(slot: string, list: string[]): string | undefined {
  const recs = RECOMMENDED_MODELS[slot] ?? [];
  for (const rec of recs) {
    const match = list.find(
      (m) => m === rec || m === `${rec}:latest` || m.replace(/:latest$/, '') === rec.replace(/:latest$/, '')
    );
    if (match) return match;
  }
  return undefined;
}

/** Keep the user's existing pick if the endpoint serves it, else a recommended, else the first listed. */
function pickModel(slot: string, models: string[], current?: string): string | undefined {
  if (current && modelInList(current, models)) return current;
  return findRecommended(slot, models) ?? models[0];
}

// ── Stack presets ────────────────────────────────────────────────

export type StackPresetId = 'local-offline' | 'balanced-hybrid' | 'cloud-frontier';

export const STACK_PRESETS: Array<{ value: StackPresetId; label: string; description: string }> = [
  {
    value: 'local-offline',
    label: 'Local / Offline',
    description: 'Every slot on your local endpoint — nothing leaves the machine.',
  },
  {
    value: 'balanced-hybrid',
    label: 'Balanced Hybrid',
    description: 'Fast + code local; thinking, coordinator, and archeology on cloud.',
  },
  {
    value: 'cloud-frontier',
    label: 'Cloud Frontier',
    description: 'Every reasoning slot on your cloud endpoint, including archeology.',
  },
];

export interface StackPresetResult {
  patch: Partial<LLMConfig>;
  warnings: string[];
}

/**
 * Apply a stack preset. Fetches the target endpoint's live model list for
 * each touched slot, picks the best model per slot, and returns a config
 * patch (the caller merges it into LLMConfig; auto-save persists it).
 *
 * When a preset wants a cloud endpoint but none exists, cloud-bound slots
 * are pointed at the local endpoint instead and a warning is returned —
 * the user can see and fix each card rather than silently failing.
 */
export async function applyStackPreset(
  presetId: StackPresetId,
  config: LLMConfig,
  fetchModels: (endpointId: string, slot?: string) => Promise<string[]>,
): Promise<StackPresetResult> {
  const endpoints = config.saved_endpoints || [];
  const localEp = endpoints.find((e) => isLocalProvider(e.provider)) ?? endpoints[0];
  const cloudEp = endpoints.find((e) => !isLocalProvider(e.provider));

  const warnings: string[] = [];
  if (!localEp && !cloudEp) {
    return {
      patch: {},
      warnings: ['No endpoints configured — add one in Endpoint Manager, then re-apply the preset.'],
    };
  }

  let warnedNoCloud = false;
  const target = (want: 'local' | 'cloud') => {
    if (want === 'local') return localEp ?? cloudEp!;
    if (cloudEp) return cloudEp;
    if (!warnedNoCloud) {
      warnedNoCloud = true;
      warnings.push(
        `No cloud endpoint configured — cloud-assigned slots were pointed at "${localEp!.name}" instead.`
      );
    }
    return localEp!;
  };

  const slotCfg = async (
    want: 'local' | 'cloud',
    slot: string,
    slotKey: string,
    current?: string,
  ): Promise<LLMSlotConfig> => {
    const ep = target(want);
    const models = await fetchModels(ep.id, slotKey);
    return { enabled: true, endpoint_id: ep.id, model: pickModel(slot, models, current) };
  };

  const patch: Partial<LLMConfig> = { assignment_mode: 'structured' };

  if (presetId === 'local-offline') {
    // Embedding: built-in ONNX keeps the stack fully offline.
    patch.embedding = { ...config.embedding, source: 'huggingface' };
    patch.small_model = await slotCfg('local', 'small', 'small_model', config.small_model?.model);
    patch.large_model = await slotCfg('local', 'large', 'large_model', config.large_model?.model);
    patch.code_model = await slotCfg('local', 'code', 'code_model', config.code_model?.model);
    patch.coordinator_model = { enabled: false, ...config.coordinator_model, inherit_from_large: true };
    patch.frontier_archeology_model = await slotCfg(
      'local', 'frontier_archeology', 'frontier_archeology_model', config.frontier_archeology_model?.model,
    );
    patch.frontier_archeology_coordinator_model = {
      enabled: false,
      ...config.frontier_archeology_coordinator_model,
      inherit_from_worker: true,
    };
  } else if (presetId === 'balanced-hybrid') {
    patch.small_model = await slotCfg('local', 'small', 'small_model', config.small_model?.model);
    patch.code_model = await slotCfg('local', 'code', 'code_model', config.code_model?.model);
    patch.large_model = await slotCfg('cloud', 'large', 'large_model', config.large_model?.model);
    patch.coordinator_model = { enabled: false, ...config.coordinator_model, inherit_from_large: true };
    patch.frontier_archeology_model = await slotCfg(
      'cloud', 'frontier_archeology', 'frontier_archeology_model', config.frontier_archeology_model?.model,
    );
    patch.frontier_archeology_coordinator_model = {
      enabled: false,
      ...config.frontier_archeology_coordinator_model,
      inherit_from_worker: true,
    };
  } else {
    // cloud-frontier: every reasoning slot on cloud.
    patch.small_model = await slotCfg('cloud', 'small', 'small_model', config.small_model?.model);
    patch.large_model = await slotCfg('cloud', 'large', 'large_model', config.large_model?.model);
    patch.code_model = await slotCfg('cloud', 'code', 'code_model', config.code_model?.model);
    const coordEp = target('cloud');
    const coordModels = await fetchModels(coordEp.id, 'coordinator_model');
    patch.coordinator_model = {
      enabled: true,
      endpoint_id: coordEp.id,
      model: pickModel('coordinator', coordModels, config.coordinator_model?.model),
      inherit_from_large: false,
    };
    patch.frontier_archeology_model = await slotCfg(
      'cloud', 'frontier_archeology', 'frontier_archeology_model', config.frontier_archeology_model?.model,
    );
    patch.frontier_archeology_coordinator_model = {
      enabled: false,
      ...config.frontier_archeology_coordinator_model,
      inherit_from_worker: true,
    };
  }

  return { patch, warnings };
}
