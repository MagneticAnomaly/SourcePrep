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
import { ApiClientProvider, type ApiClient, type ProjectConfig } from '@prep/ui'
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
import { useTraceSystem, type UseTraceSystemDeps } from '../useTraceSystem'
import { useFileSystem } from '../useFileSystem'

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

describe('useTraceSystem — project switch', () => {
  // Phase 145 review: traceStatus and traceCoverage were plain useState. The
  // SSE completion refreshes (fast_sync, structural, finalize; at +0/+1/+3 s,
  // never cleared) and fetchTraceCoverage (1-45 s) wrote the previous
  // project's trace data into the next project's panel, and nothing
  // refreshes an idle project: GraphEnrichmentPipeline recorded those stats
  // for it. The hook is keyed on the raw selection, so it switches in one step.
  afterEach(() => { vi.useRealTimers() })

  const COUNTS: Record<string, { nodes: number; edges: number }> = {
    [A]: { nodes: 751, edges: 2191 },
    [B]: { nodes: 3, edges: 2 },
  }
  type Events = Record<string, unknown>
  type TraceProps = { pid: string; events: Events }

  function setupTrace(
    coverageDelayMs: Record<string, number> = {},
    status: Record<string, { enabled?: boolean; exists?: boolean }> = {},
  ) {
    vi.useFakeTimers()
    const fns: Record<string, ReturnType<typeof vi.fn>> = {
      getTraceStatus: vi.fn(async (pid: string) => ({
        enabled: true, exists: true, building: false, counts: COUNTS[pid], ...status[pid],
      })),
      getTraceCoverageSummary: vi.fn(async (pid: string) => ({ summary: { pid }, building: false })),
      getTraceCoverage: vi.fn((pid: string) => new Promise((r) => setTimeout(() => r({
        summary: { pid }, untraced: [], stale: [], traced: [], excluded: [], building: false,
      }), coverageDelayMs[pid] ?? 0))),
      getPipelineStatus: vi.fn(async () => ({})),
    }
    const traceClient = new Proxy(fns, {
      get(target, key: string) {
        if (!(key in target)) target[key] = vi.fn(async () => ({}))
        return target[key]
      },
    }) as unknown as ApiClient
    const deps: Omit<UseTraceSystemDeps, 'configLoadedFor'> = {
      projectConfig: { trace: { enabled: true } } as unknown as ProjectConfig,
      setProjectConfig: vi.fn(), setConfigDirty: vi.fn(), resetDeepAnalysisStatus: vi.fn(),
      refreshStatus: vi.fn(), onResetSearch: vi.fn(), onError: vi.fn(),
      findActiveTask: () => undefined,
    }
    const traceWrapper = ({ children }: { children: ReactNode }) => (
      <ApiClientProvider client={traceClient}>{children}</ApiClientProvider>
    )
    const renders: Array<{ loading: boolean; exists: boolean }> = []
    const hook = renderHook(
      ({ pid, events }: TraceProps) => {
        const r = useTraceSystem(pid, {
          ...deps, configLoadedFor: pid, pipelineEvents: events as UseTraceSystemDeps['pipelineEvents'],
        })
        renders.push({ loading: r.projectLoading, exists: r.traceStatus.exists })
        return r
      },
      { wrapper: traceWrapper, initialProps: { pid: A, events: {} } as TraceProps },
    )
    return { ...hook, renders, fns }
  }
  const tick = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
  const shows = (r: ReturnType<typeof useTraceSystem>) => [
    r.traceStatus.counts, (r.traceCoverage.summary as { pid?: string } | null)?.pid,
  ]

  const fast = (phase: string, stage: string | null = null) => ({
    [A]: { project_id: A, fast_sync: { phase, current_stage: stage } },
  })
  const fin = (phase: string) => ({
    [A]: { project_id: A, fast_sync: { phase: 'completed' }, deep_enrichment: { phase: 'completed' }, finalize: { phase } },
  })

  it.each([
    ['fast_sync completes', fast('running', 'knowledge'), fast('completed')],
    ['structural finishes', fast('running', 'structural'), fast('running', 'inferred_edges')],
    ['finalize completes', fin('running'), fin('completed')],
  ])("the previous project's refresh after %s does not land on the next one", async (_, before, after) => {
    const h = setupTrace()
    await tick(10)
    expect(shows(h.result.current)).toEqual([COUNTS[A], A])
    h.rerender({ pid: A, events: before })
    await tick(10)
    h.rerender({ pid: A, events: after })
    await tick(500)

    h.rerender({ pid: B, events: after })
    await tick(100)
    expect(shows(h.result.current)).toEqual([COUNTS[B], B])
    await tick(4000)
    expect(shows(h.result.current)).toEqual([COUNTS[B], B])
  })

  it("an in-flight coverage poll for the previous project does not land on the next one", async () => {
    const h = setupTrace({ [A]: 12_000, [B]: 200 })
    await tick(13_000)
    // A's fast_sync runs: building, so the 8 s coverage poll starts.
    h.rerender({ pid: A, events: fast('running', 'catalogue') })
    await tick(8_100)  // a poll's getTraceCoverage(A) is in flight (12 s)
    h.rerender({ pid: B, events: fast('running', 'catalogue') })
    await tick(1_000)
    expect(shows(h.result.current)).toEqual([COUNTS[B], B])
    await tick(12_000)
    expect(shows(h.result.current)).toEqual([COUNTS[B], B])
  })

  // Review: traceStatus reads as its empty initial on the render that changes
  // project, while projectLoading was plain useState, still the previous
  // project's false until the hydration effect ran. GraphEnrichmentPipeline
  // renders {projectLoading: false, exists: false} as its "Initialize Trace
  // Graph" hero, with a Build button.
  it('no render reads as a project without a trace graph before its trace status lands', async () => {
    const h = setupTrace()
    await tick(10)
    expect(h.result.current.projectLoading).toBe(false)
    expect(h.result.current.traceStatus.exists).toBe(true)
    h.rerender({ pid: B, events: {} })
    await tick(10)
    expect(h.result.current.projectLoading).toBe(false)
    expect(h.result.current.traceStatus.exists).toBe(true)
    expect(h.renders.filter((r) => !r.loading && !r.exists)).toEqual([])
  })

  // Review (dash-4): fetchTraceCoverage reads traceStatus.exists, but its
  // deps did not list it. Made on the render that changes project (or the
  // first one), where the bound traceStatus reads as its initial
  // exists=false, it kept that while trace.enabled stayed false: on a
  // trace-off project with a graph, Graph Scope's Refresh and an exclude
  // pattern edit fetched nothing.
  it.each([
    ['on the first project', A, false],
    ['after a switch', B, true],
  ])('a trace-off project with a graph refetches its coverage, %s', async (_, pid, switched) => {
    const off = { enabled: false, exists: true }
    const h = setupTrace({}, { [A]: off, [B]: off })
    await tick(10)
    if (switched) {
      h.rerender({ pid: B, events: {} })
      await tick(10)
    }
    expect(h.result.current.traceStatus).toMatchObject(off)
    h.fns.getTraceCoverage.mockClear()
    act(() => h.result.current.fetchTraceCoverage())
    await tick(10)
    expect(h.fns.getTraceCoverage.mock.calls).toEqual([[pid]])
    act(() => h.result.current.handleAddExcludePattern('vendor/**'))
    await tick(10)
    expect(h.fns.getTraceCoverage.mock.calls).toEqual([[pid], [pid]])
  })

  // Review (dash-8): when every trace-status attempt failed (the daemon busy,
  // about 6 s), the hydration set projectLoading=false with exists=false:
  // GraphEnrichmentPipeline's "Initialize Trace Graph" hero, with a Build
  // button, for a project that has a graph. Nothing asked again for an idle
  // project, so it stayed until a re-switch.
  function failFor(h: ReturnType<typeof setupTrace>, pid: string) {
    const answer = h.fns.getTraceStatus.getMockImplementation()!
    h.fns.getTraceStatus.mockImplementation(async (p: string) => {
      if (p === pid) throw new Error('timed out')
      return answer(p)
    })
    return () => h.fns.getTraceStatus.mockImplementation(answer)
  }
  const askedFor = (h: ReturnType<typeof setupTrace>, pid: string) =>
    h.fns.getTraceStatus.mock.calls.filter(([p]) => p === pid).length

  it('a trace status that keeps failing reads as loading, and is asked for again', async () => {
    const h = setupTrace()
    await tick(10)
    const recover = failFor(h, B)
    h.rerender({ pid: B, events: {} })
    const from = h.renders.length
    await tick(7000)
    expect(askedFor(h, B)).toBe(3)
    expect(h.result.current.projectLoading).toBe(true)
    recover()
    await tick(5000)
    expect(askedFor(h, B)).toBe(4)
    expect(h.result.current.projectLoading).toBe(false)
    expect(h.result.current.traceStatus).toMatchObject({ exists: true, counts: COUNTS[B] })
    expect(h.renders.slice(from).filter((r) => !r.loading && !r.exists)).toEqual([])
  })

  it.each([
    ['the project changes', (h: ReturnType<typeof setupTrace>) => h.rerender({ pid: A, events: {} })],
    ['the hook unmounts', (h: ReturnType<typeof setupTrace>) => h.unmount()],
  ])('the trace-status retries stop when %s', async (_, leave) => {
    const h = setupTrace()
    await tick(10)
    failFor(h, B)
    h.rerender({ pid: B, events: {} })
    await tick(7000)
    expect(askedFor(h, B)).toBe(3)
    leave(h)
    await tick(120_000)
    expect(askedFor(h, B)).toBe(3)
  })

  it('functional updates still apply on the current project', async () => {
    const h = setupTrace()
    await tick(10)
    h.rerender({ pid: B, events: {} })
    await tick(10)
    await act(async () => { await h.result.current.handleRunFastSync() })
    expect(h.result.current.traceStatus).toMatchObject({ enabled: true, building: true, counts: COUNTS[B] })
  })
})

