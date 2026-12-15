/**
 * Provider facts shared by the provider list and the provider sheet:
 * which UI provider options exist, their default URLs, and thin wrappers
 * delegating classification/table keys to `providerProfile.ts`.
 */
import type { LLMProvider, SavedEndpoint } from '../../../types';
import {
  endpointHost,
  mapProviderToTableKey,
  providerNeedsCloudPlan,
  resolveProviderProfile,
  type ProviderTable,
} from '../providerProfile';

const EMPTY_TABLE: ProviderTable = { providers: {} };

export interface ProviderTypeOption {
  value: LLMProvider;
  label: string;
  defaultUrl?: string;
}

export const PROVIDER_TYPES: ProviderTypeOption[] = [
  { value: 'ollama', label: 'Ollama', defaultUrl: 'http://localhost:11434' },
  { value: 'lm-studio', label: 'LM Studio', defaultUrl: 'http://localhost:1234' },
  { value: 'openai-compatible', label: 'OpenAI-compatible' },
  { value: 'anthropic', label: 'Anthropic', defaultUrl: 'https://api.anthropic.com' },
  { value: 'google', label: 'Google Gemini', defaultUrl: 'https://generativelanguage.googleapis.com' },
  { value: 'openai', label: 'OpenAI', defaultUrl: 'https://api.openai.com/v1' },
  { value: 'azure-openai' as LLMProvider, label: 'Azure OpenAI' },
];

export const OLLAMA_CLOUD_URL = 'https://ollama.com';

export function providerTypeLabel(p: LLMProvider): string {
  return PROVIDER_TYPES.find((t) => t.value === p)?.label ?? p;
}

export function defaultUrlFor(p: LLMProvider): string {
  return PROVIDER_TYPES.find((t) => t.value === p)?.defaultUrl ?? '';
}

export function isLocalProviderType(p: LLMProvider): boolean {
  return p === 'ollama' || p === 'lm-studio';
}

export function needsApiKey(p: LLMProvider, url: string, table?: ProviderTable): boolean {
  if (p === 'ollama') return isOllamaCloudUrl(url);
  if (table) return resolveProviderProfile(table, p, url).isCloud;
  return !isLocalProviderType(p);
}

export function isOllamaCloudUrl(url: string): boolean {
  const host = endpointHost(url);
  return host === 'ollama.com' || host.endsWith('.ollama.com');
}

/** Cloud providers express capacity as a plan tier (PlanDropdown). */
export function usesCloudPlan(p: LLMProvider, url: string, table?: ProviderTable): boolean {
  if (table && Object.keys(table.providers ?? {}).length > 0) {
    return providerNeedsCloudPlan(table, p, url);
  }
  if (p === 'ollama') return isOllamaCloudUrl(url);
  return resolveProviderProfile(EMPTY_TABLE, p, url).isCloud;
}

/** Key into /llm/plan-limits. */
export function planTableKey(p: LLMProvider, url: string, table?: ProviderTable): string {
  if (table && Object.keys(table.providers ?? {}).length > 0) {
    return mapProviderToTableKey(table, p, url);
  }
  if (p === 'ollama') return isOllamaCloudUrl(url) ? 'ollama_cloud' : 'ollama_local';
  return mapProviderToTableKey(EMPTY_TABLE, p, url);
}

export function ollamaCloudTier(n: number): 'off' | 'free' | 'pro' | 'max' {
  if (n <= 0) return 'off';
  if (n === 1) return 'free';
  if (n <= 3) return 'pro';
  return 'max';
}

/** One-line capacity summary for a provider row. */
export function capacitySummary(ep: SavedEndpoint, table?: ProviderTable): string {
  if (usesCloudPlan(ep.provider, ep.url, table)) {
    if (ep.plan_tier === 'auto') return 'adaptive capacity';
    const n = ep.cloud_concurrency ?? 0;
    if (ep.plan_tier && ep.plan_tier !== 'custom') return `${ep.plan_tier} plan · ${n || 'auto'} parallel`;
    return n > 0 ? `${n} parallel` : 'adaptive capacity';
  }
  if (isLocalProviderType(ep.provider) || !usesCloudPlan(ep.provider, ep.url, table)) {
    const local = ep.local_concurrency ?? 1;
    const cloud = ep.provider === 'ollama' ? ep.cloud_concurrency ?? 0 : 0;
    const parts = [`${local} GPU slot${local === 1 ? '' : 's'}`];
    if (cloud > 0) parts.push(`${cloud} cloud-routed`);
    return parts.join(' · ');
  }
  return '';
}

export function hostOf(url: string): string {
  try {
    const u = new URL(url);
    return u.port ? `${u.hostname}:${u.port}` : u.hostname;
  } catch {
    return endpointHost(url) || url;
  }
}
