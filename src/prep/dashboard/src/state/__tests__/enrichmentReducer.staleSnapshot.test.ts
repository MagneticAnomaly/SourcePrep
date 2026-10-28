/**
 * Phase 145 M1 follow-up P2 — a status body older than the runs held is dropped.
 *
 * SCORECARD_uat_m1_2026-10-18 D1/D5/A2: the completion SSE marked finalize
 * completed, then the completion refresh was served a /pipeline/status body
 * cached while atlas was still running, and the reducer applied it: the
 * finished rows went back to running for up to a poll.
 *
 * Everything one status body or SSE event derives now arrives as one
 * PIPELINE_SNAPSHOT, applied only if no group run in it is older than the
 * one held. For one run (same group and started_at), S1 terminal states are
 * absorbing and current_stage_index never decreases, so a non-terminal phase
 * after a terminal one, or a lower index, can only be an earlier snapshot.
 */
import { describe, it, expect } from 'vitest'
import type { PipelineGroupRun, PipelineGroupRuns, PipelineLastRuns } from '@prep/ui'
import {
  enrichmentReducer,
  initialEnrichmentState,
  isStaleGroupRun,
  type EnrichmentAction,
  type EnrichmentState,
} from '../enrichmentReducer'

const FIN_STAGES = ['atlas', 'rules', 'concepts', 'audit', 'antibodies']

function finalize(
  phase: PipelineGroupRun['phase'], index: number, extra: Partial<PipelineGroupRun> = {},
): PipelineGroupRun {
  const settled = phase === 'completed' || phase === 'failed' || phase === 'cancelled'
  return {
    project_id: 'p', group: 'finalize', phase,
    current_stage: settled ? null : FIN_STAGES[index] ?? null,
    current_stage_index: index, total_stages: 5, started_at: 100,
    finished_at: settled ? 200 : null, error: null,
    stage_results: Object.fromEntries(FIN_STAGES.slice(0, index).map((s) => [s, 'completed'])),
    ...extra,
  }
}

const groups = (fin: PipelineGroupRun | null): PipelineGroupRuns => ({
  fast_sync: null, deep_enrichment: null, finalize: fin,
})

/** What a status body for `fin` derives, as useEnrichment dispatches it. */
function snapshot(fin: PipelineGroupRun | null): EnrichmentAction {
  const active = fin != null && ['running', 'queued', 'pausing', 'recovering'].includes(fin.phase)
  return {
    type: 'PIPELINE_SNAPSHOT',
    groups: groups(fin),
    actions: [
      { type: 'FINALIZE_RUNNING', running: active, currentStage: active ? fin?.current_stage ?? undefined : undefined },
      { type: 'PIPELINE_GROUPS', payload: groups(fin) },
      { type: 'ATLAS_STATUS', payload: { exists: true, progress_current: active ? 2 : 3, progress_total: 3 } as never },
    ],
  }
}

function apply(...actions: EnrichmentAction[]): EnrichmentState {
  return actions.reduce(enrichmentReducer, initialEnrichmentState)
}

