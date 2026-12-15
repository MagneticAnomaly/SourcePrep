/**
 * The role table behind Settings → AI Models.
 *
 * A "role" is one LLM slot in `LLMConfig`, described the way the user thinks
 * about it: what it is called and what it powers. Every per-slot behaviour the
 * old page spread across seven hand-written card handlers lives here instead:
 *
 * - which role an unset optional role falls back to (the backend's rule:
 *   `_SLOT_FALLBACK_TO_SMALL` for code/large, `inherit_from_large` for the swarm
 *   coordinator, `inherit_from_worker` for the archeology coordinator);
 * - how a picker choice is written back to the slot;
 * - what the row's status glyph says.
 *
 * The persisted shape does not change: every role still stores
 * `{ endpoint_id, model }` (plus the inherit flag where one exists).
 */

import type { EndpointTestResult, LLMConfig, LLMSlotConfig, SavedEndpoint } from '../../../types';

export type RoleKey =
  | 'small_model'
  | 'large_model'
  | 'code_model'
  | 'coordinator_model'
  | 'frontier_archeology_model'
  | 'frontier_archeology_coordinator_model';

/** Slot ids the existing test handler (`onTestModel`) accepts. */
export type TestSlot =
  | 'embedding'
  | 'small'
  | 'large'
  | 'code'
  | 'coordinator'
  | 'frontier_archeology'
  | 'frontier_archeology_coordinator';

export type RoleGroup = 'core' | 'more' | 'archeology';

export interface RoleDef {
  key: RoleKey;
  label: string;
  /** One line: what this role powers, in pipeline vocabulary. */
  powers: string;
  group: RoleGroup;
  testSlot: Exclude<TestSlot, 'embedding'>;
  /** The role an unset value falls back to. */
  inheritsFrom?: RoleKey;
  /** Persisted inherit flag, for roles whose fallback is an explicit flag. */
  inheritFlag?: 'inherit_from_large' | 'inherit_from_worker';
  /** Advisory minimum context window, in tokens. */
  minContext?: number;
}

export const ROLES: readonly RoleDef[] = [
  {
    key: 'small_model',
    label: 'Fast & parsing',
    powers: 'Cataloguing, inferred edges, search intent',
    group: 'core',
    testSlot: 'small',
  },
  {
    key: 'large_model',
    label: 'Deep reasoning',
    powers: 'Enrichment, clustering, Atlas, audit',
    group: 'core',
    testSlot: 'large',
    inheritsFrom: 'small_model',
  },
  {
    key: 'code_model',
    label: 'Code',
    powers: 'Cross-file relationship inference',
    group: 'more',
    testSlot: 'code',
    inheritsFrom: 'small_model',
  },
  {
    key: 'coordinator_model',
    label: 'Swarm coordinator',
    powers: 'Plans clusters and merges results during deep enrichment',
    group: 'more',
    testSlot: 'coordinator',
    inheritsFrom: 'large_model',
    inheritFlag: 'inherit_from_large',
  },
  {
    key: 'frontier_archeology_model',
    label: 'Subsystem archeologist',
    powers: 'Reads one whole subsystem per call',
    group: 'archeology',
    testSlot: 'frontier_archeology',
    minContext: 200_000,
  },
  {
    key: 'frontier_archeology_coordinator_model',
    label: 'Archeology coordinator',
    powers: 'Cross-subsystem protocols and the red-team check',
    group: 'archeology',
    testSlot: 'frontier_archeology_coordinator',
    inheritsFrom: 'frontier_archeology_model',
    inheritFlag: 'inherit_from_worker',
    minContext: 200_000,
  },
] as const;

export function roleDef(key: RoleKey): RoleDef {
  const def = ROLES.find((r) => r.key === key);
  if (!def) throw new Error(`Unknown role: ${key}`);
  return def;
}

// ── Choices ──────────────────────────────────────────────────────

