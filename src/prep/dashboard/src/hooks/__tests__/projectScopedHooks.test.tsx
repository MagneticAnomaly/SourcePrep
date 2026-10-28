/**
 * Phase 145 M1 follow-up P3 (other panels) — no panel shows the previous
 * project's data after a switch.
 *
 * App.tsx calls the audit, spaghetti, goalposts, roadmap, opportunities,
 * architecture and concept hooks with the debounced
 * hydration.hydratedProjectId (250 ms behind the selection), while the panels
 * render the raw selectedProjectId and are remounted on every switch
 * (`<ModularDashboard key={selectedProjectId}>`). Each hook kept the previous
 * project's data for the debounce window and for the render that changed its
 * id (its reset is an effect), and wrote late responses from polls, refetches
 * and regenerate completions with no project check. useDeepAnalysis (keyed on
 * the selection) had the render and the late writes; useAtlasLens never
 * cleared at all; useStageRegenerate's `regenerating` flag outlived a switch.
 *
 * Every stub response carries its project id, so a leak is any render whose
 * returned data (JSON, so functions drop out) contains the old id.
 *
 * `cleanup` is called by hand: vitest.config.ts sets `globals: false`.
 */
import type { ReactNode } from 'react'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { renderHook, act, waitFor, cleanup } from '@testing-library/react'
import { ApiClientProvider, type ApiClient } from '@prep/ui'
import { useAuditSystem } from '../useAuditSystem'
import { useSpaghettiSystem } from '../useSpaghettiSystem'
import { useGoalpostsSystem } from '../useGoalpostsSystem'
import { useRoadmapSystem } from '../useRoadmapSystem'
import { useOpportunitiesSystem } from '../useOpportunitiesSystem'
import { useArchitectureSystem } from '../useArchitectureSystem'
import { useConceptSystem } from '../useConceptSystem'
import { useDeepAnalysis } from '../useDeepAnalysis'
import { useAtlasLens } from '../useAtlasLens'
import { useStageRegenerate } from '../useStageRegenerate'

const A = 'proj-A'
const B = 'proj-B'

/** One body for every endpoint, marked with the project it was fetched for. */
function payload(pid: string) {
  return {
    pid,
    running: false, error: null, has_results: true, generating: false, scanning: false,
    findings: [{ id: pid }], reports: [{ name: pid }], content: pid,
    files: [{ path: pid }], file_count: 1, scored_count: 1, severity_counts: { [pid]: 1 },
    items: [{ id: pid }], summary: { pid }, proposals: [], questions: [], nodes: [],
    agent: { pid }, usage: { [pid]: { prompt_tokens: 1, completion_tokens: 1, total_tokens: 2 } },
    concepts: [{ id: pid }], layouts: {},
  }
}

type Mode = 'now' | 'hold' | 'never'
let modeFor: (pid: string) => Mode = () => 'now'
let held: (() => void)[] = []

function respond<T>(pid: string, value: T): Promise<T> {
  const mode = modeFor(pid)
  if (mode === 'now') return Promise.resolve(value)
  if (mode === 'never') return new Promise<T>(() => {})
  return new Promise<T>((resolve) => { held.push(() => resolve(value)) })
}

/** Every ApiClient method: (projectId, ...rest) -> payload(projectId). */
const client = new Proxy({}, {
  get: (_target, _name) => (pid: string) => respond(pid, payload(pid)),
}) as unknown as ApiClient

function fetchStub(input: RequestInfo | URL) {
  const url = String(input)
  const pid = decodeURIComponent(/\/projects\/([^/?]+)/.exec(url)?.[1] ?? '')
  return respond(pid, { ok: true, status: 200, json: async () => payload(pid) } as unknown as Response)
}

const wrapper = ({ children }: { children: ReactNode }) => (
  <ApiClientProvider client={client}>{children}</ApiClientProvider>
)

