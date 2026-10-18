/**
 * Phase 145 v2 (M1) Task 5 — the dashboard data path for the row resolver.
 *
 * useEnrichment carries three new slices to the pipeline panel: the raw S1
 * group runs (hydrate, poll and SSE), the journal's last finished run per
 * group and the zero-output list (hydrate and poll only — SSE carries
 * neither). Pinned here through the real hook and reducer, with only the API
 * client stubbed:
 *
 *   - hydrate and poll dispatch all three;
 *   - an SSE event replaces the group runs and leaves the other two alone,
 *     except that it drops a zero-output flag whose verdict it replaces;
 *   - the poll dispatches the group runs before the durable fields, so a
 *     fresh zero-output flag survives a re-run SSE never delivered;
 *   - an SSE event that empties an active slot (a solo Regenerate leaving
 *     status()) refreshes, since SSE carries no last_runs;
 *   - a body with neither new field (an older daemon) clears them;
 *   - a project switch clears all three, and a late rehydrate or focus
 *     response for the old project (pipeline, augment, epistemic or module
 *     status) does not paint its state onto the new one (F-77).
 *
 * `cleanup` is called by hand: vitest.config.ts sets `globals: false`, so
 * @testing-library/react does not auto-register an afterEach.
 */
import type { ReactNode } from 'react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { renderHook, act, waitFor, cleanup } from '@testing-library/react'
import {
  ApiClientProvider,
  type ApiClient,
  type PipelineGroupRun,
  type PipelineLastRuns,
  type PipelineStatus,
} from '@prep/ui'
import { useEnrichment } from '../useEnrichment'
import { initialEnrichmentState } from '../../state/enrichmentReducer'

afterEach(cleanup)

const run = (group: string, phase: PipelineGroupRun['phase'], stage_results: Record<string, string>): PipelineGroupRun => ({
  project_id: 'p1', group, phase, current_stage: null, current_stage_index: 0, total_stages: 5,
  started_at: 1, finished_at: phase === 'running' ? null : 2, error: null, stage_results,
})

const lastRuns: PipelineLastRuns = {
  fast_sync: null,
  deep_enrichment: null,
  finalize: {
    source: 'journal', run_id: 'r1', status: 'completed', finished_at: 2,
    stage_results: { antibodies: 'completed' }, error: null,
  },
}

/** A /pipeline/status body; `stages` is irrelevant to these slices. */
function status(extra: Partial<PipelineStatus> = {}): PipelineStatus {
  return {
    fast_sync: null, deep_enrichment: null, finalize: null,
    stages: {} as PipelineStatus['stages'], any_running: false,
    ...extra,
  }
}

const EMPTY_GROUPS = { fast_sync: null, deep_enrichment: null, finalize: null }

type Props = { pid: string | null; events?: Record<string, PipelineStatus & { project_id: string }> }

type SliceFetcher = (pid: string) => Promise<unknown>
type SliceFetchers = Partial<Record<'getAugmentStatus' | 'getEpistemicStatus' | 'getModuleStatus', SliceFetcher>>

const never: SliceFetcher = () => new Promise(() => {})

function setup(getPipelineStatus: (pid: string) => Promise<PipelineStatus>, slices: SliceFetchers = {}) {
  const client = {
    getAugmentStatus: vi.fn(slices.getAugmentStatus ?? never),
    getEpistemicStatus: vi.fn(slices.getEpistemicStatus ?? never),
    getModuleStatus: vi.fn(slices.getModuleStatus ?? never),
    getPipelineStatus: vi.fn(getPipelineStatus),
  }
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={client as unknown as ApiClient}>{children}</ApiClientProvider>
  )
  const hook = renderHook(
    ({ pid, events }: Props) => useEnrichment(pid, {
      onError: () => {},
      pipelineEvents: events,
      // Polling off: the poll path is driven by hand through
      // refreshStageDataFromPipeline.
      enrichmentPanelVisible: false,
    }),
    { wrapper, initialProps: { pid: 'p1' } as Props },
  )
  return { ...hook, client }
}

