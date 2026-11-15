/**
 * The "Update" pill and the Run button take the same path (2026-10-16,
 * FINDING_pipeline-stops-at-group-boundaries): both POST /pipeline/all, so
 * queued files go through all 15 stages. The pill used to POST
 * /pipeline/fast, which on a daemon whose chains were gated stopped the
 * pipeline after stage 5.
 *
 * An "up to date" answer from /pipeline/all is information, not a warning.
 *
 * A Run click turns trace on for a project that has it off with a one-field
 * diff write, and nothing else: it used to mark the config dirty too, which
 * armed App's whole-config autosave (DEFAULT_CONFIG over the project while
 * its config was still loading). While the config loads it still sends the
 * diff (Phase 145 review, dash-5), registered with useProjectManager's write
 * tracking so the load shows it, and leaves the placeholder alone.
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

function setup(overrides: Record<string, unknown>, extraDeps: Partial<UseTraceSystemDeps> = {}) {
  const client = stubClient(overrides)
  const onError = vi.fn()
  const deps: UseTraceSystemDeps = {
    projectConfig: { trace: { enabled: true } } as unknown as ProjectConfig,
    setProjectConfig: vi.fn(),
    setConfigDirty: vi.fn(),
    configLoadedFor: 'p1',
    resetDeepAnalysisStatus: vi.fn(),
    refreshStatus: vi.fn(),
    onResetSearch: vi.fn(),
    onError,
    findActiveTask: () => undefined,
    ...extraDeps,
  }
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={client as unknown as ApiClient}>{children}</ApiClientProvider>
  )
  const { result, unmount, rerender } = renderHook(
    ({ pid }: { pid: string }) => useTraceSystem(pid, deps),
    { wrapper, initialProps: { pid: 'p1' } },
  )
  return { result, unmount, rerender, client: client as Record<string, ReturnType<typeof vi.fn>>, onError, deps }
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

  it('a Run click on a project with trace off sends only the trace diff', async () => {
    const runPipelineAll = vi.fn(async () => ({ started: true, group: 'all' }))
    const updateProject = vi.fn(async () => ({}))
    const { result, deps } = setup({ runPipelineAll, updateProject }, {
      projectConfig: { include_globs: ['a/**'], trace: { enabled: false } } as unknown as ProjectConfig,
    })

    await act(async () => { await result.current.handleRunAll() })

    expect(updateProject).toHaveBeenCalledTimes(1)
    expect(updateProject).toHaveBeenCalledWith('p1', { config: { trace: { enabled: true } } })
    expect(deps.setProjectConfig).toHaveBeenCalledWith({ include_globs: ['a/**'], trace: { enabled: true } })
    expect(deps.setConfigDirty).not.toHaveBeenCalled()
    expect(runPipelineAll).toHaveBeenCalledWith('p1')
  })

  it('a Run click while the project\'s config is still loading sends the diff, and leaves the placeholder alone', async () => {
    // DEFAULT_CONFIG's trace.enabled=false is the placeholder's, not the
    // project's: the diff is safe without it (crud.py deep-merges trace),
    // editing the placeholder is not. It used to send nothing, and trace
    // stayed off.
    const runPipelineAll = vi.fn(async () => ({ started: true, group: 'all' }))
    const updateProject = vi.fn(async () => ({}))
    const trackConfigWrite = vi.fn()
    const { result, deps } = setup({ runPipelineAll, updateProject }, {
      projectConfig: { trace: { enabled: false } } as unknown as ProjectConfig,
      configLoadedFor: null,
      trackConfigWrite,
    })

    await act(async () => { await result.current.handleRunAll() })

    expect(updateProject).toHaveBeenCalledTimes(1)
    expect(updateProject).toHaveBeenCalledWith('p1', { config: { trace: { enabled: true } } })
    expect(trackConfigWrite).toHaveBeenCalledWith('p1', updateProject.mock.results[0].value)
    expect(deps.setProjectConfig).not.toHaveBeenCalled()
    expect(deps.setConfigDirty).not.toHaveBeenCalled()
    expect(runPipelineAll).toHaveBeenCalledWith('p1')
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

  /** Each project's answers in order; an answer may be a pending promise. */
  function hydrate(
    answers: PipelineStatus[] | Record<string, Array<PipelineStatus | Promise<PipelineStatus>>>,
    extraDeps: Partial<UseTraceSystemDeps> = {},
  ) {
    vi.useFakeTimers()
    const byProject = Array.isArray(answers) ? { p1: answers } : answers
    const getPipelineStatus = vi.fn(async (pid: string) => {
      const mine = byProject[pid] ?? []
      const asked = getPipelineStatus.mock.calls.filter(([p]) => p === pid).length
      return mine[Math.min(asked, mine.length) - 1]
    })
    const never = () => new Promise(() => {})
    const { result, unmount, rerender } = setup({
      getTraceStatus: vi.fn(async () => ({ enabled: true, exists: true, building: false, counts: { nodes: 5, edges: 4 } })),
      getTraceCoverageSummary: vi.fn(never),
      getTraceCoverage: vi.fn(never),
      getPipelineStatus,
    }, extraDeps)
    const askedFor = (pid: string) => getPipelineStatus.mock.calls.filter(([p]) => p === pid).length
    return { result, unmount, rerender, getPipelineStatus, askedFor }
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

  // The hydration controller aborts deps.signal on a project switch.
  it('does not ask again once the hydration is aborted', async () => {
    const hydration = new AbortController()
    const { result, getPipelineStatus } = hydrate(
      [body('running', [crashed('old')], true), body('running', [crashed('r2')], false)],
      { signal: hydration.signal },
    )
    await tick(100)
    expect(getPipelineStatus).toHaveBeenCalledTimes(1)
    hydration.abort()
    await tick(3000)
    expect(getPipelineStatus).toHaveBeenCalledTimes(1)
    expect(result.current.traceStatus.building).toBe(false)
    expect(result.current.crashedRuns).toEqual([])
  })

  it('does not apply the second answer when the hydration is aborted while it is in flight', async () => {
    const hydration = new AbortController()
    let answer!: (ps: PipelineStatus) => void
    const second = new Promise<PipelineStatus>((r) => { answer = r })
    const { result, getPipelineStatus } = hydrate(
      { p1: [body('running', [crashed('old')], true), second] },
      { signal: hydration.signal },
    )
    await tick(2100)
    expect(getPipelineStatus).toHaveBeenCalledTimes(2)
    hydration.abort()
    await act(async () => { answer(body('running', [crashed('r2')], false)) })
    await tick(100)
    expect(result.current.traceStatus.building).toBe(false)
    expect(result.current.crashedRuns).toEqual([])
  })

  it("does not ask again for the previous project after a switch", async () => {
    const { rerender, askedFor } = hydrate({
      p1: [body('running', [crashed('old')], true), body('running', [crashed('r2')], false)],
      p2: [body('idle', [], false)],
    })
    await tick(100)
    expect(askedFor('p1')).toBe(1)
    rerender({ pid: 'p2' })
    await tick(3000)
    expect(askedFor('p1')).toBe(1)
    expect(askedFor('p2')).toBe(1)
  })

  // Review: crashedRuns was plain useState. A marked body is not applied, so
  // when both of the next project's answers came back marked it kept the
  // previous project's crashed runs.
  it("a switch drops the previous project's crashed runs when the next one's answers are marked", async () => {
    const { result, rerender, askedFor } = hydrate({
      p1: [body('idle', [crashed('a1')], false)],
      p2: [body('running', [crashed('old')], true), body('running', [crashed('old')], true)],
    })
    await tick(100)
    expect(result.current.crashedRuns).toEqual([crashed('a1')])
    rerender({ pid: 'p2' })
    expect(result.current.crashedRuns).toEqual([])
    await tick(3000)
    expect(askedFor('p2')).toBe(2)
    expect(result.current.crashedRuns).toEqual([])
  })

  it('resume and discard still drop a crashed run on the current project', async () => {
    const { result, rerender } = hydrate({
      p1: [body('idle', [crashed('a1')], false)],
      p2: [body('idle', [crashed('b1'), crashed('b2'), crashed('b3')], false)],
    })
    await tick(100)
    rerender({ pid: 'p2' })
    await tick(100)
    expect(result.current.crashedRuns).toEqual([crashed('b1'), crashed('b2'), crashed('b3')])
    await act(async () => { await result.current.handleResumeCrashedRun('b1') })
    await act(async () => { await result.current.handleDiscardCrashedRun('b2') })
    expect(result.current.crashedRuns).toEqual([crashed('b3')])
  })
})
