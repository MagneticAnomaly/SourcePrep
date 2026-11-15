/**
 * Phase 145 M1 follow-up P2 — the completion refresh cannot rewind a finished group.
 *
 * SCORECARD_uat_m1_2026-10-18 D1/D5/A2, through the real hook and reducer
 * with only the API client stubbed: finalize completes by SSE, the hook's
 * completion refresh fires, and the daemon answers it with the body it cached
 * while atlas was still running. The panel must keep the completed run, and
 * none of that body's derived flags (finalize running, current stage, stage
 * statuses) may land either. A late SSE event older than a poll is dropped
 * the same way.
 *
 * `cleanup` is called by hand: vitest.config.ts sets `globals: false`.
 */
import type { ReactNode } from 'react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { renderHook, act, waitFor, cleanup } from '@testing-library/react'
import {
  ApiClientProvider,
  type ApiClient,
  type PipelineGroupRun,
  type PipelineStatus,
} from '@prep/ui'
import { useEnrichment } from '../useEnrichment'

afterEach(cleanup)

const FIN = ['atlas', 'rules', 'concepts', 'audit', 'antibodies']

function finalize(phase: PipelineGroupRun['phase'], index: number): PipelineGroupRun {
  const settled = phase === 'completed'
  return {
    project_id: 'p1', group: 'finalize', phase,
    current_stage: settled ? null : FIN[index], current_stage_index: index,
    total_stages: 5, started_at: 100, finished_at: settled ? 200 : null, error: null,
    stage_results: Object.fromEntries(FIN.slice(0, index).map((s) => [s, 'completed'])),
  }
}

function status(fin: PipelineGroupRun, atlasProgress: number): PipelineStatus {
  return {
    fast_sync: null, deep_enrichment: null, finalize: fin,
    stages: { atlas: { exists: true, progress_current: atlasProgress, progress_total: 3 } } as unknown as PipelineStatus['stages'],
    any_running: fin.phase === 'running',
  }
}

type Props = { events?: Record<string, PipelineStatus & { project_id: string }> }

function setup(getPipelineStatus: () => Promise<PipelineStatus>) {
  const never = () => new Promise(() => {})
  const client = {
    getAugmentStatus: vi.fn(never),
    getEpistemicStatus: vi.fn(never),
    getModuleStatus: vi.fn(never),
    getDeepeningStatus: vi.fn(never),
    getKnowledgeStatus: vi.fn(never),
    getPipelineStatus: vi.fn(getPipelineStatus),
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

describe('useEnrichment — P2 stale status bodies', () => {
  it('the completion refresh served a pre-completion body leaves the group completed (D1)', async () => {
    // What the daemon's cache held: atlas at 67%, finalize running.
    const cachedWhileRunning = status(finalize('running', 0), 2)
    const { result, rerender, client } = setup(async () => cachedWhileRunning)
    await waitFor(() => expect(result.current.pipelineGroups.finalize?.phase).toBe('running'))
    rerender({ events: sse(cachedWhileRunning) })

    // finalize completes; the SSE arrives, and the hook fires its refresh.
    rerender({ events: sse(status(finalize('completed', 5), 3)) })
    await waitFor(() => expect(client.getPipelineStatus).toHaveBeenCalledTimes(2))
    await act(async () => { await Promise.resolve() })

    expect(result.current.pipelineGroups.finalize?.phase).toBe('completed')
    expect(result.current.finalizeRunning).toBe(false)
    expect(result.current.finalizeCurrentStage).toBeUndefined()
    expect(result.current.finalizePhase).toBe('completed')
  })

  it('a poll body whose stage index went backwards is dropped', async () => {
    let body = status(finalize('running', 0), 1)
    const { result, rerender } = setup(async () => body)
    await waitFor(() => expect(result.current.pipelineGroups.finalize?.current_stage).toBe('atlas'))

    rerender({ events: sse(status(finalize('running', 1), 3)) })
    expect(result.current.finalizeCurrentStage).toBe('rules')

    // Cached before the SSE: atlas still running, at an earlier progress.
    body = status(finalize('running', 0), 0)
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.pipelineGroups.finalize?.current_stage).toBe('rules')
    expect(result.current.finalizeCurrentStage).toBe('rules')
    expect(result.current.atlasStatus?.progress_current).toBe(1)

    // A fresh body still lands.
    body = status(finalize('running', 2), 3)
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.pipelineGroups.finalize?.current_stage).toBe('concepts')
  })

  it('an SSE event older than the last poll is dropped', async () => {
    let body = status(finalize('running', 3), 3)
    const { result, rerender } = setup(async () => body)
    await waitFor(() => expect(result.current.pipelineGroups.finalize?.phase).toBe('running'))
    rerender({ events: sse(status(finalize('running', 3), 3)) })

    // A poll overtakes the SSE stream and sees the run completed.
    body = status(finalize('completed', 5), 3)
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.pipelineGroups.finalize?.phase).toBe('completed')

    // The SSE event emitted before completion arrives afterwards.
    rerender({ events: sse(status(finalize('running', 4), 3)) })
    expect(result.current.pipelineGroups.finalize?.phase).toBe('completed')
    expect(result.current.finalizeRunning).toBe(false)
  })
})

