/**
 * useDeepAnalysis — the schedule is saved only after a user edit, to the
 * project the edit was made on.
 *
 * The autosave effect fired on every change of the schedule state, so it
 * also fired on the hook's own loads: the project's saved schedule on mount,
 * the reset to defaults on a project switch, and the global-default fallback
 * while the new project's config was still loading. Each fire wrote the
 * schedule to the selected project, rewrote the global defaults, and called
 * setConfigDirty(true), which armed App's project-config autosave: that
 * writes the whole local config (globs, trace, auto_rebuild) to the selected
 * project. During a switch whose project fetch took over about a second, the
 * local config was still useProjectManager's DEFAULT_CONFIG. The hook no
 * longer takes setConfigDirty.
 *
 * The schedule is read from a project's config only once that config is
 * loaded for the selected project (useProjectManager's configLoadedFor). On
 * the switch render, App's projectConfig is still the previous project's, so
 * the next project showed its schedule (mode, frequency, hour, budget) under
 * its own name, and an edit then saved those fields to it. Until then the
 * hook shows the defaults and refuses edits; the global default, which every
 * edit writes (so it is the last-edited project's schedule), stands in only
 * for a project whose loaded config has no schedule.
 *
 * `cleanup` is called by hand: vitest.config.ts sets `globals: false`.
 */
import type { ReactNode } from 'react'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { renderHook, act, cleanup } from '@testing-library/react'
import { ApiClientProvider, type ApiClient, type DeepAnalysisSchedule } from '@prep/ui'
import { useDeepAnalysis } from '../useDeepAnalysis'

const SCHEDULE_A: Partial<DeepAnalysisSchedule> = {
  mode: 'scheduled', frequency: 'daily', hour: 5, budget_enabled: true, budget_max_tokens: 777,
}
const SCHEDULE_B: Partial<DeepAnalysisSchedule> = { mode: 'manual', frequency: 'monthly', hour: 23 }
const GLOBAL: Partial<DeepAnalysisSchedule> = { mode: 'auto', frequency: 'weekly', hour: 1 }

function setup() {
  const client = {
    getGlobalConfig: vi.fn(async () => ({ deep_analysis: GLOBAL })),
    getSetting: vi.fn(async () => null),
    updateProject: vi.fn(async () => ({})),
    updateGlobalConfig: vi.fn(async () => ({})),
    updatePipelineConfig: vi.fn(async () => ({})),
  }
  const setProjectConfig = vi.fn()
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={client as unknown as ApiClient}>{children}</ApiClientProvider>
  )
  // `loadedFor` is useProjectManager's configLoadedFor: the project `config` belongs to.
  type Props = { pid: string | null; config: Record<string, unknown>; loadedFor: string | null }
  const hook = renderHook(
    ({ pid, config, loadedFor }: Props) =>
      useDeepAnalysis(pid, { projectConfig: config, configLoadedFor: loadedFor, setProjectConfig }),
    { wrapper, initialProps: { pid: 'A', config: { deep_analysis_schedule: SCHEDULE_A }, loadedFor: 'A' } as Props },
  )
  return { ...hook, client, setProjectConfig }
}

/** Let effects, promises and the 500 ms debounce run. */
const settle = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })

/** The global default now takes 3 s, so the window before it lands is visible. */
const slowGlobal = (client: ReturnType<typeof setup>['client']) =>
  client.getGlobalConfig.mockImplementation(
    () => new Promise<{ deep_analysis: Partial<DeepAnalysisSchedule> }>((resolve) => {
      setTimeout(() => resolve({ deep_analysis: GLOBAL }), 3000)
    }),
  )

/** Every project write, as [projectId, schedule]. */
const projectWrites = (client: ReturnType<typeof setup>['client']) =>
  client.updateProject.mock.calls.map((c) => {
    const [pid, body] = c as unknown as [string, { config: { deep_analysis_schedule: DeepAnalysisSchedule } }]
    return [pid, body.config.deep_analysis_schedule]
  })

