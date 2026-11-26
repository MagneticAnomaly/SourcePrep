/**
 * Phase 145 v2 (M1) — the single pipeline row resolver.
 *
 * Every row's state and stats line goes through resolveStageState. It
 * consults, in order: the state machine's terminal verdict for the stage
 * (store S1, or the journal S10 when no live run exists), the live run's
 * positional facts, then the row's cold-state value from its
 * compute*State function. Contract: §7.1 of
 * docs/Phase145_Pipeline-UI-Reliability/REFERENCE_canonical-pipeline-behavior.md.
 *
 * Replaces i3SafeStageState + promoteForRebuild. Pure — no React — so the
 * whole contract is pinned by __tests__/stageResolver.test.ts.
 */

// StageState lives in GraphEnrichmentPipeline.tsx; a type-only import
// avoids a runtime cycle (same pattern as freezeGreen.ts).
import type { StageState } from './GraphEnrichmentPipeline';
import type { ArcheologyStatus, BarrierStatus, PipelineGroupRuns, PipelineLastRuns } from '../../types';
import { groupForStage, normalizeFastStage, stagePositionInGroup } from './freezeGreen';

/** S1 stage_results values (REFERENCE §1.1), after normalization. */
export type StageVerdict = 'completed' | 'skipped' | 'failed' | 'user_stopped' | 'restored_from_backup';

export type GroupKey = 'fast_sync' | 'deep_enrichment' | 'finalize';

export interface GroupRunView {
  /** S1 phase. Absent for journal views, solo finalize-stage runs (A6) and when nothing is known. */
  phase?: string;
  /** S1 current_stage by NAME, against the static group order — run indexes are per run (EVIDENCE E14). */
  currentStage?: string;
  stageResults?: Record<string, string>;
  /** 'live' = in-memory S1 (positional rules apply when phase is set); 'journal' = last finished run (verdicts only). */
  source?: 'live' | 'journal';
}

export type GroupRunViews = Record<GroupKey, GroupRunView>;

export interface ResolveContext {
  group: GroupRunView;
  isRebuilding: boolean;
  /** From /pipeline/status zero_output_stages: verdict completed, artifact empty, empty is a defect. */
  zeroOutput: boolean;
}

export interface LegacyGroupProps {
  phase?: string;
  currentStage?: string;
}

const RUNNING: ReadonlySet<StageState> = new Set<StageState>(['running', 'rerunning', 'rebuilding']);
const PENDING: ReadonlySet<StageState> = new Set<StageState>(['queued', 'waiting']);
const COMPLETE: ReadonlySet<StageState> = new Set<StageState>(['complete', 'stale', 'warning']);

/**
 * Phases in which a live run's current_stage anchors positional rules:
 * S1 ACTIVE_STATES plus PAUSED (a paused run has not reached its
 * downstream stages either).
 */
export const POSITIONAL_PHASES: ReadonlySet<string> = new Set([
  'queued', 'running', 'pausing', 'paused', 'cancelling',
]);

/**
 * S1 ACTIVE_STATES — the phases that make /pipeline/status any_running
 * true. PAUSED is not active.
 */
export const ACTIVE_PHASES: ReadonlySet<string> = new Set([
  'queued', 'running', 'pausing', 'cancelling',
]);

export function normalizeVerdict(raw: string | undefined): StageVerdict | undefined {
  if (!raw) return undefined;
  // Only "failed" ever carried a detail suffix (pre-M1 daemons).
  if (raw === 'failed' || raw.startsWith('failed:')) return 'failed';
  if (
    raw === 'completed' ||
    raw === 'skipped' ||
    raw === 'user_stopped' ||
    raw === 'restored_from_backup'
  ) {
    return raw;
  }
  return undefined;
}

export function groupKeyForStage(stageId: string): GroupKey | null {
  const g = groupForStage(stageId);
  if (g === 'fast') return 'fast_sync';
  if (g === 'deep') return 'deep_enrichment';
  if (g === 'finalize') return 'finalize';
  return null;
}

export function hasTerminalVerdict(stageId: string, views: GroupRunViews): boolean {
  const key = groupKeyForStage(stageId);
  if (!key) return false;
  return normalizeVerdict(views[key].stageResults?.[stageId]) !== undefined;
}

/**
 * The stage a group's positional rules anchor on: the live run's current
 * stage while its phase is in POSITIONAL_PHASES, else undefined (journal
 * views, A6 solo runs, settled runs). The panel's rebuild
 * freeze-green guard anchors on this same value, so it cannot repaint a
 * row these rules left not_built. Phase 145 M1 (A7): a paused or
 * cancelling run has no legacy current-stage prop to anchor on.
 */
