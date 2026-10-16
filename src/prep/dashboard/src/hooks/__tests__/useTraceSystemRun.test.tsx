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
import { ApiClientError, ApiClientProvider, type ApiClient, type ProjectConfig } from '@prep/ui'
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
  const { result } = renderHook(() => useTraceSystem('p1', deps), { wrapper })
  return { result, client: client as Record<string, ReturnType<typeof vi.fn>>, onError }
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
