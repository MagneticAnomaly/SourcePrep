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
