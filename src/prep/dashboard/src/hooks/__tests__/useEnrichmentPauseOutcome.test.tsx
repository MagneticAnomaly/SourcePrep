/**
 * Phase 145 P1 review — a pause that settled the run does not leave it paused.
 *
 * POST /pipeline/pause waits out the worker flush. When the stage finished
 * during the flush and it was the run's last, the daemon settles the run
 * COMPLETED (P1), and its SSE frames say so while the POST is still open.
 * The hook then dispatched its optimistic SYNC_PAUSED over them: the flag
 * stayed set over a completed run (Resume shown, Run hidden, Resume answering
 * 409 NOT_PAUSED) until the next SSE event, focus change or project switch,
 * since a poll never corrected it. The route now reports whether the group
 * is paused, the hook believes it, and a poll body sets the paused flags too.
 *
 * Real hook and reducer, only the API client stubbed. `cleanup` is called by
 * hand: vitest.config.ts sets `globals: false`.
 */
import type { ReactNode } from 'react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { renderHook, act, waitFor, cleanup } from '@testing-library/react'
import {
  ApiClientProvider,
  type ApiClient,
  type PipelineGroupRun,
  type PipelineGroupRuns,
  type PipelineStatus,
} from '@prep/ui'
import { useEnrichment } from '../useEnrichment'

afterEach(cleanup)

const FIN = ['atlas', 'rules', 'concepts', 'audit', 'antibodies']

function finalize(phase: PipelineGroupRun['phase'], index: number, seq: number): PipelineGroupRun {
  const settled = phase === 'completed'
  return {
    project_id: 'p1', group: 'finalize', phase,
    current_stage: FIN[index] ?? null, current_stage_index: index,
    total_stages: 5, started_at: 100, finished_at: settled || phase === 'paused' ? 200 : null,
    error: null, transition_seq: seq,
    stage_results: Object.fromEntries(FIN.slice(0, index).map((s) => [s, 'completed'])),
  }
}

function status(fin: PipelineGroupRun): PipelineStatus {
  return {
    fast_sync: null, deep_enrichment: null, finalize: fin,
    stages: {} as PipelineStatus['stages'],
    any_running: fin.phase === 'running',
  }
}

type Props = { events?: Record<string, PipelineStatus & { project_id: string }> }
type PauseResult = {
  paused: boolean; group: string; phase?: string | null; paused_group?: string | null
  groups?: PipelineGroupRuns
}
type ResumeResult = { resumed: boolean; group: string; groups?: PipelineGroupRuns }

function setup(
  getPipelineStatus: () => Promise<PipelineStatus>,
  pause: () => Promise<PauseResult>,
  resume: () => Promise<ResumeResult> = async () => ({ resumed: true, group: 'finalize' }),
) {
  const never = () => new Promise(() => {})
  const client = {
    getAugmentStatus: vi.fn(never),
    getEpistemicStatus: vi.fn(never),
    getModuleStatus: vi.fn(never),
    getDeepeningStatus: vi.fn(never),
    getKnowledgeStatus: vi.fn(never),
    getPipelineStatus: vi.fn(getPipelineStatus),
    pausePipeline: vi.fn(pause),
    resumePipeline: vi.fn(resume),
  }
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={client as unknown as ApiClient}>{children}</ApiClientProvider>
  )
  const hook = renderHook(
    ({ events }: Props) => useEnrichment('p1', {
      onError: () => {},
      pipelineEvents: events,
      enrichmentPanelVisible: false,
    }),
    { wrapper, initialProps: {} as Props },
  )
  return { ...hook, client }
}

const sse = (body: PipelineStatus) => ({ p1: { ...body, project_id: 'p1' } })

describe('useEnrichment — pause outcome (P1 review)', () => {
  it('a pause that settled the run COMPLETED leaves finalize unpaused', async () => {
    const running = status(finalize('running', 4, 5))
    let resolvePause: (r: PauseResult) => void = () => {}
    const { result, rerender } = setup(
      async () => running,
      () => new Promise<PauseResult>((r) => { resolvePause = r }),
    )
    await waitFor(() => expect(result.current.pipelineGroups.finalize?.phase).toBe('running'))
    rerender({ events: sse(running) })

    let pausing!: Promise<void>
    act(() => { pausing = result.current.handlePausePipeline('finalize') })
    // While the POST waits out the flush: PAUSING, then the settle.
    rerender({ events: sse(status(finalize('pausing', 4, 6))) })
    expect(result.current.finalizePaused).toBe(true)
    rerender({ events: sse(status(finalize('completed', 5, 8))) })
    expect(result.current.finalizePaused).toBe(false)

    await act(async () => {
      resolvePause({ paused: false, group: 'finalize', phase: 'completed', paused_group: null })
      await pausing
    })
    expect(result.current.pipelineGroups.finalize?.phase).toBe('completed')
    expect(result.current.finalizePaused).toBe(false)
  })

  it('a pause that landed marks the group paused at once', async () => {
    const running = status(finalize('running', 2, 3))
    const { result, rerender } = setup(
      async () => running,
      async () => ({ paused: true, group: 'finalize', phase: 'paused', paused_group: 'finalize' }),
    )
    await waitFor(() => expect(result.current.pipelineGroups.finalize?.phase).toBe('running'))
    rerender({ events: sse(running) })

    await act(() => result.current.handlePausePipeline('finalize'))
    expect(result.current.finalizePaused).toBe(true)
  })

  it('a poll body corrects a paused flag the SSE stream left behind', async () => {
    let body = status(finalize('paused', 2, 4))
    const { result } = setup(async () => body, async () => ({ paused: true, group: 'finalize' }))
    await waitFor(() => expect(result.current.finalizePaused).toBe(true))

    body = status(finalize('completed', 5, 8))
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.finalizePaused).toBe(false)
  })
})