export type RoleChoice =
  | { kind: 'inherit' }
  | { kind: 'model'; endpointId: string; model: string }
  | { kind: 'unset' };

type SlotWithFlags = LLMSlotConfig & { inherit_from_large?: boolean; inherit_from_worker?: boolean };

function slotOf(config: LLMConfig, key: RoleKey): SlotWithFlags | undefined {
  return config[key] as SlotWithFlags | undefined;
}

function hasAssignment(slot: SlotWithFlags | undefined): slot is SlotWithFlags & { endpoint_id: string; model: string } {
  return !!slot?.endpoint_id && !!slot?.model;
}

/** What the role's picker currently shows. */
export function getRoleChoice(config: LLMConfig, def: RoleDef): RoleChoice {
  const slot = slotOf(config, def.key);
  if (def.inheritFlag) {
    // Mirrors the backend: inherit when the flag is unset/true OR the slot
    // has no complete assignment of its own.
    if (slot?.[def.inheritFlag] !== false || !hasAssignment(slot)) return { kind: 'inherit' };
    return { kind: 'model', endpointId: slot.endpoint_id, model: slot.model };
  }
  if (hasAssignment(slot)) return { kind: 'model', endpointId: slot.endpoint_id, model: slot.model };
  return def.inheritsFrom ? { kind: 'inherit' } : { kind: 'unset' };
}

/** Writes a picker choice back to the slot and returns the next config. */
export function applyRoleChoice(config: LLMConfig, def: RoleDef, choice: RoleChoice): LLMConfig {
  const prev: SlotWithFlags = slotOf(config, def.key) ?? { enabled: false };
  let next: SlotWithFlags;
  if (choice.kind === 'model') {
    next = { ...prev, endpoint_id: choice.endpointId, model: choice.model, enabled: true };
    if (def.inheritFlag) next[def.inheritFlag] = false;
  } else if (choice.kind === 'inherit' && def.inheritFlag) {
    // Keep the old endpoint/model: switching back to a model is one click and
    // the backend ignores them while the flag is set.
    next = { ...prev, [def.inheritFlag]: true };
  } else {
    // large/code fall back to small by having no assignment; required roles
    // are simply cleared.
    next = { ...prev, endpoint_id: undefined, model: undefined, enabled: false };
  }
  return { ...config, [def.key]: next } as LLMConfig;
}

export interface ResolvedRole {
  endpointId: string;
  model: string;
  /** Set when the value comes from another role. */
  via?: RoleKey;
}

/** The endpoint/model a role actually runs on, following the fallback chain. */
export function resolveRole(config: LLMConfig, key: RoleKey, depth = 0): ResolvedRole | null {
  if (depth > ROLES.length) return null;
  const def = roleDef(key);
  const choice = getRoleChoice(config, def);
  if (choice.kind === 'model') return { endpointId: choice.endpointId, model: choice.model };
  if (choice.kind === 'inherit' && def.inheritsFrom) {
    const parent = resolveRole(config, def.inheritsFrom, depth + 1);
    return parent ? { ...parent, via: parent.via ?? def.inheritsFrom } : null;
  }
  return null;
}

/** True when the user has given this role its own model (not inherited). */
export function isOverridden(config: LLMConfig, key: RoleKey): boolean {
  return getRoleChoice(config, roleDef(key)).kind === 'model';
}

// ── Picker value encoding ───────────────────────────────────────

export const INHERIT_VALUE = 'inherit';
export const BUILTIN_VALUE = 'builtin';
const SEP = '::';

export function encodeModelValue(endpointId: string, model: string): string {
  return `m:${endpointId}${SEP}${model}`;
}

export function decodeModelValue(value: string): { endpointId: string; model: string } | null {
  if (!value.startsWith('m:')) return null;
  const rest = value.slice(2);
  const i = rest.indexOf(SEP);
  if (i < 0) return null;
  return { endpointId: rest.slice(0, i), model: rest.slice(i + SEP.length) };
}

