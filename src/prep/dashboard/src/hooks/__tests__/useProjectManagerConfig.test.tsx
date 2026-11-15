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
 * These tests render without StrictMode and still pass the controller's
 * signal in as App did, so a hook that read it again fails them; App itself
 * no longer passes it (pinned below).
 *
 * A pending autosave was a bare configDirty flag that a switch did not clear,
 * and the debounce saved whatever config was loaded to whatever was selected:
 * an edit (or a Run click) followed by a switch inside 500 ms was lost, or
 * saved DEFAULT_CONFIG over the next project when its config was slow to
 * load, and an edit made while it loaded saved the placeholder. The pending
 * save is now bound to its project and flushed to it on a switch, and nothing
 * edits or saves the placeholder (configLoadedFor).
 *
 * The stub server merges a PUT into its store the way crud.py does (top-level
 * keys replace; trace, auto_config, advanced and auto_rebuild are
 * deep-merged; auto-run is refused for a reverse_engineer project, and
 * switching into one turns it off) and records every write it accepts, as
 * JSON (a key sent as undefined is not sent).
 *
 * `cleanup` is called by hand: vitest.config.ts sets `globals: false`.
 */
import type { ReactNode } from 'react'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { useEffect, useRef, useState } from 'react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { renderHook, render, act, cleanup, fireEvent } from '@testing-library/react'
import { ApiClientProvider, type ApiClient, type ProjectConfig, type ProjectListItem } from '@prep/ui'
import { useProjectManager, type UseProjectManagerDeps } from '../useProjectManager'
import { useHydrationController } from '../useHydrationController'
import { useTraceSystem } from '../useTraceSystem'
import { useDeepAnalysis } from '../useDeepAnalysis'
import { TraceIndexingPage } from '../../components/settings/v2/pages/TraceIndexing'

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
  const globalUi: Config = {}
  const fns: Record<string, unknown> = {
    listProjects: vi.fn(async () => ({ projects: Object.keys(store).map(item), total: Object.keys(store).length })),
    getProject: vi.fn((id: string) => {
      const answer = { project: item(id) }
      return new Promise((resolve) => setTimeout(() => resolve(answer), delays[id] ?? 0))
    }),
    getProjectStatus: vi.fn(async () => ({ building: false, stale: false, index: { exists: true, total_chunks: 1 } })),
    updateProject: vi.fn(async (id: string, req: { config: Config }) => {
      const old = store[id]
      if (!old) throw new Error('Project not found.')
      const config: Config = JSON.parse(JSON.stringify(req.config))
      const mode = config.pipeline_mode ?? old.pipeline_mode
      if (mode === 'reverse_engineer' && (config.auto_rebuild as { enabled?: boolean } | undefined)?.enabled) {
        throw new Error('A reverse-engineering project does not rebuild itself.')
      }
      writes.push([id, JSON.parse(JSON.stringify(config))])
      if (mode === 'reverse_engineer') {
        config.auto_rebuild = { ...(old.auto_rebuild as object), ...(config.auto_rebuild as object), enabled: false }
      }
      const merged: Config = { ...old, ...config }
      for (const key of ['trace', 'auto_config', 'advanced', 'auto_rebuild']) {
        if (config[key]) merged[key] = { ...(old[key] as object), ...(config[key] as object) }
      }
      store[id] = merged
      return { project: item(id) }
    }),
    deleteProject: vi.fn(async (id: string) => { delete store[id]; return {} }),
    runPipelineAll: vi.fn(async () => ({ started: true })),
    // ui_config: every schedule edit also writes the global default.
    getGlobalConfig: vi.fn(async () => JSON.parse(JSON.stringify(globalUi))),
    updateGlobalConfig: vi.fn(async (patch: Config) => { Object.assign(globalUi, patch); return {} }),
  }
  // Every other method the hooks' effects touch resolves to an empty object.
  const client = new Proxy(fns, {
    get(target, key: string) {
      if (!(key in target)) target[key] = vi.fn(async () => ({}))
      return target[key]
    },
  }) as unknown as ApiClient
  return { client, store, writes, globalUi }
}