describe('enrichmentReducer — P2 stale snapshot guard', () => {
  it('applies every action of a fresh snapshot, in order', () => {
    const s = apply(snapshot(finalize('running', 0)))
    expect(s.pipelineGroups.finalize?.phase).toBe('running')
    expect(s.finalizeRunning).toBe(true)
    expect(s.finalizeCurrentStage).toBe('atlas')
    expect(s.atlasStatus?.progress_current).toBe(2)
  })

  it('drops a running body for a run already held completed (D1)', () => {
    const completed = apply(snapshot(finalize('running', 0)), snapshot(finalize('completed', 5)))
    const s = enrichmentReducer(completed, snapshot(finalize('running', 0)))
    expect(s).toBe(completed)
    expect(s.pipelineGroups.finalize?.phase).toBe('completed')
    expect(s.finalizeRunning).toBe(false)
    expect(s.atlasStatus?.progress_current).toBe(3)
  })

  it.each(['failed', 'cancelled'] as const)('drops a non-terminal body for a run held %s', (terminal) => {
    const held = apply(snapshot(finalize(terminal, 2)))
    for (const phase of ['running', 'pausing', 'paused', 'cancelling', 'queued'] as const) {
      expect(enrichmentReducer(held, snapshot(finalize(phase, 2)))).toBe(held)
    }
  })

  it('drops a body whose stage index went backwards for the same run', () => {
    const atRules = apply(snapshot(finalize('running', 1)))
    expect(enrichmentReducer(atRules, snapshot(finalize('running', 0)))).toBe(atRules)
  })

  it('drops the whole body when only one group in it is stale', () => {
    const fastRun: PipelineGroupRun = { ...finalize('running', 2), group: 'fast_sync', started_at: 50 }
    const held = apply({
      type: 'PIPELINE_SNAPSHOT',
      groups: { fast_sync: fastRun, deep_enrichment: null, finalize: finalize('completed', 5) },
      actions: [{ type: 'PIPELINE_GROUPS', payload: { fast_sync: fastRun, deep_enrichment: null, finalize: finalize('completed', 5) } }],
    })
    const later = { ...fastRun, current_stage_index: 3, current_stage: 'audit' }
    const stale: EnrichmentAction = {
      type: 'PIPELINE_SNAPSHOT',
      groups: { fast_sync: later, deep_enrichment: null, finalize: finalize('running', 4) },
      actions: [{ type: 'PIPELINE_GROUPS', payload: { fast_sync: later, deep_enrichment: null, finalize: finalize('running', 4) } }],
    }
    expect(enrichmentReducer(held, stale)).toBe(held)
  })

  it('applies a new run of the group, whatever its index', () => {
    const completed = apply(snapshot(finalize('completed', 5)))
    const rerun = finalize('running', 0, { started_at: 300 })
    const s = enrichmentReducer(completed, snapshot(rerun))
    expect(s.pipelineGroups.finalize).toEqual(rerun)
    expect(s.finalizeRunning).toBe(true)
  })

  it('applies pause, resume and completion of the same run', () => {
    let s = apply(snapshot(finalize('running', 2)))
    s = enrichmentReducer(s, snapshot(finalize('paused', 2)))
    expect(s.pipelineGroups.finalize?.phase).toBe('paused')
    s = enrichmentReducer(s, snapshot(finalize('running', 2)))
    expect(s.pipelineGroups.finalize?.phase).toBe('running')
    s = enrichmentReducer(s, snapshot(finalize('completed', 5)))
    expect(s.pipelineGroups.finalize?.phase).toBe('completed')
  })

  it('applies a body that empties the slot, or fills an empty one', () => {
    const held = apply(snapshot(finalize('completed', 5)))
    expect(enrichmentReducer(held, snapshot(null)).pipelineGroups.finalize).toBeNull()
    expect(apply(snapshot(finalize('running', 3))).pipelineGroups.finalize?.phase).toBe('running')
  })

  it('applies a solo finalize-stage run in the slot after the group run', () => {
    // A6: status() surfaces a solo Regenerate through the finalize slot; it is
    // a different run (group = stage id), not an older view of the group run.
    const held = apply(snapshot(finalize('completed', 5)))
    const solo = finalize('running', 0, { group: 'atlas', started_at: 50 })
    expect(enrichmentReducer(held, snapshot(solo)).pipelineGroups.finalize).toEqual(solo)
  })
})

describe('enrichmentReducer — P2 review: same index, older transition', () => {
  // A run changes phase at the same index (pause, resume), so the index
  // cannot order those bodies; transition_seq (S1's accepted transitions
  // this run) can.
  const at = (phase: PipelineGroupRun['phase'], seq: number) => finalize(phase, 2, { transition_seq: seq })

  it('drops a paused body that was in flight before the resume', () => {
    let s = apply(snapshot(at('running', 1)), snapshot(at('pausing', 2)), snapshot(at('paused', 3)))
    s = enrichmentReducer(s, snapshot(at('running', 4)))  // resumed
    expect(enrichmentReducer(s, snapshot(at('paused', 3)))).toBe(s)
    expect(s.pipelineGroups.finalize?.phase).toBe('running')
  })

  it('drops a running body that was in flight before the pause landed', () => {
    const s = apply(snapshot(at('running', 1)), snapshot(at('paused', 3)))
    const after = enrichmentReducer(s, snapshot(at('running', 1)))
    expect(after).toBe(s)
    expect(after.finalizeRunning).toBe(false)
  })

  it('applies pause, resume and completion in order', () => {
    let s = apply(snapshot(at('running', 1)))
    s = enrichmentReducer(s, snapshot(at('pausing', 2)))
    s = enrichmentReducer(s, snapshot(at('paused', 3)))
    expect(s.pipelineGroups.finalize?.phase).toBe('paused')
    s = enrichmentReducer(s, snapshot(at('running', 4)))
    expect(s.pipelineGroups.finalize?.phase).toBe('running')
    s = enrichmentReducer(s, snapshot(finalize('completed', 5, { transition_seq: 9 })))
    expect(s.pipelineGroups.finalize?.phase).toBe('completed')
  })

  it('drops an older run of the same group over a newer one', () => {
    // REFERENCE §7.1: the 2 s timeout fallback can serve the previous run.
    const rerun = finalize('running', 0, { started_at: 300 })
    const s = apply(snapshot(finalize('completed', 5)), snapshot(rerun))
    expect(enrichmentReducer(s, snapshot(finalize('completed', 5)))).toBe(s)
    expect(s.pipelineGroups.finalize).toEqual(rerun)
  })
})