describe('useEnrichment — P2 tidy-up: bodies the daemon marked superseded', () => {
  it('a superseded poll body does not empty a slot SSE has filled', async () => {
    // Before the run: an empty finalize slot.
    const preStart: PipelineStatus = { ...status(finalize('running', 0), 1), finalize: null, any_running: false }
    let body: PipelineStatus = preStart
    const { result, rerender } = setup(async () => body)
    await waitFor(() => expect(result.current.pipelineGroups.finalize).toBeNull())

    // The run starts; SSE says so before the next build can land.
    rerender({ events: sse(status(finalize('running', 0), 1)) })
    expect(result.current.pipelineGroups.finalize?.phase).toBe('running')

    // The poll's build overran its wait: the daemon served the pre-start body, marked.
    body = { ...preStart, snapshot_superseded: true }
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.pipelineGroups.finalize?.phase).toBe('running')
    expect(result.current.finalizeRunning).toBe(true)

    // An unmarked body with an empty slot is the slot really emptying.
    body = preStart
    await act(() => result.current.refreshStageDataFromPipeline())
    expect(result.current.pipelineGroups.finalize).toBeNull()
  })
})

describe('useEnrichment — completion side effects survive a dropped SSE event', () => {
  it('the completion SSE after a dropped one still fires FINALIZE_COMPLETED and onFinalizeCompleted', async () => {
    // A poll overtakes the SSE stream; the SSE event emitted before the
    // completion is dropped as stale. The transition checks compare SSE
    // events with each other, so the completion event that follows must
    // still run the completion refreshes and callbacks.
    let body = status(finalize('running', 3), 3)
    const onFinalizeCompleted = vi.fn()
    const never = () => new Promise(() => {})
    const client = {
      getAugmentStatus: vi.fn(never), getEpistemicStatus: vi.fn(never),
      getModuleStatus: vi.fn(never), getDeepeningStatus: vi.fn(never),
      getKnowledgeStatus: vi.fn(never),
      getPipelineStatus: vi.fn(async () => body),
    }
    const wrapper = ({ children }: { children: ReactNode }) => (
      <ApiClientProvider client={client as unknown as ApiClient}>{children}</ApiClientProvider>
    )
    const { result, rerender } = renderHook(
      ({ events }: Props) => useEnrichment('p1', {
        onError: () => {}, pipelineEvents: events, enrichmentPanelVisible: false, onFinalizeCompleted,
      }),
      { wrapper, initialProps: {} as Props },
    )
    await waitFor(() => expect(result.current.pipelineGroups.finalize?.phase).toBe('running'))
    rerender({ events: sse(status(finalize('running', 3), 3)) })

    body = status(finalize('completed', 5), 3)
    await act(() => result.current.refreshStageDataFromPipeline())
    rerender({ events: sse(status(finalize('running', 4), 3)) }) // dropped: older than the poll
    expect(onFinalizeCompleted).not.toHaveBeenCalled()

    const pollsBefore = client.getPipelineStatus.mock.calls.length
    rerender({ events: sse(status(finalize('completed', 5), 3)) })
    expect(onFinalizeCompleted).toHaveBeenCalledTimes(1)
    expect(client.getPipelineStatus.mock.calls.length).toBe(pollsBefore + 1) // the completion refresh
    expect(result.current.finalizeRunning).toBe(false)
  })
})