function useAppOrder(onError: (msg: string) => void) {
  // App.tsx: these refs are filled in after useHydrationController runs.
  // App no longer hands useProjectManager the controller's signal (its deps
  // have no `signal`), but this composition still does, as App did before
  // the fix: a hook that went back to reading it would get the signal the
  // controller aborts during the switch render, and every test below that
  // waits for a config to load would fail.
  const hydrationSignalRef = useRef<AbortSignal | undefined>(undefined)
  const hydrationIsHydratingRef = useRef(false)
  const pm = useProjectManager({
    onError,
    signal: hydrationSignalRef.current,
    isHydrating: hydrationIsHydratingRef.current,
  } as UseProjectManagerDeps)
  const hydration = useHydrationController(pm.selectedProjectId)
  hydrationSignalRef.current = hydration.signal
  hydrationIsHydratingRef.current = hydration.isHydrating
  const trace = useTraceSystem(pm.selectedProjectId, {
    projectConfig: pm.projectConfig,
    setProjectConfig: pm.setProjectConfig as (c: ProjectConfig) => void,
    setConfigDirty: pm.setConfigDirty,
    configLoadedFor: pm.configLoadedFor,
    trackConfigWrite: pm.trackConfigWrite,
    resetDeepAnalysisStatus: () => {},
    refreshStatus: () => {},
    onResetSearch: () => {},
    onError: () => {},
    findActiveTask: () => undefined,
    signal: hydration.signal,
    isHydrating: hydration.isHydrating,
  })
  const deep = useDeepAnalysis(pm.selectedProjectId, {
    projectConfig: pm.projectConfig,
    configLoadedFor: pm.configLoadedFor,
    setProjectConfig: pm.setProjectConfig,
  })
  // ── App.tsx project-config autosave ──
  const { configDirty, configEditRev, selectedProjectId, configLoadedFor, handleSaveConfig } = pm
  const [, setProjectSaving] = useState(false)
  useEffect(() => {
    if (!configDirty || !selectedProjectId || configLoadedFor !== selectedProjectId) return
    const t = window.setTimeout(() => {
      setProjectSaving(true)
      void handleSaveConfig().finally(() => setProjectSaving(false))
    }, 500)
    return () => window.clearTimeout(t)
  }, [configDirty, configEditRev, selectedProjectId, configLoadedFor, handleSaveConfig])
  return { pm, trace, deep }
}

/** Let effects, promises, retries and debounces run. */
const settle = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

async function mount(delays: Record<string, number> = {}, configs?: Record<string, Config>) {
  const srv = makeServer(delays, configs)
  const onError = vi.fn()
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={srv.client}>{children}</ApiClientProvider>
  )
  const h = renderHook(() => useAppOrder(onError), { wrapper })
  await act(async () => { await h.result.current.pm.refreshProjects() })
  await settle(1000)
  return { ...srv, h, onError }
}

/** Edit the selected project's include globs, as the Sources page does. */
const editGlobs = (h: Awaited<ReturnType<typeof mount>>['h'], globs: string[]) =>
  act(() => h.result.current.pm.handleProjectConfigChange({ ...h.result.current.pm.projectConfig, include_globs: globs }))

/** From here on each PUT lands, and is applied, `ms` after it is sent: the
 *  daemon runs a GET alongside a PUT, and answers it from before the PUT. */
function landPutsAfter(client: ApiClient, ms: number) {
  const put = vi.mocked(client.updateProject).getMockImplementation()!
  vi.mocked(client.updateProject).mockImplementation((id, req) => new Promise((resolve, reject) => {
    setTimeout(() => { put(id, req).then(resolve, reject) }, ms)
  }))
}

