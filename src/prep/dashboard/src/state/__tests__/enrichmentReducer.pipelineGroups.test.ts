import { describe, it, expect } from 'vitest'
import type { PipelineGroupRun, PipelineLastRuns } from '@prep/ui'
import { enrichmentReducer, initialEnrichmentState } from '../enrichmentReducer'

const finalizeRun: PipelineGroupRun = {
  project_id: 'p', group: 'finalize', phase: 'running', current_stage: 'rules',
  current_stage_index: 1, total_stages: 5, started_at: 1, finished_at: null,
  error: null, stage_results: { atlas: 'completed' },
}

const lastRuns: PipelineLastRuns = {
  fast_sync: null,
  deep_enrichment: null,
  finalize: {
    source: 'journal', run_id: 'r1', status: 'completed', finished_at: 2,
    stage_results: { antibodies: 'completed' }, error: null,
  },
}

describe('enrichmentReducer — Phase 145 v2 M1 group runs', () => {
  it('starts empty', () => {
    expect(initialEnrichmentState.pipelineGroups).toEqual({ fast_sync: null, deep_enrichment: null, finalize: null })
    expect(initialEnrichmentState.pipelineLastRuns).toBeUndefined()
    expect(initialEnrichmentState.zeroOutputStages).toEqual([])
  })

  it('PIPELINE_GROUPS replaces the live group runs', () => {
    const s = enrichmentReducer(initialEnrichmentState, {
      type: 'PIPELINE_GROUPS',
      payload: { fast_sync: null, deep_enrichment: null, finalize: finalizeRun },
    })
    expect(s.pipelineGroups.finalize?.stage_results).toEqual({ atlas: 'completed' })
  })

  it('PIPELINE_DURABLE sets last runs and zero-output stages', () => {
    const s = enrichmentReducer(initialEnrichmentState, {
      type: 'PIPELINE_DURABLE', lastRuns, zeroOutputStages: ['enrichment'],
    })
    expect(s.pipelineLastRuns?.finalize?.stage_results.antibodies).toBe('completed')
    expect(s.zeroOutputStages).toEqual(['enrichment'])
  })

  it('an SSE-driven PIPELINE_GROUPS does not clear the durable fields', () => {
    const withDurable = enrichmentReducer(initialEnrichmentState, {
      type: 'PIPELINE_DURABLE', lastRuns, zeroOutputStages: ['enrichment'],
    })
    const s = enrichmentReducer(withDurable, {
      type: 'PIPELINE_GROUPS',
      payload: { fast_sync: null, deep_enrichment: null, finalize: finalizeRun },
    })
    expect(s.pipelineLastRuns).toBe(lastRuns)
    expect(s.zeroOutputStages).toEqual(['enrichment'])
    // Nothing dropped, so the list keeps its identity (no extra render).
    expect(s.zeroOutputStages).toBe(withDurable.zeroOutputStages)
  })

  // Phase 145 M1 (Task 5 review): zeroOutputStages pairs each stage with the
  // verdict the last poll saw. SSE replaces verdicts between polls (and keeps
  // arriving while a hidden tab stops polling), so a stage whose verdict or
  // run changed must lose the flag until the next poll recomputes it.
  const deepRun = (started_at: number, stage_results: Record<string, string>): PipelineGroupRun => ({
    ...finalizeRun, group: 'deep_enrichment', current_stage: null, started_at, stage_results,
  })
  const fastRun: PipelineGroupRun = {
    ...finalizeRun, group: 'fast_sync', phase: 'completed', current_stage: null,
    finished_at: 2, stage_results: { catalogue: 'completed' },
  }
  const polled = (deep: PipelineGroupRun | null, zero: string[]) => {
    const s = enrichmentReducer(initialEnrichmentState, {
      type: 'PIPELINE_GROUPS', payload: { fast_sync: fastRun, deep_enrichment: deep, finalize: null },
    })
    return enrichmentReducer(s, { type: 'PIPELINE_DURABLE', lastRuns: undefined, zeroOutputStages: zero })
  }

  it('an SSE re-run drops the stages it re-verdicts from the zero-output list', () => {
    // Last poll: enrichment completed empty in run 1. Run 2 completes it
    // (with output) before the next poll; SSE coalesced the start away.
    const s0 = polled(deepRun(1, { enrichment: 'completed' }), ['enrichment', 'catalogue'])
    const s = enrichmentReducer(s0, {
      type: 'PIPELINE_GROUPS',
      payload: { fast_sync: fastRun, deep_enrichment: deepRun(5, { enrichment: 'completed' }), finalize: null },
    })
    expect(s.zeroOutputStages).toEqual(['catalogue'])
  })

  it('a re-run that has not reached the stage yet drops it too', () => {
    const s0 = polled(deepRun(1, { enrichment: 'completed' }), ['enrichment'])
    const s = enrichmentReducer(s0, {
      type: 'PIPELINE_GROUPS',
      payload: { fast_sync: fastRun, deep_enrichment: deepRun(5, {}), finalize: null },
    })
    expect(s.zeroOutputStages).toEqual([])
  })

  it('a live verdict replacing the journal one the list was computed from drops the stage', () => {
    // No live deep run at the poll: the backend paired the journal's
    // completed with the empty count. A live run's verdict replaces it.
    const s0 = polled(null, ['enrichment'])
    const s1 = enrichmentReducer(s0, {
      type: 'PIPELINE_GROUPS',
      payload: { fast_sync: fastRun, deep_enrichment: deepRun(5, {}), finalize: null },
    })
    // The flag is unused while the live run has no verdict for the stage.
    expect(s1.zeroOutputStages).toEqual(['enrichment'])
    const s = enrichmentReducer(s1, {
      type: 'PIPELINE_GROUPS',
      payload: { fast_sync: fastRun, deep_enrichment: deepRun(5, { enrichment: 'completed' }), finalize: null },
    })
    expect(s.zeroOutputStages).toEqual([])
  })

  it('the poll re-adds a dropped stage from its own snapshot', () => {
    const s0 = polled(deepRun(1, { enrichment: 'completed' }), ['enrichment'])
    const rerun = deepRun(5, { enrichment: 'completed' })
    let s = enrichmentReducer(s0, {
      type: 'PIPELINE_GROUPS', payload: { fast_sync: fastRun, deep_enrichment: rerun, finalize: null },
    })
    expect(s.zeroOutputStages).toEqual([])
    // useEnrichment's poll dispatches PIPELINE_GROUPS then PIPELINE_DURABLE.
    s = enrichmentReducer(s, {
      type: 'PIPELINE_GROUPS', payload: { fast_sync: fastRun, deep_enrichment: rerun, finalize: null },
    })
    s = enrichmentReducer(s, { type: 'PIPELINE_DURABLE', lastRuns: undefined, zeroOutputStages: ['enrichment'] })
    expect(s.zeroOutputStages).toEqual(['enrichment'])
  })

  it('the project-switch reset (DESTROYED) clears all three', () => {
    // useEnrichment dispatches DESTROYED whenever the selected project
    // changes, so one project's verdicts never paint another's rows.
    let s = enrichmentReducer(initialEnrichmentState, {
      type: 'PIPELINE_GROUPS',
      payload: { fast_sync: null, deep_enrichment: null, finalize: finalizeRun },
    })
    s = enrichmentReducer(s, { type: 'PIPELINE_DURABLE', lastRuns, zeroOutputStages: ['enrichment'] })
    s = enrichmentReducer(s, { type: 'DESTROYED' })
    expect(s.pipelineGroups).toEqual({ fast_sync: null, deep_enrichment: null, finalize: null })
    expect(s.pipelineLastRuns).toBeUndefined()
    expect(s.zeroOutputStages).toEqual([])
  })
})