function deep(phase: PipelineGroupRun['phase'], index: number, seq: number): PipelineGroupRun {
  return {
    project_id: 'p1', group: 'deep_enrichment', phase,
    current_stage: phase === 'completed' ? null : 'clustering', current_stage_index: index,
    total_stages: 5, started_at: 50, finished_at: phase === 'running' ? null : 90,
    error: null, transition_seq: seq, stage_results: {},
  }
}

const runs = (fin: PipelineGroupRun | null, de: PipelineGroupRun | null = null): PipelineGroupRuns => ({
  fast_sync: null, deep_enrichment: de, finalize: fin,
})

function deferred<T>() {
  let resolve!: (v: T) => void
  const promise = new Promise<T>((r) => { resolve = r })
  return { promise, resolve }
}

describe('useEnrichment — pause and resume answers (P1 review, second round)', () => {
  it('a poll body read before a resume does not set the paused flag back', async () => {
    // The optimistic resume cleared the flag; a poll that read the PAUSED
    // body before the resume answered after it, with the transition_seq of
    // the paused body held, so it was applied and its SYNC_PAUSED set the
    // flag again: Resume over a running run, a click answering 409.
    const paused = status(finalize('paused', 2, 4))
    const inFlight = deferred<PipelineStatus>()
    let calls = 0
    const { result } = setup(
      () => (++calls === 1 ? Promise.resolve(paused) : inFlight.promise),
      async () => ({ paused: true, group: 'finalize' }),
      async () => ({ resumed: true, group: 'finalize', groups: runs(finalize('running', 2, 5)) }),
    )
    await waitFor(() => expect(result.current.finalizePaused).toBe(true))

    let polling!: Promise<void>
    act(() => { polling = result.current.refreshStageDataFromPipeline() })
    await act(() => result.current.handleResumePipeline('finalize'))
    expect(result.current.finalizePaused).toBe(false)
    expect(result.current.pipelineGroups.finalize?.phase).toBe('running')

    await act(async () => { inFlight.resolve(paused); await polling })
    expect(result.current.finalizePaused).toBe(false)
    expect(result.current.pipelineGroups.finalize?.phase).toBe('running')
  })

  it('a pause answered with the group runs takes its flags from them', async () => {
    // A Rebuild All pause that settled deep enrichment's last stage: deep
    // completed, finalize parked PAUSED at its first stage.
    const running: PipelineStatus = { ...status(finalize('running', 0, 1)), finalize: null }
    running.deep_enrichment = deep('running', 4, 5)
    const { result } = setup(
      async () => running,
      async () => ({
        paused: false, group: 'deep_enrichment', phase: 'completed', paused_group: 'finalize',
        groups: runs(finalize('paused', 0, 3), deep('completed', 5, 8)),
      }),
    )
    await waitFor(() => expect(result.current.pipelineGroups.deep_enrichment?.phase).toBe('running'))

    await act(() => result.current.handlePausePipeline('deep_enrichment'))
    expect(result.current.deepPaused).toBe(false)
    expect(result.current.finalizePaused).toBe(true)
    expect(result.current.finalizePausedStage).toBe('atlas')
    expect(result.current.pipelineGroups.finalize?.phase).toBe('paused')
  })

  it('a pause without group runs leaves the other groups\' flags as a poll set them', async () => {
    // The optimistic update rebuilt all three flags from the state captured
    // at click time; a poll during the 30 s POST corrected one, and the
    // closure wrote the stale value back.
    let body = status(finalize('running', 2, 3))
    body.deep_enrichment = deep('paused', 2, 3)
    const post = deferred<PauseResult>()
    const { result } = setup(async () => body, () => post.promise)
    await waitFor(() => expect(result.current.deepPaused).toBe(true))

    let pausing!: Promise<void>
    act(() => { pausing = result.current.handlePausePipeline('finalize') })
    body = status(finalize('pausing', 2, 4))
    body.deep_enrichment = deep('completed', 5, 6)
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.deepPaused).toBe(false)

    await act(async () => { post.resolve({ paused: true, group: 'finalize' }); await pausing })
    expect(result.current.finalizePaused).toBe(true)
    expect(result.current.deepPaused).toBe(false)
  })

  it('a pause that settled without group runs clears the group even with no SSE frame', async () => {
    // paused: false relied on the SSE COMPLETED frame having landed first;
    // with the frame lost (an SSE reconnect) the PAUSING flag stayed.
    const running = status(finalize('running', 4, 5))
    const post = deferred<PauseResult>()
    const { result, rerender } = setup(async () => running, () => post.promise)
    await waitFor(() => expect(result.current.pipelineGroups.finalize?.phase).toBe('running'))

    let pausing!: Promise<void>
    act(() => { pausing = result.current.handlePausePipeline('finalize') })
    rerender({ events: sse(status(finalize('pausing', 4, 6))) })
    expect(result.current.finalizePaused).toBe(true)

    await act(async () => {
      post.resolve({ paused: false, group: 'finalize', phase: 'completed', paused_group: 'deep_enrichment' })
      await pausing
    })
    expect(result.current.finalizePaused).toBe(false)
    expect(result.current.deepPaused).toBe(true)
  })
})