const TRACE_OFF = { ...CONFIGS, A: { ...CONFIGS.A, trace: { enabled: false } } }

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

  it('a config load that fails is retried, as the status load is', async () => {
    // Until the config lands the project pages show a loading state and take
    // no edit, so one timeout (the daemon busy with pipeline work) left them
    // stuck until the user switched away and back.
    const { h, client } = await mount()
    const getProject = vi.mocked(client.getProject)
    getProject
      .mockImplementationOnce(async () => { throw new Error('timed out') })
      .mockImplementationOnce(async () => { throw new Error('timed out') })
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(1000)
    expect(h.result.current.pm.configLoadedFor).toBeNull()
    await settle(6000)
    expect(getProject.mock.calls.filter(([id]) => id === 'B')).toHaveLength(3)
    expect(h.result.current.pm.configLoadedFor).toBe('B')
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['src/**/*.rs'])
  })

  it('a config load that keeps failing says so, and where to retry it', async () => {
    const { h, client, onError } = await mount()
    vi.mocked(client.getProject).mockImplementation(async () => { throw new Error('timed out') })
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(10000)
    expect(h.result.current.pm.configLoadedFor).toBeNull()
    expect(h.result.current.pm.configLoadFailed).toBe(true)
    expect(onError).toHaveBeenCalledTimes(1)
    expect(onError.mock.calls[0][0]).toMatch(/settings/i)
    // The project pages' Retry (settings/v2/pages); App selects with the
    // bare setter, so selecting the selected project again does nothing.
    expect(onError.mock.calls[0][0]).toMatch(/Open Settings to retry/)
  })

  it('a config load that kept failing is loaded again on a retry', async () => {
    // The toast said "Select it again to retry": re-selecting the selected
    // project is a no-op, so the pages stayed on their loading state.
    const { h, client } = await mount()
    const getProject = vi.mocked(client.getProject)
    const answer = getProject.getMockImplementation()!
    getProject.mockImplementation(async () => { throw new Error('timed out') })
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(10000)
    expect(h.result.current.pm.configLoadFailed).toBe(true)
    getProject.mockImplementation(answer)
    act(() => h.result.current.pm.retryConfigLoad())
    expect(h.result.current.pm.configLoadFailed).toBe(false)
    await settle(1000)
    expect(h.result.current.pm.configLoadedFor).toBe('B')
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['src/**/*.rs'])
  })

  it('a retry once the config is loaded loads nothing', async () => {
    const { h, client } = await mount()
    const loads = vi.mocked(client.getProject).mock.calls.length
    editGlobs(h, ['edited/**'])
    act(() => h.result.current.pm.retryConfigLoad())
    await settle(1000)
    expect(vi.mocked(client.getProject).mock.calls).toHaveLength(loads)
    expect(h.result.current.pm.configLoadedFor).toBe('A')
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['edited/**'])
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

  it('the next project never shows the previous project\'s deep-analysis schedule', async () => {
    const configs = {
      A: { ...CONFIGS.A, deep_analysis_schedule: { mode: 'scheduled', frequency: 'daily', hour: 5 } },
      B: { ...CONFIGS.B, deep_analysis_schedule: { mode: 'auto', frequency: 'monthly', hour: 23 } },
    }
    const { h } = await mount({ B: 900 }, configs)
    expect(h.result.current.deep.deepAnalysisSchedule).toMatchObject({ mode: 'scheduled', hour: 5 })
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    expect(h.result.current.deep.deepAnalysisSchedule).not.toMatchObject({ mode: 'scheduled' })
    await settle(100)
    expect(h.result.current.deep.deepAnalysisSchedule).not.toMatchObject({ mode: 'scheduled' })
    await settle(1000)
    expect(h.result.current.deep.deepAnalysisSchedule).toMatchObject({ mode: 'auto', frequency: 'monthly', hour: 23 })
  })

  it('while the next project\'s config loads, its schedule shows no global default and takes no edit', async () => {
    // Every schedule edit also writes the global default, so the global is
    // the schedule of whichever project was edited last: shown as the next
    // project's while its config loaded, an edit there saved the previous
    // project's mode, frequency and hour over the next project's own.
    const configs = {
      A: { ...CONFIGS.A, deep_analysis_schedule: { mode: 'scheduled', frequency: 'daily', hour: 5 } },
      B: { ...CONFIGS.B, deep_analysis_schedule: { mode: 'auto', frequency: 'monthly', hour: 23 } },
    }
    const { h, store, globalUi } = await mount({ B: 1500 }, configs)
    act(() => h.result.current.deep.setDeepAnalysisSchedule((prev) => ({ ...prev, hour: 6 })))
    await settle(600)
    expect(store.A.deep_analysis_schedule).toMatchObject({ mode: 'scheduled', frequency: 'daily', hour: 6 })
    expect(globalUi.deep_analysis).toMatchObject({ mode: 'scheduled', frequency: 'daily', hour: 6 })

    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(300)
    expect(h.result.current.deep.deepAnalysisSchedule).not.toMatchObject({ mode: 'scheduled' })
    act(() => h.result.current.deep.setDeepAnalysisSchedule((prev) => ({ ...prev, budget_enabled: true })))
    await settle(2000)
    expect(store.B.deep_analysis_schedule).toEqual({ mode: 'auto', frequency: 'monthly', hour: 23 })
    expect(h.result.current.deep.deepAnalysisSchedule).toMatchObject({ mode: 'auto', frequency: 'monthly', hour: 23 })
  })

  it('a Run click on a project with trace on writes no config', async () => {
    const { h, writes, store } = await mount()
    await act(async () => { await h.result.current.trace.handleRunAll() })
    await settle(1000)
    expect(writes).toEqual([])
    expect(store.A).toEqual(CONFIGS.A)
  })

  it('App\'s project autosave is the one composed here', () => {
    const app = readFileSync(resolve(__dirname, '../../App.tsx'), 'utf-8')
    expect(app).toContain(
      '}, [configDirty, configEditRev, selectedProjectId, configLoadedFor, handleSaveConfig])',
    )
  })

  it('App hands useTraceSystem the config-write tracking', () => {
    const app = readFileSync(resolve(__dirname, '../../App.tsx'), 'utf-8')
    const call = app.match(/useTraceSystem\(selectedProjectId, \{([\s\S]*?)\n {2}\}\)/)
    expect(call).not.toBeNull()
    expect(call![1]).toMatch(/\btrackConfigWrite\b/)
  })

  it('App hands useProjectManager no hydration signal', () => {
    const app = readFileSync(resolve(__dirname, '../../App.tsx'), 'utf-8')
    const call = app.match(/useProjectManager\(\{([\s\S]*?)\n {2}\}\)/)
    expect(call).not.toBeNull()
    expect(call![1]).not.toMatch(/\bsignal\b/)
  })
})

type PM = ReturnType<typeof useProjectManager>

