/**
 * Phase 145 v2 (M1) — contract for the single row resolver.
 *
 * Ports every i3SafeStageState case (deleted in Task 6) and adds the S1
 * verdict, journal, zero-output and §2r cases. REFERENCE §7.1 is the
 * spec; EVIDENCE_2026-10-06 E-numbers justify each rule.
 */
import { describe, it, expect } from 'vitest';
import {
  groupKeyForStage,
  groupRunViewsFrom,
  hasTerminalVerdict,
  livePausedStage,
  normalizeVerdict,
  pipelineHeadline,
  positionalAnchor,
  resolveStageState,
  type GroupRunView,
  type ResolveContext,
} from '../stageResolver';
import type { StageState } from '../GraphEnrichmentPipeline';
import type { PipelineGroupRun, PipelineLastRun } from '../../../types';

const live = (
  phase: string,
  currentStage?: string,
  stageResults: Record<string, string> = {},
): GroupRunView => ({ phase, currentStage, stageResults, source: 'live' });

const journal = (stageResults: Record<string, string>): GroupRunView => ({
  stageResults,
  source: 'journal',
});

const r = (
  cold: StageState,
  stageId: string,
  group: GroupRunView,
  opts: Partial<Omit<ResolveContext, 'group'>> = {},
): StageState =>
  resolveStageState(cold, stageId, { group, isRebuilding: false, zeroOutput: false, ...opts });

const run = (
  group: string,
  phase: PipelineGroupRun['phase'],
  currentStage: string | null,
  stageResults: Record<string, string>,
): PipelineGroupRun => ({
  project_id: 'p',
  group,
  phase,
  current_stage: currentStage,
  current_stage_index: 0,
  total_stages: 5,
  started_at: null,
  finished_at: null,
  error: null,
  stage_results: stageResults,
});

const noLegacy = {
  fast_sync: {},
  deep_enrichment: {},
  finalize: {},
};

describe('normalizeVerdict', () => {
  it('maps the S1 vocabulary and the "failed: <detail>" prefix', () => {
    expect(normalizeVerdict('completed')).toBe('completed');
    expect(normalizeVerdict('skipped')).toBe('skipped');
    expect(normalizeVerdict('failed')).toBe('failed');
    expect(normalizeVerdict('failed: Dispatch paused on soft-hold (project=x)')).toBe('failed');
    expect(normalizeVerdict('user_stopped')).toBe('user_stopped');
    expect(normalizeVerdict('restored_from_backup')).toBe('restored_from_backup');
  });

  it('has no opinion on absent or unknown values', () => {
    expect(normalizeVerdict(undefined)).toBeUndefined();
    expect(normalizeVerdict('')).toBeUndefined();
    expect(normalizeVerdict('mystery')).toBeUndefined();
    // Only "failed" carries a detail suffix; recovery.py writes the exact value.
    expect(normalizeVerdict('restored_from_backup_v2')).toBeUndefined();
    expect(normalizeVerdict('restored_from_backup: x')).toBeUndefined();
  });
});