describe('useFileSystem with useTraceSystem — the file tree after a switch', () => {
  // Review (dash-2): useTraceSystem's completion handlers refresh the file
  // tree at +2 s (fast_sync, index_build) and +5/+15 s (deep_enrichment) for
  // the project they ran on, and fetchFileTree wrote whatever came back. A
  // switch inside that window put A's tree in B's FolderTree, and Knowledge
  // Scope toggles on it then saved A's paths as B's focus areas. App passes
  // fs.fetchFileTree as refreshFileTree, as composed here.
  afterEach(() => { vi.useRealTimers() })

  type TreeProps = { pid: string; events: Record<string, unknown>; indexTask?: { status: string; task_id: string } }

  function setupTree(filesDelayMs: Record<string, number> = {}) {
    vi.useFakeTimers()
    const fns: Record<string, ReturnType<typeof vi.fn>> = {
      getProjectFiles: vi.fn((pid: string) => new Promise((resolve) => setTimeout(
        () => resolve({ tree: [{ name: `${pid}-root`, type: 'folder' }] }), filesDelayMs[pid] ?? 0,
      ))),
      getTraceStatus: vi.fn(async () => ({ enabled: true, exists: true, building: false, counts: { nodes: 1, edges: 1 } })),
      getIncludedPaths: vi.fn(async () => ({ included_paths: [] })),
      getPathWeights: vi.fn(async () => ({ path_weights: {} })),
    }
    const treeClient = new Proxy(fns, {
      get(target, key: string) {
        if (!(key in target)) target[key] = vi.fn(async () => ({}))
        return target[key]
      },
    }) as unknown as ApiClient
    const traceDeps: Omit<UseTraceSystemDeps, 'configLoadedFor' | 'findActiveTask'> = {
      projectConfig: { trace: { enabled: true } } as unknown as ProjectConfig,
      setProjectConfig: vi.fn(), setConfigDirty: vi.fn(), resetDeepAnalysisStatus: vi.fn(),
      refreshStatus: vi.fn(), onResetSearch: vi.fn(), onError: vi.fn(),
    }
    const layoutApiRef = { current: null }
    const treeWrapper = ({ children }: { children: ReactNode }) => (
      <ApiClientProvider client={treeClient}>{children}</ApiClientProvider>
    )
    const hook = renderHook(
      ({ pid, events, indexTask }: TreeProps) => {
        const fs = useFileSystem(pid, { layoutApiRef })
        const trace = useTraceSystem(pid, {
          ...traceDeps,
          configLoadedFor: pid,
          pipelineEvents: events as UseTraceSystemDeps['pipelineEvents'],
          findActiveTask: (type) => (type === 'index_build' ? indexTask : undefined),
          refreshFileTree: fs.fetchFileTree,
        })
        return { fs, trace }
      },
      { wrapper: treeWrapper, initialProps: { pid: A, events: {} } as TreeProps },
    )
    return { ...hook, fns }
  }
  const tick = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
  const roots = (h: ReturnType<typeof setupTree>) => h.result.current.fs.fileTree.map((n) => n.name)
  const group = (name: string, phase: string) => ({ [A]: { project_id: A, [name]: { phase } } })

  it.each([
    ['fast_sync completes', 'fast_sync', 2500],
    ['deep_enrichment completes', 'deep_enrichment', 16_000],
  ])("A's refresh after %s does not land in B's tree", async (_, name, wait) => {
    const h = setupTree()
    await tick(10)
    expect(roots(h)).toEqual([`${A}-root`])
    h.rerender({ pid: A, events: group(name, 'running') })
    await tick(10)
    h.rerender({ pid: A, events: group(name, 'completed') })
    await tick(100)
    h.rerender({ pid: B, events: group(name, 'completed') })
    await tick(10)
    expect(roots(h)).toEqual([`${B}-root`])
    await tick(wait)
    expect(roots(h)).toEqual([`${B}-root`])
    expect(h.fns.getProjectFiles.mock.calls.slice(-1)).toEqual([[B]])
  })

  it("A's refresh after its index build does not land in B's tree", async () => {
    const h = setupTree()
    await tick(10)
    h.rerender({ pid: A, events: {}, indexTask: { status: 'running', task_id: 't' } })
    await tick(10)
    h.rerender({ pid: A, events: {}, indexTask: { status: 'completed', task_id: 't' } })
    await tick(100)
    h.rerender({ pid: B, events: {}, indexTask: { status: 'completed', task_id: 't' } })
    await tick(2500)
    expect(roots(h)).toEqual([`${B}-root`])
    expect(h.fns.getProjectFiles.mock.calls.slice(-1)).toEqual([[B]])
  })

  it("a fetch for the previous project, answered after the switch, is dropped", async () => {
    // useProjectManager's build polls call fetchFileTree with their
    // project, after a switch as well.
    const h = setupTree({ [A]: 1000 })
    await tick(1100)
    act(() => { void h.result.current.fs.fetchFileTree(A) })
    await tick(100)
    h.rerender({ pid: B, events: {} })
    await tick(10)
    expect(roots(h)).toEqual([`${B}-root`])
    await tick(1000)
    expect(roots(h)).toEqual([`${B}-root`])
  })

  it("a failed fetch for the previous project does not empty the next one's tree", async () => {
    const h = setupTree()
    await tick(10)
    let fail!: () => void
    h.fns.getProjectFiles.mockImplementationOnce(() => new Promise((_, reject) => { fail = () => reject(new Error('timed out')) }))
    act(() => { void h.result.current.fs.fetchFileTree(A) })
    h.rerender({ pid: B, events: {} })
    await tick(10)
    expect(roots(h)).toEqual([`${B}-root`])
    await act(async () => { fail() })
    await tick(10)
    expect(roots(h)).toEqual([`${B}-root`])
  })

  it("a folder expand for the previous project, answered after the switch, puts nothing in the next one's tree", async () => {
    // Both projects have a `shared/` folder. The expand merged A's children
    // into B's, and resolved with them, for FolderTree to merge as well; it
    // is refused instead, as [] would show B's folder loaded and empty.
    const h = setupTree()
    h.fns.getProjectFiles.mockImplementation((pid: string, path?: string) => new Promise((resolve) => setTimeout(
      () => resolve({ tree: path ? [{ name: `${pid}-child`, type: 'file' }] : [{ name: 'shared', type: 'folder', has_children: true }] }),
      path ? 500 : 0,
    )))
    await tick(10)
    let expand!: Promise<string>
    act(() => {
      expand = h.result.current.fs.handleLoadChildren('shared').then(
        (children) => `resolved ${JSON.stringify(children)}`, () => 'refused',
      )
    })
    await tick(100)
    h.rerender({ pid: B, events: {} })
    await tick(10)
    expect(h.result.current.fs.fileTree).toEqual([{ name: 'shared', type: 'folder', has_children: true }])
    await tick(500)
    expect(h.result.current.fs.fileTree).toEqual([{ name: 'shared', type: 'folder', has_children: true }])
    await expect(expand).resolves.toBe('refused')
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
