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
import type { PipelineGroupRuns, PipelineLastRuns } from '../../types';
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
 * downstream stages either). RECOVERING is omitted — nothing fires
 * CRASH_DETECTED.
 */
export const POSITIONAL_PHASES: ReadonlySet<string> = new Set([
  'queued', 'running', 'pausing', 'paused', 'cancelling',
]);

/**
 * S1 ACTIVE_STATES — the phases that make /pipeline/status any_running
 * true. PAUSED is not active.
 */
export const ACTIVE_PHASES: ReadonlySet<string> = new Set([
  'queued', 'running', 'pausing', 'cancelling', 'recovering',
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
 * views, A6 solo runs, settled or recovering runs). The panel's rebuild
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