beforeEach(() => {
  modeFor = () => 'now'
  held = []
  vi.stubGlobal('fetch', vi.fn(fetchStub))
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

type Props = { pid: string | null; visible: string | null }
type AnyResult = Record<string, any>

interface Case {
  name: string
  use: (pid: string | null, visible: string | null) => AnyResult
  /** Hooks fed the debounced id switch in two steps; the others in one. */
  debounced: boolean
  /** Populates the old project's data when the hook does not fetch on mount. */
  load?: (r: AnyResult) => void
  /** An async write with no project check, started for the old project. */
  late?: (r: AnyResult) => void
}

const CASES: Case[] = [
  {
    name: 'useAuditSystem', debounced: true,
    use: (pid, visible) => useAuditSystem(pid, { visibleProjectId: visible }),
    late: (r) => { void r.refresh() },
  },
  {
    name: 'useSpaghettiSystem', debounced: true,
    use: (pid, visible) => useSpaghettiSystem(pid, { visibleProjectId: visible }),
    late: (r) => r.handleSpaghettiRefresh(),
  },
  {
    name: 'useGoalpostsSystem', debounced: true,
    use: (pid, visible) => useGoalpostsSystem(pid, { visibleProjectId: visible }),
  },
  {
    name: 'useRoadmapSystem', debounced: true,
    use: (pid, visible) => useRoadmapSystem(pid, { visibleProjectId: visible }),
    late: (r) => r.handleSuggestSprint(),
  },
  {
    name: 'useOpportunitiesSystem', debounced: true,
    use: (pid, visible) => useOpportunitiesSystem(pid, { visibleProjectId: visible }),
    late: (r) => r.handleRefresh(),
  },
  {
    name: 'useArchitectureSystem', debounced: true,
    use: (pid, visible) => useArchitectureSystem(pid, { visibleProjectId: visible }),
    late: (r) => r.createNote({ node_id: 'n', content: 'c' }),
  },
  {
    name: 'useConceptSystem', debounced: true,
    use: (pid, visible) => useConceptSystem(pid, { visibleProjectId: visible }),
    late: (r) => { void r.handleRefresh() },
  },
  {
    name: 'useDeepAnalysis', debounced: false,
    use: (pid) => useDeepAnalysis(pid),
    load: (r) => { void r.fetchDeepAnalysisStatus() },
    late: (r) => { void r.fetchDeepAnalysisStatus() },
  },
  {
    name: 'useAtlasLens', debounced: false,
    use: (pid) => useAtlasLens(pid),
    late: (r) => { void r.refresh() },
  },
]

function track(c: Case) {
  const renders: string[] = []
  const hook = renderHook(
    ({ pid, visible }: Props) => {
      const r = c.use(pid, visible)
      renders.push(JSON.stringify(r))
      return r
    },
    { wrapper, initialProps: { pid: A, visible: A } as Props },
  )
  return { ...hook, renders }
}

/** The selection moves to B; a debounced hook's id follows a beat later. */
function switchToB(c: Case, rerender: (p: Props) => void) {
  if (c.debounced) rerender({ pid: A, visible: B })
  rerender({ pid: B, visible: B })
}

async function loadA(c: Case, h: ReturnType<typeof track>) {
  if (c.load) act(() => c.load!(h.result.current))
  // The stub reaches the hook: A's data is on screen before the switch.
  await waitFor(() => expect(JSON.stringify(h.result.current)).toContain(A))
}

describe.each(CASES)('$name — P3 project switch', (c) => {
  it("no render after the switch shows the previous project's data", async () => {
    modeFor = (pid) => (pid === A ? 'now' : 'never')
    const h = track(c)
    await loadA(c, h)
    const from = h.renders.length
    switchToB(c, h.rerender)
    await act(async () => {})
    expect(h.renders.slice(from).filter((r) => r.includes(A))).toEqual([])
  })

  it.runIf(c.late)("a late response for the previous project is not shown", async () => {
    const h = track(c)
    await loadA(c, h)
    modeFor = (pid) => (pid === A ? 'hold' : 'never')
    act(() => c.late!(h.result.current))
    switchToB(c, h.rerender)
    await act(async () => {
      for (const release of held) release()
      await new Promise((r) => setTimeout(r, 0))
    })
    expect(JSON.stringify(h.result.current)).not.toContain(A)
  })
})

describe('App.tsx — the debounced hooks know the visible project', () => {
  // Source pins (useDashboardPanels.pipelineSlices.test.ts pattern): without
  // visibleProjectId a debounced hook still shows the previous project for
  // the 250 ms hydration debounce.
  const APP = readFileSync(resolve(__dirname, '../../App.tsx'), 'utf-8')
  it.each([
    'useAuditSystem', 'useSpaghettiSystem', 'useGoalpostsSystem', 'useRoadmapSystem',
    'useOpportunitiesSystem', 'useArchitectureSystem', 'useConceptSystem',
  ])('%s is called with visibleProjectId: selectedProjectId', (name) => {
    const call = new RegExp(`${name}\\(hydration\\.hydratedProjectId, \\{[^}]*visibleProjectId: selectedProjectId[^}]*\\}\\)`)
    expect(APP).toMatch(call)
  })
})

describe('useStageRegenerate — P3 project switch', () => {
  it("the previous project's regenerate does not show as running on the next one", async () => {
    modeFor = (pid) => (pid === A ? 'hold' : 'never')
    const renders: boolean[] = []
    const h = renderHook(
      ({ pid, visible }: Props) => {
        const r = useStageRegenerate({ projectId: pid, stageId: 'audit', visibleProjectId: visible })
        renders.push(r.regenerating)
        return r
      },
      { initialProps: { pid: A, visible: A } as Props },
    )
    act(() => { void h.result.current.runStage() })
    expect(h.result.current.regenerating).toBe(true)
    const from = renders.length
    h.rerender({ pid: A, visible: B })
    h.rerender({ pid: B, visible: B })
    expect(renders.slice(from)).not.toContain(true)
  })
})

/**
 * The other half of the switch: back to the project the run started on.
 *
 * A run's in-flight flag (useStageRegenerate's `regenerating`, the roadmap's
 * `loadingSprint`) is set before an await and cleared afterwards from the
 * run's closure. When the run ended while another project was shown, that
 * clear was dropped like any late write, nothing else reset the flag, and
 * on returning it read as set: ConceptsPanel showed "Generating..." with the
 * button disabled until a reload, and useAuditSystem marked the audit running.
 */
describe('P3 — an in-flight flag after returning to its project', () => {
  /** The stage a POST .../run started, reported active until set to null. */
  let activeStage: string | null = null

  function stageFetchStub(input: RequestInfo | URL, init?: RequestInit) {
    const url = String(input)
    const run = /\/pipeline\/stages\/([^/]+)\/run/.exec(url)
    if (run && init?.method === 'POST') {
      activeStage = run[1]
      return Promise.resolve({ ok: true, status: 200, json: async () => ({}) } as unknown as Response)
    }
    if (url.endsWith('/pipeline/status')) {
      const finalize = { is_active: activeStage !== null, current_stage: activeStage }
      return Promise.resolve({ ok: true, status: 200, json: async () => ({ data: { finalize } }) } as unknown as Response)
    }
    return fetchStub(input)
  }

  beforeEach(() => {
    activeStage = null
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn(stageFetchStub))
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  /** App's order: the selection moves first, the hydrated id a beat later. */
  async function switchTo(rerender: (p: Props) => void, from: string, to: string) {
    rerender({ pid: from, visible: to })
    await act(async () => { await vi.advanceTimersByTimeAsync(250) })
    rerender({ pid: to, visible: to })
    await act(async () => { await vi.advanceTimersByTimeAsync(10) })
  }

  /** Starts a run on A, switches to B, and lets the run end there. */
  async function runEndsOnB(
    h: { result: { current: AnyResult }; rerender: (p: Props) => void },
    start: (r: AnyResult) => Promise<void> | void,
    running: (r: AnyResult) => boolean | undefined,
  ) {
    let run: Promise<void> | void = undefined
    act(() => { run = start(h.result.current) })
    await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
    expect(running(h.result.current)).toBe(true)
    await switchTo(h.rerender, A, B)
    activeStage = null
    await act(async () => { await vi.advanceTimersByTimeAsync(3000); await run })
  }

  it('useStageRegenerate: regenerating reads clear on A after its run ended on B', async () => {
    const h = renderHook(
      ({ pid, visible }: Props) => useStageRegenerate({ projectId: pid, stageId: 'concepts', visibleProjectId: visible }),
      { initialProps: { pid: A, visible: A } as Props },
    )
    await runEndsOnB(h, (r) => r.runStage(), (r) => r.regenerating)
    await switchTo(h.rerender, B, A)
    expect(h.result.current.regenerating).toBe(false)
  })

  // A guard, not a regression test: it passes on the setter too. It pins the
  // reset's rule that it never writes another project's entry, so A's run
  // ending cannot clear B's own run. The regression test is the one above.
  it("useStageRegenerate (guard): a run ending on A leaves B's own run running", async () => {
    const h = renderHook(
      ({ pid, visible }: Props) => useStageRegenerate({ projectId: pid, stageId: 'concepts', visibleProjectId: visible }),
      { initialProps: { pid: A, visible: A } as Props },
    )
    let runA: Promise<void> | undefined
    act(() => { runA = h.result.current.runStage() })
    await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
    await switchTo(h.rerender, A, B)
    // B's own run, held open: its POST never answers.
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL, init?: RequestInit) =>
      String(input).includes(`/projects/${B}/`) ? new Promise(() => {}) : stageFetchStub(input, init)))
    act(() => { void h.result.current.runStage() })
    expect(h.result.current.regenerating).toBe(true)
    activeStage = null
    await act(async () => { await vi.advanceTimersByTimeAsync(3000); await runA })
    expect(h.result.current.regenerating).toBe(true)
  })

  it('useConceptSystem: initializing reads clear on A after its run ended on B', async () => {
    const h = renderHook(
      ({ pid, visible }: Props) => useConceptSystem(pid, { visibleProjectId: visible }),
      { wrapper, initialProps: { pid: A, visible: A } as Props },
    )
    await act(async () => { await vi.advanceTimersByTimeAsync(10) })
    await runEndsOnB(h, (r) => r.handleInitialize(), (r) => r.initializing)
    await switchTo(h.rerender, B, A)
    expect(h.result.current.initializing).toBe(false)
  })

  it('useAuditSystem: the audit does not read as running on A after its run ended on B', async () => {
    const seen: (boolean | undefined)[] = []
    const h = renderHook(
      ({ pid, visible }: Props) => {
        const r = useAuditSystem(pid, { visibleProjectId: visible })
        seen.push(r.auditStatus?.running)
        return r
      },
      { wrapper, initialProps: { pid: A, visible: A } as Props },
    )
    await act(async () => { await vi.advanceTimersByTimeAsync(10) })
    await runEndsOnB(h, (r) => { r.handleRunAudit(false) }, (r) => r.auditStatus?.running)
    const from = seen.length
    await switchTo(h.rerender, B, A)
    await act(async () => { await vi.advanceTimersByTimeAsync(60_000) })
    expect(seen.slice(from)).not.toContain(true)
    // And the next audit on A shows as running again.
    act(() => { h.result.current.handleRunAudit(false) })
    await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
    expect(h.result.current.auditStatus?.running).toBe(true)
  })

  it('useRoadmapSystem: loadingSprint reads clear on A after its suggestion resolved on B', async () => {
    const h = renderHook(
      ({ pid, visible }: Props) => useRoadmapSystem(pid, { visibleProjectId: visible }),
      { wrapper, initialProps: { pid: A, visible: A } as Props },
    )
    await act(async () => { await vi.advanceTimersByTimeAsync(10) })
    modeFor = (pid) => (pid === A ? 'hold' : 'never')
    act(() => { h.result.current.handleSuggestSprint() })
    expect(h.result.current.loadingSprint).toBe(true)
    await switchTo(h.rerender, A, B)
    await act(async () => {
      for (const release of held) release()
      await vi.advanceTimersByTimeAsync(10)
    })
    await switchTo(h.rerender, B, A)
    expect(h.result.current.loadingSprint).toBe(false)
  })
})
