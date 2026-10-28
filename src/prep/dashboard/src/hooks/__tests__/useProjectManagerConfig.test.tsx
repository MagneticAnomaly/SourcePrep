/**
 * The selected project's config, as App composes it: useProjectManager, then
 * useHydrationController (whose refs App fills in after it runs), then
 * useTraceSystem, and App's debounced project-config autosave
 * (App.tsx, "Settings v2: Project autosave wiring"), copied below.
 *
 * Production builds (the daemon-served /ui and the Tauri app) never loaded a
 * project's config: App passed the hydration controller's signal into
 * useProjectManager before the controller ran, and the controller aborts that
 * signal during render on every selection change, so the self-hydrate effect
 * dropped every getProject answer. React.StrictMode's dev double render hid
 * it. Settings then showed DEFAULT_CONFIG for every project, and a Run click
 * (ensureTraceEnabled saw the placeholder's trace.enabled=false) marked the
 * config dirty, so the autosave wrote DEFAULT_CONFIG over the project.
 * These tests render without StrictMode.
 *
 * The stub server merges a PUT into its store the way crud.py does (top-level
 * keys replace, trace is deep-merged) and records every write.
 *
 * `cleanup` is called by hand: vitest.config.ts sets `globals: false`.
 */
import type { ReactNode } from 'react'
import { useEffect, useRef, useState } from 'react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { renderHook, act, cleanup } from '@testing-library/react'
import { ApiClientProvider, type ApiClient, type ProjectConfig, type ProjectListItem } from '@prep/ui'
import { useProjectManager } from '../useProjectManager'
import { useHydrationController } from '../useHydrationController'
import { useTraceSystem } from '../useTraceSystem'

type Config = Record<string, unknown>

const CONFIGS: Record<string, Config> = {
  A: {
    include_globs: ['a/**'], exclude_globs: ['a/vendor/**'], max_file_bytes: 111, use_gitignore: false,
    trace: { enabled: true }, auto_rebuild: { enabled: true, debounce_ms: 1111 },
  },
  B: {
    include_globs: ['src/**/*.rs'], exclude_globs: ['target/**'], max_file_bytes: 222, use_gitignore: false,
    trace: { enabled: true }, auto_rebuild: { enabled: true, debounce_ms: 2222 },
  },
}

/** getProject takes `delays[id]` ms; the answer is read when the request is made. */
function makeServer(delays: Record<string, number> = {}, configs: Record<string, Config> = CONFIGS) {
  const store: Record<string, Config> = JSON.parse(JSON.stringify(configs))
  const item = (id: string): ProjectListItem => ({
    id, name: id, path: `/tmp/${id}`, mode: 'standalone',
    created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
    activity_status: 'active', config: JSON.parse(JSON.stringify(store[id])),
  } as unknown as ProjectListItem)
  const writes: Array<[string, Config]> = []
  const fns: Record<string, unknown> = {
    listProjects: vi.fn(async () => ({ projects: Object.keys(store).map(item), total: Object.keys(store).length })),
    getProject: vi.fn((id: string) => {
      const answer = { project: item(id) }
      return new Promise((resolve) => setTimeout(() => resolve(answer), delays[id] ?? 0))
    }),
    getProjectStatus: vi.fn(async () => ({ building: false, stale: false, index: { exists: true, total_chunks: 1 } })),
    updateProject: vi.fn(async (id: string, req: { config: Config }) => {
      writes.push([id, JSON.parse(JSON.stringify(req.config))])
      const old = store[id]
      const merged: Config = { ...old, ...req.config }
      if (req.config.trace) merged.trace = { ...(old.trace as object), ...(req.config.trace as object) }
      store[id] = merged
      return { project: item(id) }
    }),
    runPipelineAll: vi.fn(async () => ({ started: true })),
  }
  // Every other method the hooks' effects touch resolves to an empty object.
  const client = new Proxy(fns, {
    get(target, key: string) {
      if (!(key in target)) target[key] = vi.fn(async () => ({}))
      return target[key]
    },
  }) as unknown as ApiClient
  return { client, store, writes }
}

function useAppOrder() {
  // App.tsx: this ref is filled in after useHydrationController runs.
  const hydrationIsHydratingRef = useRef(false)
  const pm = useProjectManager({ onError: () => {}, isHydrating: hydrationIsHydratingRef.current })
  const hydration = useHydrationController(pm.selectedProjectId)
  hydrationIsHydratingRef.current = hydration.isHydrating
  const trace = useTraceSystem(pm.selectedProjectId, {
    projectConfig: pm.projectConfig,
    setProjectConfig: pm.setProjectConfig as (c: ProjectConfig) => void,
    setConfigDirty: pm.setConfigDirty,
    resetDeepAnalysisStatus: () => {},
    refreshStatus: () => {},
    onResetSearch: () => {},
    onError: () => {},
    findActiveTask: () => undefined,
    signal: hydration.signal,
    isHydrating: hydration.isHydrating,
  })
  // ── App.tsx project-config autosave ──
  const { configDirty, selectedProjectId, handleSaveConfig } = pm
  const [, setProjectSaving] = useState(false)
  useEffect(() => {
    if (!configDirty || !selectedProjectId) return
    const t = window.setTimeout(() => {
      setProjectSaving(true)
      void handleSaveConfig().finally(() => setProjectSaving(false))
    }, 500)
    return () => window.clearTimeout(t)
  }, [configDirty, selectedProjectId, handleSaveConfig])
  return { pm, trace }
}

/** Let effects, promises, retries and debounces run. */
const settle = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

async function mount(delays: Record<string, number> = {}, configs?: Record<string, Config>) {
  const srv = makeServer(delays, configs)
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={srv.client}>{children}</ApiClientProvider>
  )
  const h = renderHook(() => useAppOrder(), { wrapper })
  await act(async () => { await h.result.current.pm.refreshProjects() })
  await settle(1000)
  return { ...srv, h }
}

beforeEach(() => { vi.useFakeTimers() })
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('useProjectManager — config load in App\'s hook order', () => {
  it('loads the selected project\'s config, on the first selection and after a switch', async () => {
    const { h } = await mount()
    expect(h.result.current.pm.selectedProjectId).toBe('A')
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['a/**'])
    expect(h.result.current.pm.projectConfig.auto_rebuild).toEqual({ enabled: true, debounce_ms: 1111 })

    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(1000)
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['src/**/*.rs'])
    expect(h.result.current.pm.projectConfig.exclude_globs).toEqual(['target/**'])
  })

  it('a switch drops the late config answer of the project it left', async () => {
    // A's config takes 800 ms: B, back to A, then B again before A answers.
    const { h } = await mount({ A: 800, B: 10 })
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(100)
    act(() => h.result.current.pm.setSelectedProjectId('A'))
    await settle(100)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(1000)
    expect(h.result.current.pm.selectedProjectId).toBe('B')
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['src/**/*.rs'])
  })

  it('a Run click on a project with trace on writes no config', async () => {
    const { h, writes, store } = await mount()
    await act(async () => { await h.result.current.trace.handleRunAll() })
    await settle(1000)
    expect(writes).toEqual([])
    expect(store.A).toEqual(CONFIGS.A)
  })
})
