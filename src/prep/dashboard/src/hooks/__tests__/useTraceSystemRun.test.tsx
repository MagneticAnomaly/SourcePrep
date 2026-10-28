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
 * its config was still loading).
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

function setup(overrides: Record<string, unknown>, depOverrides: Partial<UseTraceSystemDeps> = {}) {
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
    ...depOverrides,
  }
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={client as unknown as ApiClient}>{children}</ApiClientProvider>
  )
  const { result } = renderHook(() => useTraceSystem('p1', deps), { wrapper })
  return { result, client: client as Record<string, ReturnType<typeof vi.fn>>, onError, deps }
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

  it('a Run click while the project\'s config is still loading writes no config', async () => {
    // DEFAULT_CONFIG's trace.enabled=false is the placeholder's, not the project's.
    const runPipelineAll = vi.fn(async () => ({ started: true, group: 'all' }))
    const updateProject = vi.fn(async () => ({}))
    const { result, deps } = setup({ runPipelineAll, updateProject }, {
      projectConfig: { trace: { enabled: false } } as unknown as ProjectConfig,
      configLoadedFor: null,
    })

    await act(async () => { await result.current.handleRunAll() })

    expect(updateProject).not.toHaveBeenCalled()
    expect(deps.setProjectConfig).not.toHaveBeenCalled()
    expect(deps.setConfigDirty).not.toHaveBeenCalled()
    expect(runPipelineAll).toHaveBeenCalledWith('p1')
  })
})