export function choiceToValue(choice: RoleChoice): string {
  if (choice.kind === 'model') return encodeModelValue(choice.endpointId, choice.model);
  if (choice.kind === 'inherit') return INHERIT_VALUE;
  return '';
}

export function valueToChoice(value: string): RoleChoice {
  if (value === INHERIT_VALUE) return { kind: 'inherit' };
  const m = decodeModelValue(value);
  return m ? { kind: 'model', ...m } : { kind: 'unset' };
}

// ── Model matching ──────────────────────────────────────────────

const stripLatest = (s: string) => s.replace(/:latest$/, '');

export function sameModel(a: string, b: string): boolean {
  return a === b || stripLatest(a) === stripLatest(b);
}

/** Ollama Cloud models are served through a local Ollama, so the endpoint
 *  alone doesn't say whether a call leaves the machine. */
export function isCloudModelName(model: string): boolean {
  return /[:-]cloud$/.test(model);
}

export function isCloudEndpoint(ep: SavedEndpoint | undefined): boolean {
  if (!ep) return false;
  if (ep.provider === 'ollama' || ep.provider === 'lm-studio') {
    try {
      const host = new URL(ep.url).hostname.toLowerCase();
      return host === 'ollama.com' || host.endsWith('.ollama.com');
    } catch {
      return false;
    }
  }
  return true;
}

/** Whether calls for this endpoint+model leave the machine. */
export function runsInCloud(ep: SavedEndpoint | undefined, model: string | undefined): boolean {
  return isCloudEndpoint(ep) || (!!model && isCloudModelName(model));
}

// ── Status ──────────────────────────────────────────────────────

export type RoleStatusKind = 'ready' | 'available' | 'checking' | 'missing' | 'error' | 'unknown' | 'unset' | 'inherit';

export interface RoleStatus {
  kind: RoleStatusKind;
  label: string;
  /** Longer explanation for a failure, shown inline under the row. */
  detail?: string;
}

export interface StatusInputs {
  endpoints: SavedEndpoint[];
  availableModels: Record<string, string[]>;
  loadingModels: Record<string, boolean>;
  testResults: Record<string, EndpointTestResult>;
  testingSlot?: string | null;
}

export function roleStatus(config: LLMConfig, def: RoleDef, inputs: StatusInputs): RoleStatus {
  const choice = getRoleChoice(config, def);
  if (choice.kind === 'unset') return { kind: 'unset', label: 'Not set' };
  if (choice.kind === 'inherit') return { kind: 'inherit', label: 'Inherited' };
  return assignmentStatus(choice.endpointId, choice.model, def.testSlot, inputs);
}

export function assignmentStatus(
  endpointId: string,
  model: string,
  testSlot: TestSlot,
  inputs: StatusInputs,
): RoleStatus {
  const ep = inputs.endpoints.find((e) => e.id === endpointId);
  if (!ep) {
    return { kind: 'error', label: 'Provider removed', detail: 'The provider this model was on no longer exists. Pick another model.' };
  }
  if (inputs.testingSlot === testSlot) return { kind: 'checking', label: 'Checking…' };
  const test = inputs.testResults[testSlot];
  if (test) {
    if (test.success) return { kind: 'ready', label: 'Ready' };
    if (test.model_status === 'not_found') {
      return { kind: 'missing', label: 'Not on provider', detail: test.message };
    }
    if (test.model_status === 'loading') return { kind: 'checking', label: 'Loading…', detail: test.message };
    return { kind: 'error', label: 'Check failed', detail: test.message };
  }
  const listed = inputs.availableModels[endpointId];
  if (listed && listed.length > 0) {
    return listed.some((m) => sameModel(m, model))
      ? { kind: 'available', label: 'Available' }
      : { kind: 'missing', label: 'Not on provider', detail: `${model} isn't listed on ${ep.name}.` };
  }
  if (inputs.loadingModels[endpointId]) return { kind: 'checking', label: 'Checking…' };
  return { kind: 'unknown', label: 'Not checked' };
}