describe('useProjectManager — the toggles change the selected project\'s own config', () => {
  // Phase 145 review (dash-1): handleSetAutoBuild compared the project with
  // selectedProject, read from the render its callback was made in; its deps
  // never named the selection, so that was the first render's null. The
  // toggle reached the server, but the loaded config kept the old
  // auto_rebuild.enabled, and the next Settings edit saved it back.
  // handleToggleActive, handleToggleStar and handleCyclePriority had the
  // same stale check.
  it('an auto-run toggle then a Settings edit keeps auto-run off', async () => {
    const { h, store } = await mount()
    act(() => { void h.result.current.pm.handleSetAutoBuild('A', false) })
    await settle(100)
    expect(h.result.current.pm.projectConfig.auto_rebuild.enabled).toBe(false)
    editGlobs(h, ['edited/**'])
    await settle(1000)
    expect(store.A).toMatchObject({ include_globs: ['edited/**'], auto_rebuild: { enabled: false, debounce_ms: 1111 } })
    expect(h.result.current.pm.projectConfig.auto_rebuild.enabled).toBe(false)
  })

  it.each<[string, (pm: PM) => unknown, Partial<ProjectConfig>]>([
    ['Serve over MCP', (pm) => pm.handleToggleActive('A', false), { active: false }],
    ['star', (pm) => pm.handleToggleStar('A', true), { is_starred: true, priority_level: 'boost' }],
    ['priority cycle', (pm) => pm.handleCyclePriority('A'), { is_starred: true, priority_level: 'boost' }],
    ['priority', (pm) => pm.handleSetPriority('A', 'exclusive'), { is_starred: true, priority_level: 'exclusive' }],
  ])('a %s toggle shows on the loaded config', async (_, toggle, shown) => {
    const { h } = await mount()
    act(() => { void toggle(h.result.current.pm) })
    await settle(100)
    expect(h.result.current.pm.projectConfig).toMatchObject(shown)
  })

  it('a toggle while the project\'s config loads leaves the placeholder alone, and the loaded config shows it', async () => {
    // The daemon runs a GET alongside a PUT: the load already out answered
    // with the old auto-run, as loaded and clean, and the next edit saved it
    // back. Auto-run goes on here, so a patched placeholder (auto-run off,
    // DEFAULT_CONFIG) would show it.
    const configs = { ...CONFIGS, B: { ...CONFIGS.B, auto_rebuild: { enabled: false, debounce_ms: 2222 } } }
    const { h, store } = await mount({ B: 800 }, configs)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(100)
    act(() => { void h.result.current.pm.handleSetAutoBuild('B', true) })
    await settle(100)
    expect(h.result.current.pm.configLoadedFor).toBeNull()
    expect(h.result.current.pm.projectConfig.auto_rebuild).toEqual({ enabled: false, debounce_ms: 5000 })
    expect(store.B.auto_rebuild).toEqual({ enabled: true, debounce_ms: 2222 })
    await settle(2000)
    expect(h.result.current.pm.configLoadedFor).toBe('B')
    expect(h.result.current.pm.projectConfig.auto_rebuild).toEqual({ enabled: true, debounce_ms: 2222 })
    editGlobs(h, ['edited/**'])
    await settle(1000)
    expect(store.B).toMatchObject({ include_globs: ['edited/**'], auto_rebuild: { enabled: true, debounce_ms: 2222 } })
  })
})

describe('useProjectManager — a toggle whose write fails puts the loaded config back', () => {
  // Phase 145 review: since the toggles change the loaded config (dash-1),
  // one whose write failed or was refused left its value there; only the
  // project list was refreshed. A refused auto-run toggle on a
  // reverse_engineer project kept Auto on, and every Settings save after it
  // sent auto-run on and was refused too, so no edit was saved.
  const SET = {
    ...CONFIGS,
    A: { ...CONFIGS.A, active: true, pipeline_mode: 'production', is_starred: false, priority_level: 'none' },
  }

  it('a refused auto-run toggle on a reverse_engineer project leaves auto-run off, and the next edit is saved', async () => {
    const configs = {
      ...CONFIGS,
      A: { ...CONFIGS.A, pipeline_mode: 'reverse_engineer', auto_rebuild: { enabled: false, debounce_ms: 1111 } },
    }
    const { h, store, onError } = await mount({}, configs)
    act(() => { void h.result.current.pm.handleSetAutoBuild('A', true) })
    await settle(100)
    expect(onError).toHaveBeenCalledTimes(1)
    expect(h.result.current.pm.projectConfig.auto_rebuild.enabled).toBe(false)
    editGlobs(h, ['edited/**'])
    await settle(1000)
    expect(store.A).toMatchObject({ include_globs: ['edited/**'], auto_rebuild: { enabled: false } })
    expect(onError).toHaveBeenCalledTimes(1)
  })

  it.each<[string, (pm: PM) => unknown, Partial<ProjectConfig>]>([
    ['Serve over MCP', (pm) => pm.handleToggleActive('A', false), { active: true }],
    ['auto-run', (pm) => pm.handleSetAutoBuild('A', false), { auto_rebuild: { enabled: true, debounce_ms: 1111 } }],
    ['pipeline profile', (pm) => pm.handleSetPipelineMode('A', 'reverse_engineer'),
      { pipeline_mode: 'production', auto_rebuild: { enabled: true, debounce_ms: 1111 } }],
    ['star', (pm) => pm.handleToggleStar('A', true), { is_starred: false, priority_level: 'none' }],
    ['priority cycle', (pm) => pm.handleCyclePriority('A'), { is_starred: false, priority_level: 'none' }],
    ['priority', (pm) => pm.handleSetPriority('A', 'exclusive'), { is_starred: false, priority_level: 'none' }],
  ])('a %s toggle whose write fails, then a Settings edit', async (_, toggle, before) => {
    const { h, client, store, onError } = await mount({}, SET)
    vi.mocked(client.updateProject).mockRejectedValueOnce(new Error('Network error'))
    act(() => { void toggle(h.result.current.pm) })
    await settle(100)
    expect(onError).toHaveBeenCalledTimes(1)
    expect(h.result.current.pm.projectConfig).toMatchObject(before)
    editGlobs(h, ['edited/**'])
    await settle(1000)
    expect(store.A).toMatchObject({ ...before, include_globs: ['edited/**'] })
  })

  it('a failed take of exclusive by another project gives the selected one its exclusive back', async () => {
    const configs = { ...SET, A: { ...SET.A, is_starred: true, priority_level: 'exclusive' } }
    const { h, client } = await mount({}, configs)
    vi.mocked(client.updateProject).mockRejectedValueOnce(new Error('Network error'))
    act(() => { void h.result.current.pm.handleSetPriority('B', 'exclusive') })
    await settle(100)
    expect(h.result.current.pm.projectConfig).toMatchObject({ is_starred: true, priority_level: 'exclusive' })
  })
})

