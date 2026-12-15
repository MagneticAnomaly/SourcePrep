/**
 * The dashboard's endpoint -> provider-profile matcher, held to the same
 * cases as the daemon's.
 *
 * `tests/fixtures/provider_profile_cases.json` is asserted here against
 * `resolveProviderProfile` and in `tests/test_provider_profile.py` against
 * `prep.services.pipeline.provider_profile`, both over the real
 * `src/prep/data/concurrency_limits.json`. The two matchers decide the
 * same thing in two languages (which plan control the form shows, and how
 * the scheduler treats the endpoint once saved); this is what stops them
 * drifting. Add a case to the fixture before changing either.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  endpointHost,
  isLocalHost,
  mapProviderToTableKey,
  providerNeedsCloudPlan,
  resolveProviderProfile,
  type ProviderTable,
} from '../providerProfile';
import { providerOffersAuto, type PlanLimitsTable } from '../PlanDropdown';
import { capacitySummary, planTableKey, usesCloudPlan } from '../models/provider-capacity';
import { isCloudEndpoint } from '../models/roles';

const REPO = resolve(__dirname, '../../../../../..');
const TABLE = JSON.parse(
  readFileSync(resolve(REPO, 'src/prep/data/concurrency_limits.json'), 'utf-8'),
) as PlanLimitsTable;

interface Case {
  name: string;
  endpoint: { provider: string; url: string };
  slot_is_cloud?: boolean | null;
  expect: { table_key: string; is_cloud: boolean; capacity_model: string };
}

const CASES = (
  JSON.parse(
    readFileSync(resolve(REPO, 'tests/fixtures/provider_profile_cases.json'), 'utf-8'),
  ) as { cases: Case[] }
).cases;

// A case that asks about one scheduler slot of an endpoint is the
// daemon's alone; the form only ever asks about the endpoint.
const ENDPOINT_CASES = CASES.filter((c) => c.slot_is_cloud === undefined || c.slot_is_cloud === null);

describe('resolveProviderProfile — shared cases', () => {
  it('has the cases', () => {
    expect(ENDPOINT_CASES.length).toBeGreaterThan(50);
  });

  it.each(ENDPOINT_CASES.map((c) => [c.name, c] as const))('%s', (_name, c) => {
    const profile = resolveProviderProfile(TABLE, c.endpoint.provider, c.endpoint.url);
    expect({
      table_key: profile.tableKey,
      is_cloud: profile.isCloud,
      capacity_model: profile.capacityModel,
    }).toEqual(c.expect);
  });
});

describe('the plan control an endpoint form shows', () => {
  const needsPlan = (p: string, url: string) => providerNeedsCloudPlan(TABLE, p, url);
  const offersAuto = (p: string, url: string) =>
    needsPlan(p, url) &&
    providerOffersAuto(TABLE.providers[mapProviderToTableKey(TABLE, p, url)]);

  it.each([
    'http://localhost:1234/v1',
    'http://127.0.0.1:1234/v1',
    'http://[::1]:1234/v1',
    'http://gpu-box.lan:8000/v1',
    'http://gpu-box:8000/v1',
    'http://host.docker.internal:1234/v1',
    'http://100.64.1.2:8000/v1',
    'http://box.tailnet-1234.ts.net:8000/v1',
    'localhost:1234/v1',
  ])('a self-hosted compatible endpoint (%s) gets no plan dropdown, so no Auto', (url) => {
    expect(needsPlan('openai-compatible', url)).toBe(false);
    expect(offersAuto('openai-compatible', url)).toBe(false);
  });

  it.each([
    ['openai-compatible', 'https://openrouter.ai/api/v1', 'openrouter'],
    ['openai-compatible', 'https://api.moonshot.ai/v1', 'moonshot_kimi'],
    ['openai-compatible', 'https://api.deepseek.com/v1', 'deepseek'],
    ['openai-compatible', 'https://llm.example.com/v1', 'openai_compatible'],
    ['google', 'https://generativelanguage.googleapis.com', 'google_gemini'],
    ['openai', 'https://api.openai.com/v1', 'openai'],
    ['anthropic', 'https://api.anthropic.com', 'anthropic'],
  ])('%s at %s gets the plan dropdown with Auto', (provider, url, key) => {
    expect(needsPlan(provider, url)).toBe(true);
    expect(mapProviderToTableKey(TABLE, provider, url)).toBe(key);
    expect(offersAuto(provider, url)).toBe(true);
  });

  it('Ollama Cloud gets the plan dropdown without Auto; local Ollama neither', () => {
    expect(needsPlan('ollama', 'https://ollama.com')).toBe(true);
    expect(mapProviderToTableKey(TABLE, 'ollama', 'https://ollama.com')).toBe('ollama_cloud');
    expect(offersAuto('ollama', 'https://ollama.com')).toBe(false);
    expect(needsPlan('ollama', 'http://localhost:11434')).toBe(false);
    expect(needsPlan('lm-studio', 'http://localhost:1234')).toBe(false);
  });

  it('offers Auto exactly when the capacity model is adaptive, for every entry', () => {
    for (const [key, provider] of Object.entries(TABLE.providers)) {
      expect([key, providerOffersAuto(provider)]).toEqual([
        key,
        provider.capacity_model === 'adaptive',
      ]);
    }
  });
});

describe('host parsing', () => {
  it.each([
    ['http://localhost:1234/v1', 'localhost'],
    ['localhost:1234/v1', 'localhost'],
    ['api.openrouter.ai/api/v1', 'api.openrouter.ai'],
    ['http://[::1]:1234/v1', '::1'],
    ['HTTP://Gpu-Box:8000/v1', 'gpu-box'],
    ['https://user:secret@api.x.ai/v1', 'api.x.ai'],
    ['http://localhost.:1234', 'localhost'],
    ['', ''],
    ['   ', ''],
  ])('endpointHost(%j) = %j', (url, host) => {
    expect(endpointHost(url)).toBe(host);
  });

  it('reads the local-host rules from the table', () => {
    const table: Pick<ProviderTable, 'local_hosts'> = {
      local_hosts: { exact: [], suffixes: ['.corp'] },
    };
    expect(isLocalHost('box.corp', table)).toBe(true);
    expect(isLocalHost('box.lan', table)).toBe(false);
    expect(isLocalHost('box.lan', TABLE)).toBe(true);
  });

  it('classifies by host alone when the table is empty', () => {
    const empty: ProviderTable = { providers: {} };
    expect(resolveProviderProfile(empty, 'openai-compatible', 'https://llm.example.com/v1')).toEqual({
      tableKey: 'openai_compatible', isCloud: true, capacityModel: 'adaptive', label: 'openai_compatible',
    });
    expect(resolveProviderProfile(empty, 'openai-compatible', 'http://127.0.0.1:1234/v1')).toEqual({
      tableKey: 'local_server', isCloud: false, capacityModel: 'local', label: 'local_server',
    });
  });
});

describe('UI single-authority hygiene', () => {
  function walkTs(dir: string, out: string[] = []): string[] {
    for (const entry of readdirSync(dir)) {
      if (entry === '__tests__' || entry === 'node_modules' || entry === 'stories') continue;
      const full = join(dir, entry);
      if (statSync(full).isDirectory()) {
        walkTs(full, out);
      } else if (/\.(ts|tsx)$/.test(entry) && !/\.(test|stories)\.(ts|tsx)$/.test(entry)) {
        out.push(full);
      }
    }
    return out;
  }

  it('keeps no duplicate provider-to-table-key or cloud-provider maps outside providerProfile.ts', () => {
    const uiSrc = resolve(__dirname, '../../..');
    const files = walkTs(uiSrc);
    const forbidden = /\b(TABLE_KEYS|PROVIDER_TO_TABLE_KEY|PROVIDER_NEEDS_CLOUD_PLAN|CLOUD_PROVIDERS)\b/;
    const offenders = files.filter((file) => {
      if (file.endsWith('/providerProfile.ts')) return false;
      return forbidden.test(readFileSync(file, 'utf-8'));
    });
    expect(offenders).toEqual([]);
  });

  it('delegates provider-capacity helpers and roles.isCloudEndpoint to providerProfile', () => {
    expect(usesCloudPlan('openai', 'https://api.openai.com/v1', TABLE)).toBe(true);
    expect(usesCloudPlan('openai-compatible', 'http://localhost:1234/v1', TABLE)).toBe(false);
    expect(usesCloudPlan('openai-compatible', 'https://openrouter.ai/api/v1', TABLE)).toBe(true);
    expect(planTableKey('google', 'https://generativelanguage.googleapis.com', TABLE)).toBe('google_gemini');
    expect(isCloudEndpoint({ id: '1', name: 'Local', provider: 'openai-compatible', url: 'http://127.1:1234/v1' })).toBe(false);
    expect(isCloudEndpoint({ id: '2', name: 'OR', provider: 'openai-compatible', url: 'https://openrouter.ai/api/v1' })).toBe(true);
    expect(capacitySummary({ id: '2', name: 'OR', provider: 'openai-compatible', url: 'https://openrouter.ai/api/v1', plan_tier: 'auto', cloud_concurrency: 0 }, TABLE)).toBe('adaptive capacity');
  });
});