beforeEach(() => { vi.useFakeTimers() })
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('useDeepAnalysis — schedule autosave', () => {
  it('loading the project\'s saved schedule saves nothing', async () => {
    const h = setup()
    await settle(1000)
    expect(h.result.current.deepAnalysisSchedule).toMatchObject(SCHEDULE_A)
    expect(h.client.updateProject).not.toHaveBeenCalled()
    expect(h.client.updateGlobalConfig).not.toHaveBeenCalled()
    expect(h.setProjectConfig).not.toHaveBeenCalled()
  })

  it('a project switch saves nothing while the next project\'s config is loading', async () => {
    const h = setup()
    await settle(1000)
    // The switch render still carries A's config; then useProjectManager
    // resets it to DEFAULT_CONFIG (no schedule) until getProject answers.
    h.rerender({ pid: 'B', config: { deep_analysis_schedule: SCHEDULE_A }, loadedFor: 'A' })
    h.rerender({ pid: 'B', config: {}, loadedFor: null })
    await settle(2000)
    expect(projectWrites(h.client)).toEqual([])
    expect(h.client.updateGlobalConfig).not.toHaveBeenCalled()
    expect(h.setProjectConfig).not.toHaveBeenCalled()
  })

  it('a user edit is saved to its project after the debounce', async () => {
    const h = setup()
    await settle(1000)
    const edited = { ...h.result.current.deepAnalysisSchedule, mode: 'manual' as const }
    act(() => h.result.current.setDeepAnalysisSchedule(edited))
    await settle(600)
    expect(projectWrites(h.client)).toEqual([['A', edited]])
    expect(h.client.updateGlobalConfig).toHaveBeenCalledWith({ deep_analysis: edited })
    // The local config gets the schedule through an updater, so it lands on
    // the config as it is then, not on a snapshot taken at the edit. (The
    // hook no longer takes setConfigDirty: the schedule is not a field
    // handleSaveConfig sends, and arming it saved whatever config was loaded.)
    expect(h.setProjectConfig).toHaveBeenCalledTimes(1)
    const update = h.setProjectConfig.mock.calls[0][0] as (prev: object) => object
    expect(update({ include_globs: ['x'] })).toEqual({ include_globs: ['x'], deep_analysis_schedule: edited })
  })

  it('App only passes the setter through: the user edits, the hook loads', () => {
    // App's startup global-config load merged the global schedule into the
    // selected project's through this setter, which is the edit path: it
    // overrode the project's saved schedule and saved the result to it. The
    // hook already falls back to the global default for a project with none.
    const app = readFileSync(resolve(__dirname, '../../App.tsx'), 'utf-8')
    expect(app).not.toMatch(/setDeepAnalysisSchedule\(/)
  })

  it('an edit followed by a switch inside the debounce is saved to the project it was made on', async () => {
    const h = setup()
    await settle(1000)
    const edited = { ...h.result.current.deepAnalysisSchedule, hour: 9 }
    act(() => h.result.current.setDeepAnalysisSchedule(edited))
    h.rerender({ pid: 'B', config: { deep_analysis_schedule: SCHEDULE_A }, loadedFor: 'A' })
    h.rerender({ pid: 'B', config: {}, loadedFor: null })
    await settle(2000)
    expect(projectWrites(h.client)).toEqual([['A', edited]])
    // B's local config is not A's to write.
    expect(h.setProjectConfig).not.toHaveBeenCalled()
  })

  it('the next project shows neither the previous project\'s schedule nor the global while its config loads', async () => {
    const h = setup()
    await settle(1000)
    expect(h.result.current.deepAnalysisSchedule).toMatchObject(SCHEDULE_A)
    h.client.getGlobalConfig.mockClear()
    h.rerender({ pid: 'B', config: { deep_analysis_schedule: SCHEDULE_A }, loadedFor: 'A' })
    expect(h.result.current.deepAnalysisSchedule).not.toMatchObject(SCHEDULE_A)
    h.rerender({ pid: 'B', config: {}, loadedFor: null })
    await settle(3000)
    // The global is every edit's schedule, the last-edited project's: it is
    // not B's to show while B's own may be on its way.
    expect(h.client.getGlobalConfig).not.toHaveBeenCalled()
    expect(h.result.current.deepAnalysisSchedule).not.toMatchObject(SCHEDULE_A)
    expect(h.result.current.deepAnalysisSchedule).not.toMatchObject(GLOBAL)
    h.rerender({ pid: 'B', config: { deep_analysis_schedule: SCHEDULE_B }, loadedFor: 'B' })
    await settle(10)
    expect(h.result.current.deepAnalysisSchedule).toMatchObject(SCHEDULE_B)
  })

  it('a project whose loaded config has no schedule gets the global default', async () => {
    const h = setup()
    await settle(1000)
    slowGlobal(h.client)
    h.rerender({ pid: 'B', config: {}, loadedFor: null })
    h.rerender({ pid: 'B', config: {}, loadedFor: 'B' })
    await settle(3100)
    expect(h.result.current.deepAnalysisSchedule).toMatchObject(GLOBAL)
  })

  it('an edit while the next project\'s config loads is refused', async () => {
    // The edit is saved whole: on the placeholder it wrote the defaults (or
    // the global, the last-edited project's schedule) over B's own.
    const h = setup()
    await settle(1000)
    h.rerender({ pid: 'B', config: { deep_analysis_schedule: SCHEDULE_A }, loadedFor: 'A' })
    act(() => h.result.current.setDeepAnalysisSchedule((prev) => ({ ...prev, hour: 7 })))
    h.rerender({ pid: 'B', config: {}, loadedFor: null })
    await settle(100)
    act(() => h.result.current.setDeepAnalysisSchedule((prev) => ({ ...prev, threshold_percent: 33 })))
    await settle(1000)
    expect(projectWrites(h.client)).toEqual([])
    expect(h.client.updateGlobalConfig).not.toHaveBeenCalled()
    expect(h.result.current.deepAnalysisSchedule).not.toMatchObject({ threshold_percent: 33 })
    h.rerender({ pid: 'B', config: { deep_analysis_schedule: SCHEDULE_B }, loadedFor: 'B' })
    await settle(10)
    expect(h.result.current.deepAnalysisSchedule).toMatchObject(SCHEDULE_B)
  })

  it('takes a projectConfig only with its configLoadedFor (checked by the typecheck)', () => {
    // configLoadedFor was optional: a caller that passed projectConfig alone
    // never loaded or edited a schedule (undefined never names the selected
    // project), with no type error. An @ts-expect-error that is not needed
    // fails `tsc --noEmit`; this hook is never called.
    const anyConfig: any = { deep_analysis_schedule: SCHEDULE_A }
    const useCallers = () => {
      // @ts-expect-error configLoadedFor is required with projectConfig
      useDeepAnalysis('A', { projectConfig: { deep_analysis_schedule: SCHEDULE_A } })
      // @ts-expect-error even when the config is typed any
      useDeepAnalysis('A', { projectConfig: anyConfig })
      useDeepAnalysis('A', { projectConfig: anyConfig, configLoadedFor: null })
      useDeepAnalysis('A')
    }
    expect(useCallers).toBeTypeOf('function')
  })
})