describe('useProjectManager — a config load waits for every write made before its answer', () => {
  // Phase 145 review: the load read its count of the project's writes after
  // waiting for the writes in flight, so one made during that wait was in
  // neither. Its GET ran alongside that write, the count had not moved, and
  // the answer from before the write loaded as clean: the next Settings
  // edit saved it back over the toggle or the Run click.
  it('back on a project whose save is in flight, an auto-run toggle while it reloads', async () => {
    const { h, client, store } = await mount({ A: 300 })
    landPutsAfter(client, 500)
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    act(() => h.result.current.pm.setSelectedProjectId('A'))
    await settle(100)
    expect(h.result.current.pm.configLoadedFor).toBeNull()
    act(() => { void h.result.current.pm.handleSetAutoBuild('A', false) })
    await settle(2000)
    expect(store.A).toMatchObject({ include_globs: ['edited/**'], auto_rebuild: { enabled: false } })
    expect(h.result.current.pm.configLoadedFor).toBe('A')
    expect(h.result.current.pm.projectConfig).toMatchObject({ include_globs: ['edited/**'], auto_rebuild: { enabled: false } })
    editGlobs(h, ['again/**'])
    await settle(1500)
    expect(store.A).toMatchObject({ include_globs: ['again/**'], auto_rebuild: { enabled: false } })
  })

  it('back on a trace-off project whose save is in flight, a Run click while it reloads', async () => {
    const { h, client, store } = await mount({ A: 300 }, TRACE_OFF)
    landPutsAfter(client, 500)
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    act(() => h.result.current.pm.setSelectedProjectId('A'))
    await settle(100)
    expect(h.result.current.pm.configLoadedFor).toBeNull()
    await act(async () => { await h.result.current.trace.handleRunAll() })
    await settle(2000)
    expect(store.A).toMatchObject({ include_globs: ['edited/**'], trace: { enabled: true } })
    expect(h.result.current.pm.configLoadedFor).toBe('A')
    expect(h.result.current.pm.projectConfig.trace.enabled).toBe(true)
    editGlobs(h, ['again/**'])
    await settle(1500)
    expect(store.A).toMatchObject({ include_globs: ['again/**'], trace: { enabled: true } })
  })

  it('two auto-run toggles while the config loads: it loads with the second', async () => {
    const { h, client, store } = await mount({ B: 350 })
    landPutsAfter(client, 500)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(100)
    act(() => { void h.result.current.pm.handleSetAutoBuild('B', false) })
    await settle(300)
    act(() => { void h.result.current.pm.handleSetAutoBuild('B', true) })
    await settle(2500)
    expect(store.B.auto_rebuild).toEqual({ enabled: true, debounce_ms: 2222 })
    expect(h.result.current.pm.configLoadedFor).toBe('B')
    expect(h.result.current.pm.projectConfig.auto_rebuild).toEqual({ enabled: true, debounce_ms: 2222 })
  })
})

describe('useProjectManager — a toggle writes only what it changes', () => {
  // Phase 145 review (dash-6): the toggles read the whole config (GET) and
  // wrote it back. With the daemon slow to answer, a Settings edit's save
  // landed inside that read, and the toggle's write put the config from
  // before the edit back over it.
  it.each<[string, (pm: PM) => unknown, Record<string, unknown>]>([
    ['auto-run', (pm) => pm.handleSetAutoBuild('A', false), { auto_rebuild: { enabled: false } }],
    ['pipeline profile', (pm) => pm.handleSetPipelineMode('A', 'reverse_engineer'),
      { pipeline_mode: 'reverse_engineer', auto_rebuild: { enabled: false } }],
    // The star is the boost level, and is written with it: crud.py reads a
    // bare is_starred=true as boost for the scheduler but stores no level.
    ['star', (pm) => pm.handleToggleStar('A', true), { is_starred: true, priority_level: 'boost' }],
    ['unstar', (pm) => pm.handleToggleStar('A', false), { is_starred: false, priority_level: 'none' }],
    ['priority cycle', (pm) => pm.handleCyclePriority('A'), { is_starred: true, priority_level: 'boost' }],
    ['priority', (pm) => pm.handleSetPriority('A', 'exclusive'), { is_starred: true, priority_level: 'exclusive' }],
  ])('a Settings edit then the %s toggle keeps the edit', async (_, toggle, diff) => {
    const delays: Record<string, number> = {}
    const { h, store, writes, onError } = await mount(delays)
    delays.A = 700
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => { void toggle(h.result.current.pm) })
    await settle(2000)
    expect(store.A).toMatchObject({ ...diff, include_globs: ['edited/**'] })
    expect(writes).toContainEqual(['A', diff])
    expect(onError).not.toHaveBeenCalled()
  })

  // auto_rebuild went whole, from the project list for a project not
  // selected: an ops-panel toggle on A right after leaving A with a
  // debounce edit (before the list was refreshed) put the old debounce
  // back. crud.py deep-merges auto_rebuild since Phase 145.
  it.each<[string, (pm: PM) => unknown]>([
    ['auto-run', (pm) => pm.handleSetAutoBuild('A', false)],
    ['pipeline profile', (pm) => pm.handleSetPipelineMode('A', 'reverse_engineer')],
  ])('the %s toggle on a project just left keeps its debounce edit', async (_, toggle) => {
    const { h, client, store } = await mount()
    landPutsAfter(client, 300)
    const cfg = h.result.current.pm.projectConfig
    act(() => h.result.current.pm.handleProjectConfigChange({ ...cfg, auto_rebuild: { ...cfg.auto_rebuild, debounce_ms: 9999 } }))
    await settle(100)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(100)
    act(() => { void toggle(h.result.current.pm) })
    await settle(2000)
    expect(store.A.auto_rebuild).toEqual({ enabled: false, debounce_ms: 9999 })
  })
})