export function positionalAnchor(group: GroupRunView): string | undefined {
  if (group.source !== 'live' || !group.phase || !POSITIONAL_PHASES.has(group.phase)) {
    return undefined;
  }
  return group.currentStage;
}

/**
 * The stage a live PAUSED run is paused at, by name, else undefined.
 * Phase 145 M1 (review): the panel paints this row paused even when its
 * cold state is complete. An incremental run's paused stage usually still
 * holds the prior run's data (catalogue coverage, knowledge chunks), and
 * excluding complete rows there left the group with no paused row at all.
 */
export function livePausedStage(group: GroupRunView): string | undefined {
  if (group.phase !== 'paused') return undefined;
  return normalizeFastStage(positionalAnchor(group));
}

export function groupRunViewsFrom(
  live: PipelineGroupRuns | undefined,
  lastRuns: PipelineLastRuns | undefined,
  legacy: Record<GroupKey, LegacyGroupProps>,
): GroupRunViews {
  // Phase 145 M1 (A4): the backend nulls last_runs while any group runs,
  // but live runs arrive by SSE and last_runs only by poll. Until the next
  // poll, a run that just started would pair with the previous poll's
  // journal verdicts (a forced Fast rebuild painting old finalize verdicts
  // over stores it is emptying), so the client applies the same rule.
  const anyActive = Object.values(live ?? {}).some((r) => r != null && ACTIVE_PHASES.has(r.phase));
  const one = (key: GroupKey): GroupRunView => {
    const run = live?.[key];
    if (run) {
      const stageResults = run.stage_results ?? {};
      // Phase 145 M1 (A6, S6): status() surfaces a solo finalize-stage run
      // (run_single_stage, keyed by its stage id) through the finalize slot.
      // Its current stage anchors nothing about the other finalize rows, so
      // it contributes verdicts only; those rows resolve from cold state.
      if (run.group !== key) return { stageResults, source: 'live' };
      return {
        phase: run.phase,
        currentStage: run.current_stage ?? undefined,
        stageResults,
        source: 'live',
      };
    }
    const last = anyActive ? undefined : lastRuns?.[key];
    if (last) return { stageResults: last.stage_results ?? {}, source: 'journal' };
    if (live === undefined) {
      // Callers that predate pipelineGroups (Storybook, older tests) pass
      // only phase + current stage. A current stage implies an active run.
      const { phase, currentStage } = legacy[key];
      if (phase || currentStage) {
        return { phase: phase ?? 'running', currentStage, source: 'live' };
      }
    }
    return {};
  };
  return {
    fast_sync: one('fast_sync'),
    deep_enrichment: one('deep_enrichment'),
    finalize: one('finalize'),
  };
}

function verdictState(verdict: StageVerdict, cold: StageState, zeroOutput: boolean): StageState {
  switch (verdict) {
    case 'failed':
      return 'error';
    case 'completed':
    case 'restored_from_backup':
      if (zeroOutput) return 'warning';
      // Quality signals from cold state survive a completed verdict:
      // low confidence ('warning') and partial coverage ('stale').
      return cold === 'warning' || cold === 'stale' ? cold : 'complete';
    case 'skipped':
      return RUNNING.has(cold) || PENDING.has(cold) ? 'complete' : cold;
    case 'user_stopped':
      return RUNNING.has(cold) || PENDING.has(cold) ? 'idle' : cold;
  }
}

function baseResolve(cold: StageState, stageId: string, ctx: ResolveContext): StageState {
  const { group } = ctx;

  // 1. A terminal verdict for this stage wins (live S1 or journal S10).
  const verdict = normalizeVerdict(group.stageResults?.[stageId]);
  if (verdict) return verdictState(verdict, cold, ctx.zeroOutput);

  // 2. Positional rules — live runs only, never journal data.
  if (group.source !== 'live' || !group.phase) return cold;
  // §9.3 #28/#29: a completed group has finished every stage.
  if (group.phase === 'completed') return 'complete';
  const anchor = positionalAnchor(group);
  if (!anchor) return cold;

  const stageGroup = groupForStage(stageId);
  const current = stageGroup === 'fast' ? normalizeFastStage(anchor) : anchor;
  if (!current || stageGroup === null || groupForStage(current) !== stageGroup) return cold;
  const pos = stagePositionInGroup(stageId);
  const cur = stagePositionInGroup(current);
  if (pos < 0 || cur < 0) return cold;

  if (pos === cur) return group.phase === 'queued' ? 'queued' : cold;
  // Downstream of the current stage: not reached in this run (I3, I1).
  if (pos > cur) return COMPLETE.has(cold) || RUNNING.has(cold) ? 'not_built' : cold;
  // Upstream: finished in this run, so it cannot still be running (§2r).
  return RUNNING.has(cold) ? 'complete' : cold;
}