describe('isStaleGroupRun', () => {
  it('needs the same run to call anything stale', () => {
    expect(isStaleGroupRun(finalize('completed', 5), finalize('running', 0, { started_at: 101 }))).toBe(false)
    expect(isStaleGroupRun(finalize('completed', 5), finalize('running', 0, { group: 'atlas' }))).toBe(false)
    expect(isStaleGroupRun(finalize('completed', 5, { started_at: null }), finalize('running', 0, { started_at: null }))).toBe(false)
    expect(isStaleGroupRun(null, finalize('running', 0))).toBe(false)
    expect(isStaleGroupRun(finalize('completed', 5), null)).toBe(false)
  })

  it('orders bodies of one run by transition_seq only when both carry it', () => {
    const paused = finalize('paused', 2, { transition_seq: 3 })
    expect(isStaleGroupRun(paused, finalize('running', 2, { transition_seq: 1 }))).toBe(true)
    expect(isStaleGroupRun(paused, finalize('running', 2, { transition_seq: 4 }))).toBe(false)
    expect(isStaleGroupRun(paused, finalize('running', 2))).toBe(false)  // an older daemon
    expect(isStaleGroupRun(finalize('paused', 2), finalize('running', 2, { transition_seq: 1 }))).toBe(false)
  })

  it('calls an older run of the same group stale, not one of another group', () => {
    const rerun = finalize('running', 0, { started_at: 300 })
    expect(isStaleGroupRun(rerun, finalize('completed', 5))).toBe(true)
    expect(isStaleGroupRun(rerun, finalize('running', 3))).toBe(true)
    // The finalize slot goes back to the group run after a solo run (A6).
    expect(isStaleGroupRun(finalize('running', 0, { group: 'atlas', started_at: 300 }), finalize('completed', 5))).toBe(false)
  })

  it('does not order two terminal views of a run', () => {
    expect(isStaleGroupRun(finalize('completed', 5), finalize('failed', 3))).toBe(false)
  })

  it('does not call a terminal body stale against an active one', () => {
    expect(isStaleGroupRun(finalize('running', 4), finalize('failed', 2))).toBe(false)
  })
})

describe('isStaleGroupRun — P1 review, second round: runs ordered by the daemon', () => {
  // Runs were ordered by the daemon's wall clock (started_at); a clock that
  // stepped back between two runs made every body of the newer one read as
  // stale, and nothing undid it: the panel froze for the group until a
  // project switch or a reload. A daemon that serves run_ordinal and
  // boot_id is ordered by those, within one daemon process.
  const run = (phase: PipelineGroupRun['phase'], index: number, startedAt: number, ordinal?: number, boot?: string) =>
    finalize(phase, index, { started_at: startedAt, run_ordinal: ordinal, boot_id: boot })

  it('applies a newer run whose started_at went backwards', () => {
    const held = run('completed', 5, 500, 7, 'b1')
    expect(isStaleGroupRun(held, run('running', 0, 400, 8, 'b1'))).toBe(false)
    const s = apply(snapshot(held), snapshot(run('running', 0, 400, 8, 'b1')))
    expect(s.pipelineGroups.finalize?.run_ordinal).toBe(8)
  })

  it('drops an older run by its ordinal, whatever its started_at', () => {
    expect(isStaleGroupRun(run('running', 0, 400, 8, 'b1'), run('completed', 5, 500, 7, 'b1'))).toBe(true)
  })

  it('orders nothing across a daemon restart', () => {
    expect(isStaleGroupRun(run('running', 0, 400, 1, 'b2'), run('completed', 5, 300, 9, 'b1'))).toBe(false)
    expect(isStaleGroupRun(run('running', 0, 400, 9, 'b1'), run('completed', 5, 300))).toBe(false)
  })

  it('keeps the started_at order for an older daemon', () => {
    expect(isStaleGroupRun(run('running', 0, 400), run('completed', 5, 300))).toBe(true)
    expect(isStaleGroupRun(run('running', 0, 300), run('completed', 5, 400))).toBe(false)
  })
})