describe('useProjectManager — the loaded config is the project\'s whole config', () => {
  // Phase 145 review (dash-3): the load built projectConfig from a fixed
  // field list that left out advanced (the trace limits), hard_limit_bytes,
  // graph_engine and pipeline_mode. Trace & Indexing showed the default
  // limits, and an edit of one limit saved advanced with that key alone,
  // which crud.py put in place of the others: the next trace build stopped
  // at the default 50k files.
  const LIMITS = { max_files: 120_000, max_nodes: 300_000, max_edges: 900_000 }
  const WITH_LIMITS = {
    ...CONFIGS,
    A: {
      ...CONFIGS.A, advanced: LIMITS, hard_limit_bytes: 5_000_000, pipeline_mode: 'production',
      graph_engine: { stages: { trace: { auto: false } } }, priority_level: 'boost', is_starred: true,
    },
  }

  it('keeps every field the server has, and none of the previous project\'s', async () => {
    const { h } = await mount({}, WITH_LIMITS)
    expect(h.result.current.pm.projectConfig).toMatchObject({
      advanced: LIMITS, hard_limit_bytes: 5_000_000, pipeline_mode: 'production',
      graph_engine: { stages: { trace: { auto: false } } }, priority_level: 'boost', is_starred: true,
    })
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(1000)
    expect(h.result.current.pm.configLoadedFor).toBe('B')
    expect(h.result.current.pm.projectConfig.advanced).toBeUndefined()
    expect(h.result.current.pm.projectConfig.hard_limit_bytes).toBeUndefined()
    expect(h.result.current.pm.projectConfig.priority_level).toBe('none')
  })

  it('Trace & Indexing shows the project\'s limits, and an edit of one keeps the others', async () => {
    const { h, writes, store } = await mount({}, WITH_LIMITS)
    const page = render(
      <TraceIndexingPage
        projectName="A" config={h.result.current.pm.projectConfig} saving={false}
        onChange={h.result.current.pm.handleProjectConfigChange}
      />,
    )
    const input = (id: string) => page.container.querySelector<HTMLInputElement>(`input#${id}`)!
    expect(input('trace-max-files').value).toBe('120000')
    expect(input('trace-max-nodes').value).toBe('300000')
    expect(input('trace-max-edges').value).toBe('900000')
    fireEvent.change(input('trace-max-nodes'), { target: { value: '400000' } })
    await settle(1000)
    expect(writes).toEqual([['A', expect.objectContaining({ advanced: { ...LIMITS, max_nodes: 400_000 } })]])
    expect(store.A.advanced).toEqual({ ...LIMITS, max_nodes: 400_000 })
    expect(store.A.hard_limit_bytes).toBe(5_000_000)
  })
})

