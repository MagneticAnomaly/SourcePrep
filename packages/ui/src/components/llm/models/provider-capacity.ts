/**
 * Provider facts shared by the provider list and the provider sheet:
 * which types exist, their default URLs, whether they need an API key, and
 * how their capacity is expressed (a cloud plan vs. local GPU slots).
 *
 * Mirrors the rules in EndpointManager so both surfaces agree while the old
 * component is still exported.
 */
import type { LLMProvider, SavedEndpoint } from '../../../types';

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

export function needsApiKey(p: LLMProvider, url: string): boolean {
  if (p === 'ollama') return isOllamaCloudUrl(url);
  return !isLocalProviderType(p);
}

export function isOllamaCloudUrl(url: string): boolean {
  try {
    const host = new URL(url).hostname.toLowerCase();
    return host === 'ollama.com' || host.endsWith('.ollama.com');
  } catch {
    return false;
  }
}

/** Cloud providers express capacity as a plan tier (PlanDropdown). */
export function usesCloudPlan(p: LLMProvider, url: string): boolean {
  if (p === 'ollama') return isOllamaCloudUrl(url);
  return p === 'openai' || p === 'anthropic' || p === 'google' || p === 'openai-compatible';
}

const TABLE_KEYS: Partial<Record<LLMProvider, string>> = {
  openai: 'openai',
  anthropic: 'anthropic',
  'openai-compatible': 'openai_compatible',
  google: 'google_gemini',
};

/** Key into /llm/plan-limits. */
export function planTableKey(p: LLMProvider, url: string): string {
  if (p === 'ollama') return isOllamaCloudUrl(url) ? 'ollama_cloud' : 'ollama_local';
  return TABLE_KEYS[p] ?? String(p);
}

export function ollamaCloudTier(n: number): 'off' | 'free' | 'pro' | 'max' {
  if (n <= 0) return 'off';
  if (n === 1) return 'free';
  if (n <= 3) return 'pro';
  return 'max';
}

/** One-line capacity summary for a provider row. */
export function capacitySummary(ep: SavedEndpoint): string {
  if (usesCloudPlan(ep.provider, ep.url)) {
    if (ep.plan_tier === 'auto') return 'adaptive capacity';
    const n = ep.cloud_concurrency ?? 0;
    if (ep.plan_tier && ep.plan_tier !== 'custom') return `${ep.plan_tier} plan · ${n || 'auto'} parallel`;
    return n > 0 ? `${n} parallel` : 'capacity not set';
  }
  if (isLocalProviderType(ep.provider)) {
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
    return url;
  }
}
