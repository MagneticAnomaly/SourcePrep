/**
 * The "Update" pill and the Run button take the same path (2026-10-16,
 * FINDING_pipeline-stops-at-group-boundaries): both POST /pipeline/all, so
 * queued files go through all 15 stages. The pill used to POST
 * /pipeline/fast, which on a daemon whose chains were gated stopped the
 * pipeline after stage 5.
 *
 * An "up to date" answer from /pipeline/all is information, not a warning.
 */
import type { ReactNode } from 'react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { renderHook, act, cleanup } from '@testing-library/react'
import {
  ApiClientError,
  ApiClientProvider,
  type ApiClient,
  type CrashedPipelineRun,
  type PipelineStatus,
  type ProjectConfig,
} from '@prep/ui'
import { useTraceSystem, type UseTraceSystemDeps } from '../useTraceSystem'

afterEach(cleanup)

/** Every method the hook's effects touch resolves to an empty object. */
function stubClient(overrides: Record<string, unknown>) {
  const fns: Record<string, unknown> = { ...overrides }
  return new Proxy(fns, {
    get(target, key: string) {
      if (!(key in target)) target[key] = vi.fn(async () => ({}))
      return target[key]
    },
  })
}

function setup(overrides: Record<string, unknown>) {
  const client = stubClient(overrides)
  const onError = vi.fn()
  const deps: UseTraceSystemDeps = {
    projectConfig: { trace: { enabled: true } } as unknown as ProjectConfig,
    setProjectConfig: vi.fn(),
    setConfigDirty: vi.fn(),
    resetDeepAnalysisStatus: vi.fn(),
    refreshStatus: vi.fn(),
    onResetSearch: vi.fn(),
    onError,
    findActiveTask: () => undefined,
  }
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={client as unknown as ApiClient}>{children}</ApiClientProvider>
  )
  const { result, unmount } = renderHook(() => useTraceSystem('p1', deps), { wrapper })
  return { result, unmount, client: client as Record<string, ReturnType<typeof vi.fn>>, onError }
}

describe('useTraceSystem run paths', () => {
  it('the Update pill runs all 15 stages, not Fast Sync alone', async () => {
    const runPipelineAll = vi.fn(async () => ({ started: true, group: 'all' }))
    const runPipelineFast = vi.fn(async () => ({ started: true, group: 'fast_sync' }))
    const { result } = setup({ runPipelineAll, runPipelineFast })

    await act(async () => { result.current.handleTraceAll() })
    await act(async () => { result.current.handleRetraceStale() })

    expect(runPipelineAll).toHaveBeenCalledTimes(2)
    expect(runPipelineAll).toHaveBeenCalledWith('p1')
    expect(runPipelineFast).not.toHaveBeenCalled()
  })

  it('reports "up to date" as info, other refusals as warnings', async () => {
    const runPipelineAll = vi.fn()
      .mockRejectedValueOnce(new ApiClientError('Everything is already up to date.', {
        status: 409, code: 'PIPELINE_UP_TO_DATE',
      }))
      .mockRejectedValueOnce(new ApiClientError('Deep Enrichment is paused. Resume it, or cancel it to start over.', {
        status: 409, code: 'PIPELINE_PAUSED',
      }))
    const { result, onError } = setup({ runPipelineAll })

    await act(async () => { await result.current.handleRunAll() })
    expect(onError).toHaveBeenLastCalledWith('Everything is already up to date.', 'info')

    await act(async () => { await result.current.handleRunAll() })
    expect(onError).toHaveBeenLastCalledWith(
      'Deep Enrichment is paused. Resume it, or cancel it to start over.', 'warning',
    )
  })
})

describe('useTraceSystem hydration — bodies the daemon marked superseded', () => {
  // Phase 145 review: the hydration applied a /pipeline/status body marked
  // snapshot_superseded. On an idle project an old cached "fast_sync running"
  // body set building, nothing cleared it (no SSE comes for an idle project)
  // and the 8 s /trace/coverage scan poll ran on. A marked body sets neither
  // building nor the crashed runs; the hook asks once more after ~2 s.
  afterEach(() => { vi.useRealTimers() })

  const crashed = (runId: string) => ({ run_id: runId }) as unknown as CrashedPipelineRun
  const body = (phase: string, crashedRuns: CrashedPipelineRun[], superseded: boolean) => ({
    fast_sync: { phase }, deep_enrichment: null, finalize: null, stages: {},
    any_running: phase === 'running', crashed_runs: crashedRuns,
    ...(superseded ? { snapshot_superseded: true } : {}),
  }) as unknown as PipelineStatus

  function hydrate(answers: PipelineStatus[]) {
    vi.useFakeTimers()
    const getPipelineStatus = vi.fn(async () => answers[Math.min(getPipelineStatus.mock.calls.length, answers.length) - 1])
    const never = () => new Promise(() => {})
    const { result, unmount } = setup({
      getTraceStatus: vi.fn(async () => ({ enabled: true, exists: true, building: false, counts: { nodes: 5, edges: 4 } })),
      getTraceCoverageSummary: vi.fn(never),
      getTraceCoverage: vi.fn(never),
      getPipelineStatus,
    })
    return { result, unmount, getPipelineStatus }
  }
  const tick = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

  it('sets neither building nor crashed runs from a marked body, then applies the next answer', async () => {
    const { result, getPipelineStatus } = hydrate([
      body('running', [crashed('old')], true),
      body('running', [crashed('r2')], false),
    ])
    await tick(100)
    expect(getPipelineStatus).toHaveBeenCalledTimes(1)
    expect(result.current.traceStatus.building).toBe(false)
    expect(result.current.crashedRuns).toEqual([])

    await tick(2000)
    expect(getPipelineStatus).toHaveBeenCalledTimes(2)
    expect(result.current.traceStatus.building).toBe(true)
    expect(result.current.crashedRuns).toEqual([crashed('r2')])
  })

  it('asks once more only', async () => {
    const { result, getPipelineStatus } = hydrate([body('running', [crashed('old')], true)])
    await tick(10_000)
    expect(getPipelineStatus).toHaveBeenCalledTimes(2)
    expect(result.current.traceStatus.building).toBe(false)
    expect(result.current.crashedRuns).toEqual([])
  })

  it('does not ask again after unmount', async () => {
    const { unmount, getPipelineStatus } = hydrate([body('running', [], true), body('idle', [], false)])
    await tick(100)
    unmount()
    await tick(3000)
    expect(getPipelineStatus).toHaveBeenCalledTimes(1)
  })
})