describe('step 1 — terminal verdicts win', () => {
  it('failed (plain or prefixed) renders error whatever the cold state', () => {
    expect(r('complete', 'rules', live('failed', undefined, { rules: 'failed' }))).toBe('error');
    expect(r('not_built', 'rules', live('failed', undefined, { rules: 'failed: boom' }))).toBe('error');
  });

  it('completed renders complete over a lagging cold state (not_built, disabled, error) (§2n, §9.3 #30)', () => {
    // Upstream stage finished this run but its cold derivation lags (positional rules alone would keep not_built).
    expect(r('not_built', 'atlas', live('running', 'concepts', { atlas: 'completed' }))).toBe('complete');
    expect(r('disabled', 'clustering', live('completed', undefined, { clustering: 'completed' }))).toBe('complete');
    expect(r('error', 'atlas', live('running', 'concepts', { atlas: 'completed' }))).toBe('complete');
  });

  it('completed + zeroOutput renders warning (§2l Thread A)', () => {
    expect(r('not_built', 'enrichment', live('completed', undefined, { enrichment: 'completed' }), { zeroOutput: true })).toBe('warning');
  });

  it('completed keeps cold quality signals (low confidence, partial coverage)', () => {
    expect(r('warning', 'enrichment', live('completed', undefined, { enrichment: 'completed' }))).toBe('warning');
    expect(r('stale', 'catalogue', live('completed', undefined, { catalogue: 'completed' }))).toBe('stale');
  });

  it('restored_from_backup behaves like completed, zeroOutput included', () => {
    const g = live('running', 'deepening', { clustering: 'restored_from_backup' });
    expect(r('not_built', 'clustering', g)).toBe('complete');
    // _zero_output_stages flags restored stages as well as completed ones.
    expect(r('not_built', 'clustering', g, { zeroOutput: true })).toBe('warning');
  });

  it('skipped ends any running/pending cold state, else keeps cold (§2a)', () => {
    const g = live('running', 'validation', { catalogue: 'skipped' });
    expect(r('running', 'catalogue', g)).toBe('complete');
    expect(r('queued', 'catalogue', g)).toBe('complete');
    expect(r('not_built', 'catalogue', g)).toBe('not_built');
    expect(r('disabled', 'catalogue', g)).toBe('disabled');
  });

  it('user_stopped (a cancel, EVIDENCE E10) shows idle instead of activity, else cold', () => {
    const g = live('cancelled', undefined, { enrichment: 'user_stopped' });
    expect(r('running', 'enrichment', g)).toBe('idle');
    expect(r('queued', 'enrichment', g)).toBe('idle');
    expect(r('complete', 'enrichment', g)).toBe('complete');
  });

  it('journal verdicts apply after a restart (EVIDENCE E8)', () => {
    expect(r('not_built', 'antibodies', journal({ antibodies: 'completed' }))).toBe('complete');
    expect(r('complete', 'rules', journal({ rules: 'failed' }))).toBe('error');
  });

  it('an unknown verdict value falls through to positional/cold rules', () => {
    expect(r('complete', 'rules', live('running', 'atlas', { rules: 'mystery' }))).toBe('not_built');
  });
});