describe('useEnrichment — Phase 145 v2 M1 group runs', () => {
  it('hydrate dispatches the group runs, last runs and zero-output stages', async () => {
    const finalize = run('finalize', 'completed', { atlas: 'completed' })
    const { result } = setup(async () => status({
      finalize, last_runs: lastRuns, zero_output_stages: ['enrichment'],
    }))
    await waitFor(() => expect(result.current.pipelineGroups.finalize).toEqual(finalize))
    expect(result.current.pipelineGroups.fast_sync).toBeNull()
    expect(result.current.pipelineLastRuns).toEqual(lastRuns)
    expect(result.current.zeroOutputStages).toEqual(['enrichment'])
  })

  it('a body with neither new field (an older daemon) clears them', async () => {
    // From a hydrate that set both, so keeping the previous values (e.g.
    // `action.lastRuns ?? state.pipelineLastRuns` in the reducer) fails here.
    let body = status({ last_runs: lastRuns, zero_output_stages: ['enrichment'] })
    const { result, client } = setup(async () => body)
    await waitFor(() => expect(result.current.pipelineLastRuns).toEqual(lastRuns))
    expect(result.current.zeroOutputStages).toEqual(['enrichment'])
    expect(client.getPipelineStatus).toHaveBeenCalledTimes(1)

    const fast = run('fast_sync', 'completed', { catalogue: 'completed' })
    body = status({ fast_sync: fast })
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.pipelineGroups.fast_sync).toEqual(fast)
    expect(result.current.pipelineLastRuns).toBeUndefined()
    expect(result.current.zeroOutputStages).toEqual([])
  })

  it('the poll path dispatches all three', async () => {
    let body = status()
    const { result, client } = setup(async () => body)
    await waitFor(() => expect(client.getPipelineStatus).toHaveBeenCalledTimes(1))
    const deep = run('deep_enrichment', 'completed', { enrichment: 'completed' })
    body = status({ deep_enrichment: deep, last_runs: lastRuns, zero_output_stages: ['clustering'] })
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.pipelineGroups.deep_enrichment).toEqual(deep)
    expect(result.current.pipelineLastRuns).toEqual(lastRuns)
    expect(result.current.zeroOutputStages).toEqual(['clustering'])
  })

  it('an SSE event replaces the group runs and leaves the durable fields alone', async () => {
    const { result, rerender } = setup(async () => status({
      last_runs: lastRuns, zero_output_stages: ['enrichment'],
    }))
    await waitFor(() => expect(result.current.pipelineLastRuns).toEqual(lastRuns))
    const durable = result.current.pipelineLastRuns

    const fast = run('fast_sync', 'running', { structural: 'completed' })
    rerender({ pid: 'p1', events: { p1: { ...status({ fast_sync: fast }), project_id: 'p1' } } })
    expect(result.current.pipelineGroups.fast_sync).toEqual(fast)
    expect(result.current.pipelineLastRuns).toBe(durable)
    expect(result.current.zeroOutputStages).toEqual(['enrichment'])
  })

  it('an SSE re-run drops the zero-output flag it re-verdicts until the next poll', async () => {
    // Phase 145 M1 (Task 5 review): the flag was paired with run 1's verdict.
    const { result, rerender } = setup(async () => status({
      deep_enrichment: run('deep_enrichment', 'completed', { enrichment: 'completed' }),
      zero_output_stages: ['enrichment'],
    }))
    await waitFor(() => expect(result.current.zeroOutputStages).toEqual(['enrichment']))

    const rerun = { ...run('deep_enrichment', 'running', { enrichment: 'completed' }), started_at: 5 }
    rerender({ pid: 'p1', events: { p1: { ...status({ deep_enrichment: rerun }), project_id: 'p1' } } })
    expect(result.current.pipelineGroups.deep_enrichment).toEqual(rerun)
    expect(result.current.zeroOutputStages).toEqual([])
  })

  it('the poll keeps a fresh zero-output flag for a re-run SSE never delivered', async () => {
    // PIPELINE_GROUPS drops flags paired with the previous verdicts; run
    // after PIPELINE_DURABLE it would drop the flags this poll just brought.
    let body = status({ deep_enrichment: run('deep_enrichment', 'completed', { enrichment: 'completed' }) })
    const { result } = setup(async () => body)
    await waitFor(() => expect(result.current.pipelineGroups.deep_enrichment).not.toBeNull())

    body = status({
      deep_enrichment: { ...run('deep_enrichment', 'completed', { enrichment: 'completed' }), started_at: 5 },
      zero_output_stages: ['enrichment'],
    })
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.zeroOutputStages).toEqual(['enrichment'])
  })

  it('an SSE event that empties an active slot refreshes the durable fields', async () => {
    // Phase 145 M1 (review): with no finalize group run in memory, a solo
    // Regenerate leaves status() when it ends, so the finalize slot goes
    // from the active run to null, not to 'completed' or 'failed'.
    let body = status()
    const { result, rerender, client } = setup(async () => body)
    await waitFor(() => expect(client.getPipelineStatus).toHaveBeenCalledTimes(1))

    const solo = run('atlas', 'running', {})
    rerender({ pid: 'p1', events: { p1: { ...status({ finalize: solo }), project_id: 'p1' } } })
    expect(client.getPipelineStatus).toHaveBeenCalledTimes(1)

    body = status({ last_runs: lastRuns })
    rerender({ pid: 'p1', events: { p1: { ...status(), project_id: 'p1' } } })
    await waitFor(() => expect(result.current.pipelineLastRuns).toEqual(lastRuns))
    expect(client.getPipelineStatus).toHaveBeenCalledTimes(2)
  })

  // The two refreshes that run outside the mount hydration (which has its
  // own `unmounted` guard): rehydrate, as the reset handlers call it, and the
  // Phase 118 U9 focus / visibility refresh.
  const refreshes: [string, (r: { current: ReturnType<typeof useEnrichment> }) => void][] = [
    ['rehydrate', (r) => r.current.rehydrate('p1')],
    ['focus', () => window.dispatchEvent(new Event('focus'))],
  ]

  it.each(refreshes)('a project switch clears them, and a late %s response for the old project does not repaint', async (_name, refresh) => {
    let calls = 0
    let settleLate: (ps: PipelineStatus) => void = () => {}
    // The refresh's augment / epistemic / module statuses for p1 land late
    // too (rehydrate's allSettled needs all three). The mount hydration's
    // first call and every p2 call never answer.
    const lateSlices: (() => void)[] = []
    const lateSlice = (payload: unknown): SliceFetcher => {
      let n = 0
      return (pid) => {
        if (pid !== 'p1' || ++n === 1) return new Promise(() => {})
        return new Promise((res) => { lateSlices.push(() => res(payload)) })
      }
    }
    const { result, rerender } = setup((pid) => {
      if (pid !== 'p1') return new Promise(() => {}) // p2 never answers
      calls += 1
      if (calls === 1) {
        return Promise.resolve(status({
          finalize: run('finalize', 'completed', { atlas: 'completed' }),
          last_runs: lastRuns, zero_output_stages: ['enrichment'],
        }))
      }
      return new Promise<PipelineStatus>((res) => { settleLate = res })
    }, {
      getAugmentStatus: lateSlice({ ...initialEnrichmentState.augmentationStatus, enabled: true, total_nodes: 99 }),
      getEpistemicStatus: lateSlice({ ...initialEnrichmentState.epistemicStatus, enabled: true, enriched_nodes: 99 }),
      getModuleStatus: lateSlice({ ...initialEnrichmentState.moduleStatus, enabled: true, module_count: 99 }),
    })
    await waitFor(() => expect(result.current.pipelineLastRuns).toEqual(lastRuns))

    // A refresh for p1 is in flight when the user selects p2.
    act(() => refresh(result))
    rerender({ pid: 'p2' })
    expect(result.current.pipelineGroups).toEqual(EMPTY_GROUPS)
    expect(result.current.pipelineLastRuns).toBeUndefined()
    expect(result.current.zeroOutputStages).toEqual([])

    await act(async () => {
      settleLate(status({
        finalize: run('finalize', 'failed', { atlas: 'failed' }),
        last_runs: lastRuns, zero_output_stages: ['enrichment'],
      }))
      expect(lateSlices).toHaveLength(3)
      for (const settle of lateSlices) settle()
    })
    expect(result.current.pipelineGroups).toEqual(EMPTY_GROUPS)
    expect(result.current.pipelineLastRuns).toBeUndefined()
    expect(result.current.zeroOutputStages).toEqual([])
    // The other slices these refreshes dispatch keep p2's reset values too.
    expect(result.current.augmentationStatus).toEqual(initialEnrichmentState.augmentationStatus)
    expect(result.current.epistemicStatus).toEqual(initialEnrichmentState.epistemicStatus)
    expect(result.current.moduleStatus).toEqual(initialEnrichmentState.moduleStatus)
  })
})