export function resolveStageState(cold: StageState, stageId: string, ctx: ResolveContext): StageState {
  const s = baseResolve(cold, stageId, ctx);
  return ctx.isRebuilding && (s === 'running' || s === 'queued') ? 'rebuilding' : s;
}

// ── Phase 150 single-source headline selector ──────────────────────────────────

export type PipelineHeadlineState =
  | 'idle'
  | 'queued'
  | 'running'
  | 'rebuilding'
  | 'pausing'
  | 'paused'
  | 'cancelling'
  | 'completed'
  | 'warning'
  | 'failed'
  | 'stalled';

export interface PipelineIncidentAnchor {
  kind: 'stage' | 'barrier' | 'rollback' | 'archeology';
  group?: GroupKey;
  stageId?: string;
  runId?: string;
}

export interface PipelineHeadline {
  state: PipelineHeadlineState;
  label: string;
  detail?: string;
  group?: GroupKey;
  stageId?: string;
  /** 1-based position within the 5-stage group when a stage is active/paused. */
  stageIndex?: number;
  /** Canonical group size (5 stages per group). */
  totalStages?: number;
  isAlert: boolean;
  incidentAnchor?: PipelineIncidentAnchor;
}

export interface PipelineHeadlineInput {
  live?: PipelineGroupRuns;
  lastRuns?: PipelineLastRuns;
  legacy?: Record<GroupKey, LegacyGroupProps>;
  views?: GroupRunViews;
  barrier?: BarrierStatus;
  archeology?: ArcheologyStatus;
  zeroOutputStages?: string[];
  waitSeconds?: number | null;
  /** Barrier age in seconds considered STALLED (default 3600 = 60m, matching BarrierIndicator). */
  stalledThresholdSeconds?: number;
}

const GROUP_ORDER: readonly GroupKey[] = ['fast_sync', 'deep_enrichment', 'finalize'];

const GROUP_DISPLAY_LABELS: Record<GroupKey, string> = {
  fast_sync: 'Fast Sync',
  deep_enrichment: 'Deep Enrichment',
  finalize: 'Finalize',
};

const STAGE_DISPLAY_LABELS: Record<string, string> = {
  structural: 'Structural Graph',
  inferred_edges: 'Edge Discovery',
  catalogue: 'Fast Catalogue',
  validation: 'Relationship Validation',
  knowledge: 'Knowledge Embedding',
  enrichment: 'Deep Reasoning',
  group_reasoning: 'Group Reasoning',
  clustering: 'Module Synthesis',
  deepening: 'Continuous Deepening',
  deep_knowledge: 'Deep Knowledge Embedding',
  atlas: 'Atlas Building',
  rules: 'Rules Generation',
  concepts: 'Concept Seeding',
  audit: 'Structural Audit',
  antibodies: 'Immune System',
};

const EMPTY_LEGACY: Record<GroupKey, LegacyGroupProps> = {
  fast_sync: {},
  deep_enrichment: {},
  finalize: {},
};

const CANONICAL_GROUP_STAGES = 5;
const DEFAULT_STALLED_THRESHOLD_SECONDS = 3600;