describe('step 2 — positional rules (live runs only)', () => {
  // Ported from freezeGreen.test.ts › i3SafeStageState — I3 contract.
  it('overrides downstream complete → not_built when group is active', () => {
    for (const stageId of ['rules', 'concepts', 'audit', 'antibodies']) {
      expect(r('complete', stageId, live('running', 'atlas'))).toBe('not_built');
    }
  });

  it('overrides downstream stale and warning the same as complete', () => {
    expect(r('stale', 'rules', live('running', 'atlas'))).toBe('not_built');
    expect(r('warning', 'rules', live('running', 'atlas'))).toBe('not_built');
  });

  it('preserves complete for stages at or before current_stage', () => {
    for (const stageId of ['atlas', 'rules', 'concepts']) {
      expect(r('complete', stageId, live('running', 'concepts'))).toBe('complete');
    }
  });

  it('returns cold when the live group has no current_stage', () => {
    expect(r('complete', 'rules', live('running'))).toBe('complete');
  });

  it('CHANGED (I1): downstream running → not_built; queued/not_built/error unchanged', () => {
    expect(r('running', 'rules', live('running', 'atlas'))).toBe('not_built');
    expect(r('queued', 'rules', live('running', 'atlas'))).toBe('queued');
    expect(r('not_built', 'rules', live('running', 'atlas'))).toBe('not_built');
    expect(r('error', 'rules', live('running', 'atlas'))).toBe('error');
  });

  it('fail-opens when stage id or current_stage is unknown', () => {
    expect(r('complete', 'mystery', live('running', 'atlas'))).toBe('complete');
    expect(r('complete', 'rules', live('running', 'mystery'))).toBe('complete');
  });

  it('normalizes the augment alias for fast_sync current_stage', () => {
    expect(r('complete', 'catalogue', live('running', 'augment'))).toBe('complete');
    expect(r('complete', 'validation', live('running', 'augment'))).toBe('not_built');
    expect(r('complete', 'knowledge', live('running', 'augment'))).toBe('not_built');
  });

  it('group isolation: a current stage from another group never anchors this row', () => {
    expect(r('complete', 'group_reasoning', live('running', 'inferred_edges'))).toBe('complete');
    // Downstream by position (4 > 1), so only the group check keeps it complete.
    expect(r('complete', 'deep_knowledge', live('running', 'inferred_edges'))).toBe('complete');
    // Older daemons ran atlas inside deep_enrichment.
    expect(r('complete', 'deep_knowledge', live('running', 'atlas'))).toBe('complete');
  });

  it('deep_enrichment downstream override — T4 baseline scenario', () => {
    const g = live('running', 'enrichment');
    expect(r('complete', 'enrichment', g)).toBe('complete');
    for (const s of ['group_reasoning', 'clustering', 'deepening', 'deep_knowledge']) {
      expect(r('complete', s, g)).toBe('not_built');
    }
  });

  it('§9.3 #28/#29: a completed group coerces rows with no verdict to complete', () => {
    expect(r('running', 'enrichment', live('completed'))).toBe('complete');
    expect(r('idle', 'group_reasoning', live('completed'))).toBe('complete');
    expect(r('not_built', 'clustering', live('completed'))).toBe('complete');
    expect(r('queued', 'deepening', live('completed'))).toBe('complete');
  });

  it('does NOT coerce when the group is cancelled or failed', () => {
    expect(r('running', 'enrichment', live('cancelled', 'enrichment'))).toBe('running');
    expect(r('not_built', 'clustering', live('failed', 'enrichment'))).toBe('not_built');
  });

  it('every positional phase applies the downstream rule (A7: paused too)', () => {
    expect(r('not_built', 'clustering', live('running', 'enrichment'))).toBe('not_built');
    expect(r('complete', 'clustering', live('paused', 'enrichment'))).toBe('not_built');
    expect(r('complete', 'audit', live('pausing', 'rules'))).toBe('not_built');
    expect(r('complete', 'audit', live('cancelling', 'rules'))).toBe('not_built');
    expect(r('complete', 'audit', live('queued', 'rules'))).toBe('not_built');
  });

  it('legacy props: a current stage with no phase anchors like a running group', () => {
    // Ported from freezeGreen.test.ts › i3SafeStageState "groupPhase=undefined
    // preserves existing behavior", through groupRunViewsFrom's legacy branch.
    const legacyView = (currentStage?: string): GroupRunView =>
      groupRunViewsFrom(undefined, undefined, { ...noLegacy, fast_sync: { currentStage } }).fast_sync;
    expect(r('complete', 'knowledge', legacyView('augment'))).toBe('not_built');
    expect(r('complete', 'knowledge', legacyView(undefined))).toBe('complete');
  });

  it('CHANGED (I1): legacy props — a downstream running row → not_built', () => {
    // i3SafeStageState kept a downstream running row running.
    const legacyFinalize = groupRunViewsFrom(undefined, undefined, {
      ...noLegacy,
      finalize: { currentStage: 'atlas' },
    }).finalize;
    expect(r('running', 'rules', legacyFinalize)).toBe('not_built');
  });

  it('the current stage keeps its cold state, except a queued group shows queued', () => {
    expect(r('not_built', 'catalogue', live('running', 'catalogue'))).toBe('not_built');
    expect(r('rerunning', 'catalogue', live('running', 'catalogue'))).toBe('rerunning');
    expect(r('complete', 'catalogue', live('queued', 'catalogue'))).toBe('queued');
    expect(r('running', 'catalogue', live('pausing', 'catalogue'))).toBe('running');
    // A7: a paused anchor keeps its cold state too (rendered pin: Task 7 R6).
    expect(r('stale', 'catalogue', live('paused', 'catalogue'))).toBe('stale');
    expect(r('complete', 'catalogue', live('paused', 'catalogue'))).toBe('complete');
  });

  it('§2r: an upstream row with no verdict cannot still be running', () => {
    expect(r('running', 'inferred_edges', live('running', 'catalogue'))).toBe('complete');
    expect(r('not_built', 'inferred_edges', live('running', 'catalogue'))).toBe('not_built');
    expect(r('queued', 'inferred_edges', live('running', 'catalogue'))).toBe('queued');
  });

  it('A6: a solo finalize-stage run contributes verdicts only (EVIDENCE E14)', () => {
    // run_single_stage registers a solo Regenerate under its stage id, and
    // status() surfaces it through the finalize slot while it is active or
    // paused. Its current stage says nothing about the other finalize rows:
    // no anchoring, no downstream not_built, so every row keeps its cold state.
    const viewOf = (soloRun: PipelineGroupRun): GroupRunView =>
      groupRunViewsFrom({ fast_sync: null, deep_enrichment: null, finalize: soloRun }, undefined, noLegacy)
        .finalize;
    for (const phase of ['running', 'paused'] as const) {
      const solo = viewOf(run('concepts', phase, 'concepts', {}));
      expect(solo).toEqual({ stageResults: {}, source: 'live' });
      expect(r('running', 'rules', solo)).toBe('running');
      expect(r('complete', 'audit', solo)).toBe('complete');
      expect(r('complete', 'antibodies', solo)).toBe('complete');
    }
    // The solo run's own verdict still applies (a stop is written while CANCELLING).
    const stopped = viewOf(run('concepts', 'cancelling', 'concepts', { concepts: 'user_stopped' }));
    expect(r('running', 'concepts', stopped)).toBe('idle');
    expect(r('complete', 'audit', stopped)).toBe('complete');
  });

  it('journal views never trigger positional rules', () => {
    expect(r('complete', 'rules', { ...journal({}), currentStage: 'atlas', phase: 'running' })).toBe('complete');
  });

  it('a view with no source returns cold', () => {
    expect(r('complete', 'rules', {})).toBe('complete');
  });
});

