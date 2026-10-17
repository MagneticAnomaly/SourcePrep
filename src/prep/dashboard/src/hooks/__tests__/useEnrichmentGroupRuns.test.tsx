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
 *   - an SSE event replaces the group runs and leaves the other two alone;
 *   - an older daemon that sends neither new field leaves them empty;
 *   - a project switch clears all three, and a late rehydrate or focus
 *     response for the old project does not paint its verdicts onto the
 *     new one (F-77).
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

function setup(getPipelineStatus: (pid: string) => Promise<PipelineStatus>) {
  const client = {
    getAugmentStatus: vi.fn(() => new Promise(() => {})),
    getEpistemicStatus: vi.fn(() => new Promise(() => {})),
    getModuleStatus: vi.fn(() => new Promise(() => {})),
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

  it('an older daemon that sends neither new field leaves them empty', async () => {
    const fast = run('fast_sync', 'completed', { catalogue: 'completed' })
    const { result } = setup(async () => status({ fast_sync: fast }))
    await waitFor(() => expect(result.current.pipelineGroups.fast_sync).toEqual(fast))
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
    })
    expect(result.current.pipelineGroups).toEqual(EMPTY_GROUPS)
    expect(result.current.pipelineLastRuns).toBeUndefined()
    expect(result.current.zeroOutputStages).toEqual([])
  })
})
