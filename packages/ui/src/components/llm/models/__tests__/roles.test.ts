import { describe, expect, it } from 'vitest';
import type { LLMConfig } from '../../../../types';
import {
  ROLES,
  applyRoleChoice,
  assignmentStatus,
  decodeModelValue,
  encodeModelValue,
  getRoleChoice,
  resolveRole,
  roleDef,
  runsInCloud,
} from '../roles';

const base = (): LLMConfig => ({
  embedding: { source: 'huggingface' },
  small_model: { enabled: true, endpoint_id: 'local', model: 'gemma3:12b' },
  large_model: { enabled: false },
  code_model: { enabled: false },
  saved_endpoints: [
    { id: 'local', name: 'Default Ollama', provider: 'ollama', url: 'http://localhost:11434' },
    { id: 'cloud', name: 'Ollama Cloud', provider: 'ollama', url: 'https://ollama.com' },
  ],
});

describe('getRoleChoice', () => {
  it('treats unset large/code as inheriting from Fast', () => {
    const c = base();
    expect(getRoleChoice(c, roleDef('large_model'))).toEqual({ kind: 'inherit' });
    expect(getRoleChoice(c, roleDef('code_model'))).toEqual({ kind: 'inherit' });
  });
  it('reports a required role with no model as unset', () => {
    const c = { ...base(), small_model: { enabled: false } };
    expect(getRoleChoice(c, roleDef('small_model'))).toEqual({ kind: 'unset' });
    expect(getRoleChoice(c, roleDef('frontier_archeology_model'))).toEqual({ kind: 'unset' });
  });
  it('honours inherit_from_large even when an old model is still stored', () => {
    const c = { ...base(), coordinator_model: { enabled: true, endpoint_id: 'cloud', model: 'x', inherit_from_large: true } };
    expect(getRoleChoice(c, roleDef('coordinator_model'))).toEqual({ kind: 'inherit' });
  });
  it('reads an explicit coordinator model when the flag is off', () => {
    const c = { ...base(), coordinator_model: { enabled: true, endpoint_id: 'cloud', model: 'x', inherit_from_large: false } };
    expect(getRoleChoice(c, roleDef('coordinator_model'))).toEqual({ kind: 'model', endpointId: 'cloud', model: 'x' });
  });
});

describe('applyRoleChoice', () => {
  it('writes a model and clears the inherit flag', () => {
    const next = applyRoleChoice(base(), roleDef('coordinator_model'), { kind: 'model', endpointId: 'cloud', model: 'flash' });
    expect(next.coordinator_model).toMatchObject({ endpoint_id: 'cloud', model: 'flash', enabled: true, inherit_from_large: false });
  });
  it('sets the flag but keeps the stored model when switching back to inherit', () => {
    const withModel = applyRoleChoice(base(), roleDef('frontier_archeology_coordinator_model'), { kind: 'model', endpointId: 'cloud', model: 'k' });
    const next = applyRoleChoice(withModel, roleDef('frontier_archeology_coordinator_model'), { kind: 'inherit' });
    expect(next.frontier_archeology_coordinator_model).toMatchObject({ inherit_from_worker: true, model: 'k' });
    expect(getRoleChoice(next, roleDef('frontier_archeology_coordinator_model')).kind).toBe('inherit');
  });
  it('clears endpoint and model for flagless inheritance (large \u2192 small)', () => {
    const withModel = applyRoleChoice(base(), roleDef('large_model'), { kind: 'model', endpointId: 'cloud', model: 'kimi' });
    const next = applyRoleChoice(withModel, roleDef('large_model'), { kind: 'inherit' });
    expect(next.large_model).toMatchObject({ endpoint_id: undefined, model: undefined, enabled: false });
  });
  it('does not touch other roles', () => {
    const c = base();
    const next = applyRoleChoice(c, roleDef('code_model'), { kind: 'model', endpointId: 'local', model: 'coder' });
    expect(next.small_model).toBe(c.small_model);
  });
});

describe('resolveRole', () => {
  it('follows the chain coordinator \u2192 large \u2192 small, naming the role that owns the model', () => {
    expect(resolveRole(base(), 'coordinator_model')).toEqual({ endpointId: 'local', model: 'gemma3:12b', via: 'small_model' });
  });
  it('returns null when nothing in the chain is set', () => {
    expect(resolveRole(base(), 'frontier_archeology_coordinator_model')).toBeNull();
  });
});

describe('value encoding', () => {
  it('round-trips models containing colons', () => {
    const v = encodeModelValue('ep:1', 'kimi-k2.5:cloud');
    expect(decodeModelValue(v)).toEqual({ endpointId: 'ep:1', model: 'kimi-k2.5:cloud' });
  });
});

describe('runsInCloud', () => {
  it('flags :cloud models served through a local Ollama', () => {
    const local = base().saved_endpoints[0];
    expect(runsInCloud(local, 'gemma3:12b')).toBe(false);
    expect(runsInCloud(local, 'kimi-k2.5:cloud')).toBe(true);
    expect(runsInCloud(base().saved_endpoints[1], 'anything')).toBe(true);
  });
});

describe('assignmentStatus', () => {
  const inputs = { endpoints: base().saved_endpoints, availableModels: {}, loadingModels: {}, testResults: {} };
  it('says the provider was removed', () => {
    expect(assignmentStatus('gone', 'm', 'small', inputs).kind).toBe('error');
  });
  it('treats a listed model as available (ignoring :latest)', () => {
    expect(assignmentStatus('local', 'gemma3:12b', 'small', { ...inputs, availableModels: { local: ['gemma3:12b:latest'] } }).kind).toBe('available');
  });
  it('flags a model missing from a loaded list', () => {
    expect(assignmentStatus('local', 'gemma3:12b', 'small', { ...inputs, availableModels: { local: ['other'] } }).kind).toBe('missing');
  });
  it('prefers a test result over the list', () => {
    expect(assignmentStatus('local', 'x', 'small', { ...inputs, testResults: { small: { success: true, message: 'ok' } } }).kind).toBe('ready');
  });
});

it('covers every LLM slot exactly once', () => {
  expect(new Set(ROLES.map((r) => r.key)).size).toBe(ROLES.length);
});