describe('rebuild promotion', () => {
  it('promotes running and queued to rebuilding during a rebuild', () => {
    expect(r('running', 'catalogue', live('running', 'catalogue'), { isRebuilding: true })).toBe('rebuilding');
    expect(r('complete', 'catalogue', live('queued', 'catalogue'), { isRebuilding: true })).toBe('rebuilding');
  });

  it('leaves terminal states alone during a rebuild', () => {
    expect(r('complete', 'structural', live('running', 'catalogue', { structural: 'completed' }), { isRebuilding: true })).toBe('complete');
    expect(r('running', 'enrichment', live('cancelled', undefined, { enrichment: 'user_stopped' }), { isRebuilding: true })).toBe('idle');
  });
});

describe('groupRunViewsFrom', () => {
  const last = (stage_results: Record<string, string>): PipelineLastRun => ({
    source: 'journal', run_id: 'r', status: 'completed', finished_at: 1, stage_results, error: null,
  });

  it('a live run wins over the journal', () => {
    const v = groupRunViewsFrom(
      { fast_sync: null, deep_enrichment: null, finalize: run('finalize', 'running', 'atlas', {}) },
      { fast_sync: null, deep_enrichment: null, finalize: last({ antibodies: 'completed' }) },
      noLegacy,
    );
    expect(v.finalize).toEqual({ phase: 'running', currentStage: 'atlas', stageResults: {}, source: 'live' });
  });

  it('the journal is used when the group has no live run', () => {
    const v = groupRunViewsFrom(
      { fast_sync: null, deep_enrichment: null, finalize: null },
      { fast_sync: null, deep_enrichment: null, finalize: last({ antibodies: 'completed' }) },
      noLegacy,
    );
    expect(v.finalize).toEqual({ stageResults: { antibodies: 'completed' }, source: 'journal' });
    expect(v.fast_sync).toEqual({});
  });

  it('A4: no journal view while any live run is active, even with stale last_runs', () => {
    // SSE delivers a fresh fast_sync run before the next poll nulls last_runs.
    const lastRuns = { fast_sync: null, deep_enrichment: null, finalize: last({ antibodies: 'completed' }) };
    for (const phase of ['queued', 'running', 'pausing', 'cancelling'] as const) {
      const v = groupRunViewsFrom(
        { fast_sync: run('fast_sync', phase, 'structural', {}), deep_enrichment: null, finalize: null },
        lastRuns,
        noLegacy,
      );
      expect(v.finalize).toEqual({});
    }
    // A paused, idle or finished run is not active (S1 ACTIVE_STATES), so the journal applies.
    for (const phase of ['paused', 'completed', 'failed', 'cancelled', 'idle'] as const) {
      const v = groupRunViewsFrom(
        { fast_sync: run('fast_sync', phase, null, {}), deep_enrichment: null, finalize: null },
        lastRuns,
        noLegacy,
      );
      expect(v.finalize).toEqual({ stageResults: { antibodies: 'completed' }, source: 'journal' });
    }
  });

  it('legacy props are used only when pipelineGroups is not passed at all', () => {
    const legacy = { fast_sync: { phase: 'completed' }, deep_enrichment: { currentStage: 'enrichment' }, finalize: {} };
    const v = groupRunViewsFrom(undefined, undefined, legacy);
    expect(v.fast_sync).toEqual({ phase: 'completed', currentStage: undefined, source: 'live' });
    expect(v.deep_enrichment).toEqual({ phase: 'running', currentStage: 'enrichment', source: 'live' });
    expect(v.finalize).toEqual({});
    const ignored = groupRunViewsFrom({ fast_sync: null, deep_enrichment: null, finalize: null }, undefined, legacy);
    expect(ignored.fast_sync).toEqual({});
  });
});