describe('enrichmentReducer — SET_GROUP_PAUSED', () => {
  it('sets one group\'s paused flag and stage, and leaves the others', () => {
    let s = enrichmentReducer(initialEnrichmentState, {
      type: 'SYNC_PAUSED', fastPaused: false, deepPaused: true, finalizePaused: false,
      deepPausedStage: 'clustering',
    })
    s = enrichmentReducer(s, { type: 'SET_GROUP_PAUSED', group: 'finalize', paused: true, stage: 'rules' })
    expect([s.fastPaused, s.deepPaused, s.finalizePaused]).toEqual([false, true, true])
    expect([s.deepPausedStage, s.finalizePausedStage]).toEqual(['clustering', 'rules'])
    s = enrichmentReducer(s, { type: 'SET_GROUP_PAUSED', group: 'deep_enrichment', paused: false, stage: 'x' })
    expect([s.deepPaused, s.deepPausedStage]).toEqual([false, undefined])
  })
})

describe('enrichmentReducer — bodies the daemon marked superseded (P2 tidy-up)', () => {
  // /pipeline/status serves its newest cached body when the build for the
  // current state overruns the wait, marked snapshot_superseded when that
  // body predates a transition. The run-order guard cannot see that a body
  // with an empty slot predates the run held in it.
  const superseded = (fin: PipelineGroupRun | null): EnrichmentAction => ({
    ...(snapshot(fin) as Extract<EnrichmentAction, { type: 'PIPELINE_SNAPSHOT' }>),
    superseded: true,
  })

  it('drops a superseded body once it holds a run', () => {
    const held = apply(snapshot(finalize('running', 0)))
    expect(enrichmentReducer(held, superseded(null))).toBe(held)
    expect(enrichmentReducer(held, superseded(finalize('running', 1)))).toBe(held)
  })

  it('applies a superseded body while it holds nothing, as the best it has', () => {
    const s = apply(superseded(finalize('running', 0)))
    expect(s.pipelineGroups.finalize?.phase).toBe('running')
  })

  // Phase 145 review: an idle dashboard after a restart holds no run, only
  // the journal's last runs and the zero-output flags. The daemon's "still
  // building" stub (every slot null) is marked too, and wiped them.
  const durable = (lastRuns: PipelineLastRuns | undefined, zero: string[]): EnrichmentAction => ({
    type: 'PIPELINE_SNAPSHOT',
    groups: groups(null),
    actions: [
      { type: 'PIPELINE_GROUPS', payload: groups(null) },
      { type: 'PIPELINE_DURABLE', lastRuns, zeroOutputStages: zero },
    ],
  })
  const lastRuns: PipelineLastRuns = {
    fast_sync: null, deep_enrichment: null,
    finalize: {
      source: 'journal', run_id: 'r1', status: 'completed', finished_at: 200,
      stage_results: Object.fromEntries(FIN_STAGES.map((s) => [s, 'completed'])), error: null,
    },
  }
  const stub: EnrichmentAction = {
    ...(durable(undefined, []) as Extract<EnrichmentAction, { type: 'PIPELINE_SNAPSHOT' }>),
    superseded: true,
  }

  it('drops a superseded body once it holds last runs', () => {
    const held = apply(durable(lastRuns, []))
    expect(enrichmentReducer(held, stub)).toBe(held)
    expect(held.pipelineLastRuns).toEqual(lastRuns)
  })

  it('drops a superseded body once it holds zero-output flags', () => {
    const held = apply(durable(undefined, ['concepts']))
    expect(enrichmentReducer(held, stub)).toBe(held)
    expect(held.zeroOutputStages).toEqual(['concepts'])
  })

  it('applies the stub on a fresh mount', () => {
    const s = enrichmentReducer(initialEnrichmentState, stub)
    expect(s).not.toBe(initialEnrichmentState)
    expect(s.pipelineGroups).toEqual(groups(null))
  })
})