function formatWaitDuration(seconds: number | null | undefined): string | undefined {
  if (seconds == null || seconds <= 0) return undefined;
  if (seconds < 60) return `waiting ${Math.round(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const secs = Math.round(seconds % 60);
  if (mins < 60) return secs > 0 ? `waiting ${mins}m ${secs}s` : `waiting ${mins}m`;
  const hrs = Math.floor(mins / 60);
  return `waiting ${hrs}h ${mins % 60}m`;
}

function stageLabelFor(stageId: string | undefined): string | undefined {
  if (!stageId) return undefined;
  const normalized = normalizeFastStage(stageId) ?? stageId;
  return STAGE_DISPLAY_LABELS[normalized] ?? normalized;
}

function stageOneBasedIndex(stageId: string | undefined, fallbackZeroIndex?: number): number | undefined {
  if (stageId) {
    const normalized = normalizeFastStage(stageId) ?? stageId;
    const pos = stagePositionInGroup(normalized);
    if (pos >= 0) return pos + 1;
  }
  if (typeof fallbackZeroIndex === 'number' && fallbackZeroIndex >= 0) {
    return Math.min(CANONICAL_GROUP_STAGES, fallbackZeroIndex + 1);
  }
  return undefined;
}

function findFailedStage(stageResults?: Record<string, string>): string | undefined {
  if (!stageResults) return undefined;
  for (const [id, raw] of Object.entries(stageResults)) {
    if (normalizeVerdict(raw) === 'failed') return normalizeFastStage(id) ?? id;
  }
  return undefined;
}

/**
 * Single deterministic pipeline headline derived over `groupRunViewsFrom` +
 * `stageResolver.ts` rules. Shared across Sidebar project dots, ProjectHeader,
 * OverviewCanvas, RightAuxPane, and Compact so no two surfaces can disagree on
 * whether the pipeline is running, queued, paused, rebuilding, stalled, or failed.
 */
export function pipelineHeadline(input: PipelineHeadlineInput): PipelineHeadline {
  const stalledThreshold = input.stalledThresholdSeconds ?? DEFAULT_STALLED_THRESHOLD_SECONDS;

  // 1. Stalled barrier wins over everything (Phase 145 watchdog / >60m barrier).
  if (
    input.barrier?.active &&
    (input.barrier.reason === 'watchdog_heartbeat_stale' ||
      (input.barrier.age_seconds ?? 0) >= stalledThreshold)
  ) {
    const isHeartbeat = input.barrier.reason === 'watchdog_heartbeat_stale';
    const mins = Math.round((input.barrier.age_seconds ?? 0) / 60);
    return {
      state: 'stalled',
      label: 'Stalled',
      detail: isHeartbeat
        ? 'Pipeline heartbeat stalled'
        : `Barrier active for ${mins}m`,
      isAlert: true,
      incidentAnchor: { kind: 'barrier' },
    };
  }

  // 2. Archeology waves branch (separate build path, not one of the 15 stages).
  if (input.archeology?.enabled) {
    const clusters = input.archeology.clusters ?? [];
    const total = input.archeology.cluster_count || clusters.length;
    const failedCluster = clusters.find((c) => c.state === 'failed');
    if (failedCluster) {
      return {
        state: 'failed',
        label: 'Archeology failed',
        detail: failedCluster.name,
        isAlert: true,
        incidentAnchor: { kind: 'archeology' },
      };
    }
    const done = clusters.filter((c) => c.state === 'complete' || c.state === 'completed').length;
    if (!input.archeology.snapshot_complete && total > 0) {
      return {
        state: 'running',
        label: `Archeology ${done}/${total}`,
        detail: 'Reverse-engineering waves',
        isAlert: false,
      };
    }
    if (input.archeology.stale) {
      return {
        state: 'warning',
        label: 'Archeology stale',
        detail: 'Files changed since snapshot',
        isAlert: false,
      };
    }
    if (input.archeology.snapshot_complete) {
      return {
        state: 'completed',
        label: 'Archeology frozen',
        detail: total > 0 ? `${total} clusters` : undefined,
        isAlert: false,
      };
    }
  }

  const views = input.views ?? groupRunViewsFrom(input.live, input.lastRuns, input.legacy ?? EMPTY_LEGACY);
  const isRebuilding = Boolean(input.barrier?.active && input.barrier.reason === 'rebuild');

  // 3a. Live group failure.
  for (const key of GROUP_ORDER) {
    const view = views[key];
    if (view.source !== 'live') continue;
    const failedStage = findFailedStage(view.stageResults);
    if (view.phase === 'failed' || failedStage) {
      const liveRun = input.live?.[key];
      return {
        state: 'failed',
        label: `${GROUP_DISPLAY_LABELS[key]} failed`,
        detail: stageLabelFor(failedStage) ?? liveRun?.error ?? undefined,
        group: key,
        stageId: failedStage,
        totalStages: CANONICAL_GROUP_STAGES,
        isAlert: true,
        incidentAnchor: { kind: 'stage', group: key, stageId: failedStage },
      };
    }
  }

  // 3b. Active live group (running / pausing / cancelling).
  for (const key of GROUP_ORDER) {
    const view = views[key];
    if (view.source !== 'live' || !view.phase) continue;
    if (view.phase === 'running' || view.phase === 'pausing' || view.phase === 'cancelling') {
      const liveRun = input.live?.[key];
      const stageId = normalizeFastStage(view.currentStage) ?? view.currentStage;
      const totalStages = liveRun?.total_stages && liveRun.total_stages > 0
        ? liveRun.total_stages
        : CANONICAL_GROUP_STAGES;
      const stageIndex = stageOneBasedIndex(stageId, liveRun?.current_stage_index);
      const effectiveState: PipelineHeadlineState =
        isRebuilding && view.phase === 'running' ? 'rebuilding' : view.phase;
      const prefix =
        effectiveState === 'rebuilding'
          ? 'Rebuilding'
          : effectiveState === 'pausing'
            ? 'Pausing'
            : effectiveState === 'cancelling'
              ? 'Stopping'
              : GROUP_DISPLAY_LABELS[key];
      const suffix = stageIndex != null ? ` ${stageIndex}/${totalStages}` : '';
      return {
        state: effectiveState,
        label: `${prefix}${suffix}`,
        detail: stageLabelFor(stageId),
        group: key,
        stageId,
        stageIndex,
        totalStages,
        isAlert: false,
        incidentAnchor: isRebuilding
          ? { kind: 'rollback', group: key, stageId }
          : undefined,
      };
    }
  }

  // 3c. Queued live group (uses wait_seconds, never fabricated queue positions).
  for (const key of GROUP_ORDER) {
    const view = views[key];
    if (view.source !== 'live' || view.phase !== 'queued') continue;
    const waitText = formatWaitDuration(input.waitSeconds);
    return {
      state: isRebuilding ? 'rebuilding' : 'queued',
      label: isRebuilding ? 'Rebuilding · Queued' : `${GROUP_DISPLAY_LABELS[key]} queued`,
      detail: waitText ?? stageLabelFor(view.currentStage),
      group: key,
      stageId: normalizeFastStage(view.currentStage) ?? view.currentStage,
      totalStages: CANONICAL_GROUP_STAGES,
      isAlert: false,
    };
  }

  // 3d. Paused live group.
  for (const key of GROUP_ORDER) {
    const view = views[key];
    if (view.source !== 'live' || view.phase !== 'paused') continue;
    const pausedStage = livePausedStage(view);
    const liveRun = input.live?.[key];
    const totalStages = liveRun?.total_stages && liveRun.total_stages > 0
      ? liveRun.total_stages
      : CANONICAL_GROUP_STAGES;
    const stageIndex = stageOneBasedIndex(pausedStage, liveRun?.current_stage_index);
    return {
      state: 'paused',
      label: `Paused · ${GROUP_DISPLAY_LABELS[key]}`,
      detail: stageLabelFor(pausedStage),
      group: key,
      stageId: pausedStage,
      stageIndex,
      totalStages,
      isAlert: false,
    };
  }

  // 4. Settled / journal failure verdicts.
  for (const key of GROUP_ORDER) {
    const view = views[key];
    const failedStage = findFailedStage(view.stageResults);
    if (failedStage) {
      return {
        state: 'failed',
        label: `${GROUP_DISPLAY_LABELS[key]} failed`,
        detail: stageLabelFor(failedStage),
        group: key,
        stageId: failedStage,
        totalStages: CANONICAL_GROUP_STAGES,
        isAlert: true,
        incidentAnchor: { kind: 'stage', group: key, stageId: failedStage },
      };
    }
  }

  // 5. Zero-output stage warning.
  const zeroStages = input.zeroOutputStages ?? [];
  if (zeroStages.length > 0) {
    const first = normalizeFastStage(zeroStages[0]) ?? zeroStages[0];
    const grp = groupKeyForStage(first) ?? undefined;
    return {
      state: 'warning',
      label: 'Stage warning',
      detail: `${stageLabelFor(first) ?? first} produced empty output`,
      group: grp,
      stageId: first,
      totalStages: CANONICAL_GROUP_STAGES,
      isAlert: true,
      incidentAnchor: { kind: 'stage', group: grp, stageId: first },
    };
  }

  // 6. Settled completed vs never-run idle.
  const hasAnyCompleted = GROUP_ORDER.some((key) => {
    const view = views[key];
    if (view.phase === 'completed') return true;
    return Object.values(view.stageResults ?? {}).some((raw) => {
      const v = normalizeVerdict(raw);
      return v === 'completed' || v === 'restored_from_backup';
    });
  });

  if (hasAnyCompleted) {
    return {
      state: 'completed',
      label: 'Idle',
      isAlert: false,
    };
  }

  return {
    state: 'idle',
    label: 'Idle',
    isAlert: false,
  };
}