describe('helpers', () => {
  it('groupKeyForStage maps the 15 stages and rejects unknowns', () => {
    expect(groupKeyForStage('knowledge')).toBe('fast_sync');
    expect(groupKeyForStage('deep_knowledge')).toBe('deep_enrichment');
    expect(groupKeyForStage('antibodies')).toBe('finalize');
    expect(groupKeyForStage('mystery')).toBeNull();
  });

  it('hasTerminalVerdict reads the stage group view', () => {
    const views = { fast_sync: {}, deep_enrichment: live('running', 'clustering', { enrichment: 'completed' }), finalize: {} };
    expect(hasTerminalVerdict('enrichment', views)).toBe(true);
    expect(hasTerminalVerdict('clustering', views)).toBe(false);
    expect(hasTerminalVerdict('mystery', views)).toBe(false);
    expect(hasTerminalVerdict('enrichment', {
      fast_sync: {},
      deep_enrichment: live('running', 'clustering', { enrichment: 'mystery' }),
      finalize: {},
    })).toBe(false);
  });

  it('positionalAnchor is the current stage exactly when positional rules apply', () => {
    // The panel's freeze-green guard anchors on this, so it agrees with the
    // resolver about which rows a run has not reached (A7: paused and
    // cancelling included — the legacy current-stage props are unset there).
    for (const phase of ['queued', 'running', 'pausing', 'paused', 'cancelling']) {
      expect(positionalAnchor(live(phase, 'catalogue'))).toBe('catalogue');
    }
    for (const phase of ['completed', 'failed', 'cancelled', 'idle']) {
      expect(positionalAnchor(live(phase, 'catalogue'))).toBeUndefined();
    }
    expect(positionalAnchor(live('running'))).toBeUndefined();
    expect(positionalAnchor({ ...journal({}), phase: 'running', currentStage: 'atlas' })).toBeUndefined();
    expect(positionalAnchor({})).toBeUndefined();
    // A6: a solo finalize-stage run anchors nothing.
    const solo = groupRunViewsFrom(
      { fast_sync: null, deep_enrichment: null, finalize: run('concepts', 'running', 'concepts', {}) },
      undefined,
      noLegacy,
    ).finalize;
    expect(positionalAnchor(solo)).toBeUndefined();
  });

  it('livePausedStage is the paused stage of a live PAUSED run only', () => {
    // M1 review: the panel paints that row paused whatever its cold state.
    expect(livePausedStage(live('paused', 'catalogue'))).toBe('catalogue');
    expect(livePausedStage(live('paused', 'augment'))).toBe('catalogue');
    for (const phase of ['queued', 'running', 'pausing', 'cancelling', 'completed']) {
      expect(livePausedStage(live(phase, 'catalogue'))).toBeUndefined();
    }
    expect(livePausedStage({ ...journal({}), phase: 'paused', currentStage: 'atlas' })).toBeUndefined();
    expect(livePausedStage({})).toBeUndefined();
  });
});