describe('useProjectManager — a pending autosave belongs to its project', () => {
  it('an edit then a switch inside the debounce saves the edit to its project, at the switch', async () => {
    const { h, writes, store } = await mount({ A: 10, B: 50 })
    expect(h.result.current.pm.configLoadedFor).toBe('A')
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    expect(writes).toEqual([['A', expect.objectContaining({
      include_globs: ['edited/**'],
      exclude_globs: ['a/vendor/**'],
      max_file_bytes: 111,
      auto_rebuild: { enabled: true, debounce_ms: 1111 },
    })]])
    await settle(1500)
    expect(writes.map(([id]) => id)).toEqual(['A'])
    expect(store.A.include_globs).toEqual(['edited/**'])
    expect(store.B).toEqual(CONFIGS.B)
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['src/**/*.rs'])
    expect(h.result.current.pm.configDirty).toBe(false)
  })

  it('back on a project whose save is in flight, its config loads once the save lands', async () => {
    // The daemon runs a GET and a PUT side by side in its threadpool: A to B
    // and back to A inside the flushed PUT reloaded A from before the edit,
    // as loaded and clean, and the next edit saved that over the flushed one.
    const { h, client, store, writes } = await mount()
    const put = vi.mocked(client.updateProject).getMockImplementation()!
    vi.mocked(client.updateProject).mockImplementation((id, req) => new Promise((resolve, reject) => {
      setTimeout(() => { put(id, req).then(resolve, reject) }, 1000)
    }))
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(100)
    expect(h.result.current.pm.configLoadedFor).toBe('B')
    act(() => h.result.current.pm.setSelectedProjectId('A'))
    await settle(100)
    expect(h.result.current.pm.configLoadedFor).toBeNull()
    await settle(1000)
    expect(h.result.current.pm.configLoadedFor).toBe('A')
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['edited/**'])
    act(() => h.result.current.pm.handleProjectConfigChange({ ...h.result.current.pm.projectConfig, max_file_bytes: 999 }))
    await settle(2000)
    expect(writes).toEqual([
      ['A', expect.objectContaining({ include_globs: ['edited/**'] })],
      ['A', expect.objectContaining({ include_globs: ['edited/**'], max_file_bytes: 999 })],
    ])
    expect(store.A).toMatchObject({ include_globs: ['edited/**'], max_file_bytes: 999 })
  })

  it('edits less than 500 ms apart are saved once, with the last value', async () => {
    // Typing 50000 into Sources' max file size, a keystroke every 200 ms.
    // Each edit restarts the debounce: a window that started at the first
    // edit saved 500 while the user was still typing.
    const { h, writes, store } = await mount()
    for (const v of [5, 50, 500, 5000, 50000]) {
      act(() => h.result.current.pm.handleProjectConfigChange({ ...h.result.current.pm.projectConfig, max_file_bytes: v }))
      await settle(200)
    }
    expect(writes).toEqual([])
    await settle(1000)
    expect(writes).toEqual([['A', expect.objectContaining({ max_file_bytes: 50000 })]])
    expect(store.A.max_file_bytes).toBe(50000)
  })

  it('an edit then a switch to a project whose config is slow writes nothing to that project', async () => {
    const { h, writes, store } = await mount({ A: 10, B: 900 })
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(1500)
    expect(writes.map(([id]) => id)).toEqual(['A'])
    expect(store.A.include_globs).toEqual(['edited/**'])
    expect(store.B).toEqual(CONFIGS.B)
  })

  it('while the next project\'s config loads, its placeholder cannot be edited', async () => {
    const { h, writes, store } = await mount({ A: 10, B: 1500 })
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(300)
    expect(h.result.current.pm.configLoadedFor).toBeNull()
    editGlobs(h, ['typed-on-the-placeholder/**'])
    await settle(2000)
    expect(writes).toEqual([])
    expect(store.B).toEqual(CONFIGS.B)
    expect(h.result.current.pm.configLoadedFor).toBe('B')
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['src/**/*.rs'])
  })

  it('an edit made on the previous project\'s config after a switch is refused', async () => {
    // Sources' Detect Stack awaits the daemon, then calls the onChange it was
    // rendered with, carrying that render's config. A switch to B in between,
    // B loaded: the edit passed the gate as read in A's render, put A's
    // config on screen as B's, and B's next edit saved A's globs to B.
    const { h, store, writes } = await mount()
    const { handleProjectConfigChange: onChangeOnA, projectConfig: configOfA } = h.result.current.pm
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(1000)
    expect(h.result.current.pm.configLoadedFor).toBe('B')
    act(() => onChangeOnA({ ...configOfA, include_globs: [...configOfA.include_globs, 'detected/**'] }))
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['src/**/*.rs'])
    expect(h.result.current.pm.configDirty).toBe(false)
    act(() => h.result.current.pm.handleProjectConfigChange({ ...h.result.current.pm.projectConfig, max_file_bytes: 333 }))
    await settle(1000)
    expect(writes).toEqual([['B', expect.objectContaining({
      include_globs: ['src/**/*.rs'], exclude_globs: ['target/**'], max_file_bytes: 333,
    })]])
    expect(store.A).toEqual(CONFIGS.A)
  })

  it('a Run click on a project with trace off sends only the trace diff', async () => {
    const { h, writes, store } = await mount({}, TRACE_OFF)
    await act(async () => { await h.result.current.trace.handleRunAll() })
    await settle(1000)
    expect(writes).toEqual([['A', { trace: { enabled: true } }]])
    expect(store.A).toEqual({ ...CONFIGS.A, trace: { enabled: true } })
    expect(h.result.current.pm.projectConfig.trace.enabled).toBe(true)
    expect(h.result.current.pm.configDirty).toBe(false)
  })

  it('a Run click while the config loads turns trace on, and the loaded config shows it', async () => {
    // Phase 145 review (dash-5): the Run click wrote nothing until the
    // config had loaded, and nothing wrote it after: trace stayed off, and
    // Build Trace was refused (409 TRACE_DISABLED) without a word. The
    // diff needs no loaded config (crud.py deep-merges trace), but the load
    // already out must not land trace off as loaded and clean.
    const configs = { ...CONFIGS, B: { ...CONFIGS.B, trace: { enabled: false } } }
    const { h, writes, store } = await mount({ B: 800 }, configs)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(300)
    expect(h.result.current.pm.configLoadedFor).toBeNull()
    await act(async () => { await h.result.current.trace.handleRunAll() })
    expect(writes).toEqual([['B', { trace: { enabled: true } }]])
    expect(h.result.current.pm.projectConfig.trace.enabled).toBe(false)
    await settle(2000)
    expect(store.B.trace).toEqual({ enabled: true })
    expect(h.result.current.pm.configLoadedFor).toBe('B')
    expect(h.result.current.pm.projectConfig.trace.enabled).toBe(true)
    editGlobs(h, ['edited/**'])
    await settle(1000)
    expect(store.B).toMatchObject({ include_globs: ['edited/**'], trace: { enabled: true } })
  })

  it('a Run click then a switch to a slow project writes nothing to that project', async () => {
    const { h, writes, store } = await mount({ B: 1500 }, TRACE_OFF)
    await act(async () => { await h.result.current.trace.handleRunAll() })
    await settle(100)
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(2500)
    expect(writes).toEqual([['A', { trace: { enabled: true } }]])
    expect(store.B).toEqual(CONFIGS.B)
  })

  it('a pipeline-profile switch inside the debounce rides along with the pending save', async () => {
    // reverse_engineer turns auto-run off; a save that still carried the
    // edit-time auto_rebuild.enabled=true would be refused (crud.py).
    const { h, store, onError } = await mount()
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => { void h.result.current.pm.handleSetPipelineMode('A', 'reverse_engineer') })
    await settle(1000)
    expect(store.A).toMatchObject({
      include_globs: ['edited/**'],
      pipeline_mode: 'reverse_engineer',
      auto_rebuild: { enabled: false },
    })
    expect(onError).not.toHaveBeenCalled()
  })

  it('deleting the project with a pending edit does not save to it', async () => {
    const { h, writes, onError } = await mount()
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => { void h.result.current.pm.handleDeleteProject('A') })
    await settle(1000)
    expect(writes).toEqual([])
    expect(onError).not.toHaveBeenCalled()
  })

  it('a pending edit is not saved while the delete is in flight', async () => {
    // The delete takes a second: the debounce, 400 ms in, saved the edit to
    // the project being deleted.
    const { h, client, store, writes, onError } = await mount()
    vi.mocked(client.deleteProject).mockImplementation((id: string) => new Promise((resolve) => {
      setTimeout(() => { delete store[id]; resolve({} as never) }, 1000)
    }))
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => { void h.result.current.pm.handleDeleteProject('A') })
    await settle(2000)
    expect(writes).toEqual([])
    expect(onError).not.toHaveBeenCalled()
  })

  /** The delete is refused after a second, as the daemon refuses a building project (409). */
  const refuseDelete = (client: ApiClient) =>
    vi.mocked(client.deleteProject).mockImplementation(() => new Promise((_, reject) => {
      setTimeout(() => reject(new Error('Project is building.')), 1000)
    }))

  it('a refused delete saves the pending edit it held back', async () => {
    // The edit was dropped when the delete was sent: the project stayed,
    // showing an edit that was neither saved nor pending.
    const { h, client, store, writes, onError } = await mount()
    refuseDelete(client)
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => { void h.result.current.pm.handleDeleteProject('A') })
    await settle(800)
    expect(writes).toEqual([])
    await settle(1000)
    expect(onError).toHaveBeenCalledWith('Project is building.', 'error')
    expect(writes).toEqual([['A', expect.objectContaining({ include_globs: ['edited/**'] })]])
    expect(store.A.include_globs).toEqual(['edited/**'])
    expect(h.result.current.pm.projectConfig.include_globs).toEqual(['edited/**'])
    expect(h.result.current.pm.configDirty).toBe(false)
  })

  it('a refused delete saves its project\'s edit after a switch and an edit of the next project', async () => {
    // Leaving the project flushes its edit; while its delete is in flight
    // the flush holds it back, and the next project's edit takes the slot.
    const { h, client, store, writes } = await mount()
    refuseDelete(client)
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => { void h.result.current.pm.handleDeleteProject('A') })
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(100)
    editGlobs(h, ['b-edited/**'])
    await settle(600)
    expect(writes).toEqual([['B', expect.objectContaining({ include_globs: ['b-edited/**'] })]])
    await settle(1000)
    expect(writes.map(([id]) => id)).toEqual(['B', 'A'])
    expect(store.A.include_globs).toEqual(['edited/**'])
    expect(store.B.include_globs).toEqual(['b-edited/**'])
  })

  it('a delete that succeeds after a switch saves nothing to its project', async () => {
    const { h, client, store, writes } = await mount()
    vi.mocked(client.deleteProject).mockImplementation((id: string) => new Promise((resolve) => {
      setTimeout(() => { delete store[id]; resolve({} as never) }, 1000)
    }))
    editGlobs(h, ['edited/**'])
    await settle(100)
    act(() => { void h.result.current.pm.handleDeleteProject('A') })
    act(() => h.result.current.pm.setSelectedProjectId('B'))
    await settle(2000)
    expect(writes).toEqual([])
    expect(store.A).toBeUndefined()
  })
})