describe('pipelineHeadline — Phase 150 single-source headline selector', () => {
  it('returns idle when no live or journal runs exist', () => {
    const h = pipelineHeadline({});
    expect(h.state).toBe('idle');
    expect(h.label).toBe('Idle');
    expect(h.isAlert).toBe(false);
  });

  it('reports running group with 5-stage denominator and agrees with resolveStageState', () => {
    const liveRuns = {
      fast_sync: null,
      deep_enrichment: run('deep_enrichment', 'running', 'clustering', {
        enrichment: 'completed',
        group_reasoning: 'completed',
      }),
      finalize: null,
    };
    const views = groupRunViewsFrom(liveRuns, undefined, noLegacy);
    const h = pipelineHeadline({ live: liveRuns, views });

    expect(h.state).toBe('running');
    expect(h.group).toBe('deep_enrichment');
    expect(h.stageId).toBe('clustering');
    expect(h.stageIndex).toBe(3);
    expect(h.totalStages).toBe(5);
    expect(h.label).toBe('Deep Enrichment 3/5');
    expect(h.detail).toBe('Module Synthesis');
    expect(h.isAlert).toBe(false);

    // Cross-surface agreement with resolveStageState on the same GroupRunViews
    expect(r('running', 'clustering', views.deep_enrichment)).toBe('running');
    expect(r('running', 'enrichment', views.deep_enrichment)).toBe('complete');
    expect(r('complete', 'deepening', views.deep_enrichment)).toBe('not_built');
  });

  it('promotes active run to rebuilding when rebuild barrier is active', () => {
    const liveRuns = {
      fast_sync: run('fast_sync', 'running', 'catalogue', { structural: 'completed' }),
      deep_enrichment: null,
      finalize: null,
    };
    const h = pipelineHeadline({
      live: liveRuns,
      barrier: { active: true, reason: 'rebuild', age_seconds: 120 },
    });
    expect(h.state).toBe('rebuilding');
    expect(h.label).toBe('Rebuilding 3/5');
    expect(h.detail).toBe('Fast Catalogue');
    expect(h.incidentAnchor).toEqual({ kind: 'rollback', group: 'fast_sync', stageId: 'catalogue' });
  });

  it('formats queued state with wait_seconds rather than fabricated queue depth', () => {
    const liveRuns = {
      fast_sync: run('fast_sync', 'queued', 'structural', {}),
      deep_enrichment: null,
      finalize: null,
    };
    const h = pipelineHeadline({ live: liveRuns, waitSeconds: 135 });
    expect(h.state).toBe('queued');
    expect(h.label).toBe('Fast Sync queued');
    expect(h.detail).toBe('waiting 2m 15s');
    expect(h.totalStages).toBe(5);
  });

  it('reports paused live run with normalized paused stage', () => {
    const liveRuns = {
      fast_sync: null,
      deep_enrichment: run('deep_enrichment', 'paused', 'deepening', { enrichment: 'completed' }),
      finalize: null,
    };
    const h = pipelineHeadline({ live: liveRuns });
    expect(h.state).toBe('paused');
    expect(h.label).toBe('Paused · Deep Enrichment');
    expect(h.detail).toBe('Continuous Deepening');
    expect(h.stageIndex).toBe(4);
    expect(h.totalStages).toBe(5);
    expect(h.isAlert).toBe(false);
  });

  it('flags STALLED when watchdog_heartbeat_stale or barrier age >= threshold', () => {
    const byReason = pipelineHeadline({
      barrier: { active: true, reason: 'watchdog_heartbeat_stale', age_seconds: 90 },
    });
    expect(byReason.state).toBe('stalled');
    expect(byReason.isAlert).toBe(true);
    expect(byReason.detail).toBe('Pipeline heartbeat stalled');
    expect(byReason.incidentAnchor).toEqual({ kind: 'barrier' });

    const byAge = pipelineHeadline({
      barrier: { active: true, reason: 'reset', age_seconds: 3900 },
    });
    expect(byAge.state).toBe('stalled');
    expect(byAge.isAlert).toBe(true);
    expect(byAge.detail).toBe('Barrier active for 65m');
  });

  it('handles archeology wave branch when archeology.enabled is true', () => {
    const running = pipelineHeadline({
      archeology: {
        enabled: true,
        snapshot_complete: false,
        cluster_count: 4,
        clusters: [
          { cluster_id: 'c1', name: 'auth', state: 'completed', tokens_in: 100, tokens_out: 50, transitions_found: 2, workarounds_found: 0 },
          { cluster_id: 'c2', name: 'sync', state: 'running', tokens_in: 80, tokens_out: 20, transitions_found: 0, workarounds_found: 0 },
        ],
        protocol_count: 1,
        reflexion: null,
        manifest: null,
        stale: false,
      },
    });
    expect(running.state).toBe('running');
    expect(running.label).toBe('Archeology 1/4');

    const frozen = pipelineHeadline({
      archeology: {
        enabled: true,
        snapshot_complete: true,
        cluster_count: 4,
        clusters: [],
        protocol_count: 2,
        reflexion: null,
        manifest: {},
        stale: false,
      },
    });
    expect(frozen.state).toBe('completed');
    expect(frozen.label).toBe('Archeology frozen');
  });

  it('raises alert on live failure, journal failure, or zero-output stage', () => {
    const failed = pipelineHeadline({
      live: {
        fast_sync: null,
        deep_enrichment: null,
        finalize: run('finalize', 'failed', 'audit', { atlas: 'completed', audit: 'failed: timeout' }),
      },
    });
    expect(failed.state).toBe('failed');
    expect(failed.isAlert).toBe(true);
    expect(failed.stageId).toBe('audit');
    expect(failed.incidentAnchor).toEqual({ kind: 'stage', group: 'finalize', stageId: 'audit' });

    const zero = pipelineHeadline({
      lastRuns: {
        fast_sync: { source: 'journal', run_id: 'r1', status: 'completed', finished_at: 1, stage_results: { structural: 'completed' }, error: null },
        deep_enrichment: null,
        finalize: null,
      },
      zeroOutputStages: ['antibodies'],
    });
    expect(zero.state).toBe('warning');
    expect(zero.isAlert).toBe(true);
    expect(zero.stageId).toBe('antibodies');
  });
});
