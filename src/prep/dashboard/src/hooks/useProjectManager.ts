import { useState, useCallback, useMemo, useRef, useEffect } from 'react'
import {
  useApiClient,
  type ProjectListItem,
  type ProjectConfig,
  type ProjectSummary,
  type ProjectStatus,
  type StatusState,
  type ProjectMode,
  type PriorityLevel,
  type PipelineMode,
  type VendorScanResult,
} from '@prep/ui'

// ── Types ────────────────────────────────────────────────────

export type GateState = 'idle' | 'gate1' | 'gate2'

// ── Helpers ──────────────────────────────────────────────────

function deriveStatus(ps: ProjectStatus | null, building: boolean): StatusState {
  if (building) return 'building'
  if (!ps) return 'pending'
  if (ps.building) return 'building'
  if (ps.stale) return 'stale'
  if (ps.index.exists) return 'fresh'
  return 'pending'
}

/**
 * Exported for the mapping tests under __tests__/ — the row indicator strip
 * reads ProjectSummary, so this mapper is the contract the whole strip rests on.
 */
export function toProjectSummary(p: ProjectListItem, ps: ProjectStatus | null, building: boolean): ProjectSummary {
  return {
    id: p.id,
    name: p.name,
    path: p.path,
    mode: p.mode ?? 'standalone',
    status: deriveStatus(ps, building),
    chunk_count: ps?.index.total_chunks,
    last_build_at: ps?.index.last_build_at ?? undefined,
    activity_status: p.activity_status,
    is_starred: p.config?.is_starred,
    priority_level: (p.config?.priority_level as PriorityLevel | undefined)
      ?? (p.config?.is_starred ? 'boost' : 'none'),
    // Persisted intent, not live watcher state — see the JSDoc on
    // ProjectSummary.auto_rebuild_enabled.
    auto_rebuild_enabled: p.config?.auto_rebuild?.enabled ?? false,
    // Mirrors deriveStatus's own guard above: `building` wins, then `!ps`
    // falls back to 'pending'. projectStatuses is never cleared, so a
    // previously-visited project still has real status to show.
    status_known: ps !== null || building,
    // Amendment A1: the backend refuses auto-build for reverse_engineer
    // projects (crud.py:377-383), so the panel toggle must be disabled for
    // those. Defaults to 'production' when absent.
    pipeline_mode: (p.config?.pipeline_mode as PipelineMode | undefined) ?? 'production',
  }
}

const DEFAULT_CONFIG: ProjectConfig = {
  include_globs: ['**/*.md', '**/*.py', '**/*.ts', '**/*.tsx', '**/*.js', '**/*.json'],
  exclude_globs: ['**/.git/**', '**/node_modules/**', '**/__pycache__/**', '**/.venv/**', '**/dist/**', '**/build/**', '**/.next/**'],
  max_file_bytes: 400_000,
  use_gitignore: true,
  trace: { enabled: false },
  auto_rebuild: { enabled: false, debounce_ms: 5000 },
  is_starred: false,
  priority_level: 'none' as PriorityLevel,
  max_branch_backups: 3,
}

// ── Dependencies ─────────────────────────────────────────────

export type ToastVariant = 'error' | 'warning' | 'info' | 'success'

export interface UseProjectManagerDeps {
  onError: (msg: string, variant?: ToastVariant) => void
  /** Start the file watcher (for auto-rebuild after build) */
  handleStartWatch?: () => Promise<void>
  /** Refresh watch status after watcher state change */
  refreshWatchStatus?: (projectId: string) => Promise<void>
  /** Refresh file tree after build completes */
  fetchFileTree?: (projectId: string) => Promise<void>
  /** Currently included paths in file tree (for selective build) */
  includedPaths?: Set<string>
  /** Whether auto-rebuild is enabled */
  /** True while hydration is in progress — suppress polls */
  isHydrating?: boolean
}

// ── Hook ─────────────────────────────────────────────────────

/**
 * Manages project list, selection, config, and build operations.
 * Self-hydrates project config on project change.
 * Extracted from App.tsx as part of SM-1 Phase C1.
 */
export function useProjectManager(deps: UseProjectManagerDeps) {
  const api = useApiClient()

  // Stable refs for callback deps that shouldn't trigger re-renders
  const onErrorRef = useRef(deps.onError)
  onErrorRef.current = deps.onError
  const startWatchRef = useRef(deps.handleStartWatch)
  startWatchRef.current = deps.handleStartWatch
  const refreshWatchRef = useRef(deps.refreshWatchStatus)
  refreshWatchRef.current = deps.refreshWatchStatus
  const fetchFileTreeRef = useRef(deps.fetchFileTree)
  fetchFileTreeRef.current = deps.fetchFileTree
  const includedPathsRef = useRef(deps.includedPaths)
  includedPathsRef.current = deps.includedPaths
  // Amendment A1: the per-project auto_rebuild.enabled is the authority for
  // whether a watcher should start after a build completes. Kept as a ref so
  // fireBuild's useCallback does not close over a stale projectConfig.
  // The assignment is deferred to after projectConfig is declared (line ~157)
  // to avoid the TDZ trap that contract §12 documents for selectedProject.
  const autoRebuildEnabledRef = useRef(false)
  const isHydratingRef = useRef(deps.isHydrating)
  isHydratingRef.current = deps.isHydrating

  // ── State ────────────────────────────────────────────────────

  const [projects, setProjects] = useState<ProjectListItem[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null)

  // Contract §12 — `selectedProject` is declared here, immediately after
  // `selectedProjectId`, and NOT under the `// ── Derived ──` banner where it
  // used to sit. A useCallback dependency array is an array literal evaluated
  // eagerly during render at the line it is written on, so any handler above
  // that banner naming `selectedProject` in its deps reads the binding inside
  // its temporal dead zone: TS2448 at compile time, and `ReferenceError:
  // Cannot access 'selectedProject' before initialization` on the hook's first
  // render — a blank dashboard. `projects` (:109) and `selectedProjectId`
  // (:110) are both above this line, so the memo itself is safe here.
  const selectedProject = useMemo(
    () => projects.find((p) => p.id === selectedProjectId) ?? null,
    [projects, selectedProjectId],
  )
  const [projectStatuses, setProjectStatuses] = useState<Record<string, ProjectStatus>>({})
  const [buildingProjects, setBuildingProjects] = useState<Set<string>>(new Set())
  const [transientCompleteProjects, setTransientCompleteProjects] = useState<Set<string>>(new Set())
  // 2026-05: Track per-project IDs whose /status polls have repeatedly
  // failed. The IndexStatusCard reads this to surface a "stats stale"
  // indicator instead of silently displaying pre-build numbers — the
  // dashboard would otherwise look healthy after a /status timeout
  // because the catch blocks below leave the prior status in state.
  const [projectStatusStale, setProjectStatusStale] = useState<Set<string>>(new Set())
  const pollFailureCountsRef = useRef<Record<string, number>>({})
  const STALE_AFTER_FAILURES = 3
  const [projectConfig, setProjectConfig] = useState<ProjectConfig>(DEFAULT_CONFIG)
  autoRebuildEnabledRef.current = projectConfig?.auto_rebuild?.enabled ?? false
  const [configDirty, setConfigDirty] = useState(false)
  // The project whose server config projectConfig holds; null while the
  // selection's config loads. Until it names the selection, projectConfig is
  // the DEFAULT_CONFIG placeholder (or, in the switch render, the previous
  // project's), which nothing may edit or save.
  const [configLoadedFor, setConfigLoadedFor] = useState<string | null>(null)
  // The current values, for an edit handed in by a callback of an earlier
  // render (handleProjectConfigChange).
  const selectedProjectIdRef = useRef(selectedProjectId)
  selectedProjectIdRef.current = selectedProjectId
  const configLoadedForRef = useRef(configLoadedFor)
  configLoadedForRef.current = configLoadedFor
  const projectConfigRef = useRef(projectConfig)
  projectConfigRef.current = projectConfig
  const projectsRef = useRef(projects)
  projectsRef.current = projects
  // The project whose config load failed every attempt (the toast says so):
  // its settings pages offer a Retry (retryConfigLoad), which re-runs the
  // load. App selects with the bare setter, so re-selecting the selected
  // project does nothing.
  const [configLoadFailedFor, setConfigLoadFailedFor] = useState<string | null>(null)
  const [configLoadRetry, setConfigLoadRetry] = useState(0)
  // A pending autosave, bound to the project its edit was made on: App's
  // debounce saves it to that project, and leaving the project saves it at
  // once (after handleSaveConfig below). It used to be the bare configDirty
  // flag, which a switch did not clear: the edit was lost, or the debounce
  // wrote the placeholder to the next project when its config was slow.
  const pendingSaveRef = useRef<{ projectId: string; config: ProjectConfig } | null>(null)
  // Projects whose delete is in flight, each with the pending edit it holds
  // back (null for none). Saved meanwhile, the edit would be written to a
  // project being deleted; dropped when the delete was sent, a refused (409)
  // or lost delete left the project showing an edit that was neither saved
  // nor pending. handleSaveConfig holds such a project's edit here instead
  // of saving it; the delete drops it once it succeeded, and saves it if not.
  const deletingRef = useRef(new Map<string, ProjectConfig | null>())
  // Each project's config writes in flight (trackConfigWrite: saveConfig,
  // the toggles below, useTraceSystem's trace diff). A load of the project
  // waits for them: the daemon runs a GET alongside a PUT, so A to B and back
  // inside the PUT leaving A sent reloaded A from before the edit, as loaded
  // and clean, and the next edit saved that over the edit. writesStartedRef
  // counts each project's writes, so a load can tell one started while it
  // waited or its GET was out (a toggle while the config loads) and load
  // again after it.
  const savesInFlightRef = useRef(new Map<string, Promise<unknown>>())
  const writesStartedRef = useRef(new Map<string, number>())
  const trackConfigWrite = useCallback(<T,>(projectId: string, write: Promise<T>): Promise<T> => {
    writesStartedRef.current.set(projectId, (writesStartedRef.current.get(projectId) ?? 0) + 1)
    const prior = savesInFlightRef.current.get(projectId)
    const all = prior ? Promise.allSettled([prior, write]) : write
    const landed = () => {
      if (savesInFlightRef.current.get(projectId) === all) savesInFlightRef.current.delete(projectId)
    }
    savesInFlightRef.current.set(projectId, all)
    all.then(landed, landed)
    return write
  }, [])
  // Bumped by every edit; App's debounce restarts on it, so a burst of edits
  // (typing into a number field) saves once, after the last. configDirty
  // stays true across the burst and handleSaveConfig is stable, so without
  // it the window ran from the first edit and saved a half-typed value.
  const [configEditRev, setConfigEditRev] = useState(0)
  // While its project's config is on screen the pending save follows it, so
  // a local change inside the debounce (an auto-build or pipeline-profile
  // toggle) rides along, as it did when the save read the live config.
  if (pendingSaveRef.current?.projectId === selectedProjectId && configLoadedFor === selectedProjectId) {
    pendingSaveRef.current.config = projectConfig
  }

  // ── Vendor-scan gate state ───────────────────────────────────
  const [gateState, setGateState] = useState<GateState>('idle')
  const [vendorScan, setVendorScan] = useState<VendorScanResult | null>(null)

  const markPollSuccess = useCallback((pid: string) => {
    pollFailureCountsRef.current[pid] = 0
    setProjectStatusStale((prev) => {
      if (!prev.has(pid)) return prev
      const next = new Set(prev)
      next.delete(pid)
      return next
    })
  }, [])

  const markPollFailure = useCallback((pid: string) => {
    const n = (pollFailureCountsRef.current[pid] ?? 0) + 1
    pollFailureCountsRef.current[pid] = n
    if (n >= STALE_AFTER_FAILURES) {
      setProjectStatusStale((prev) => {
        if (prev.has(pid)) return prev
        const next = new Set(prev)
        next.add(pid)
        return next
      })
    }
  }, [])

  // ── Fetch ────────────────────────────────────────────────────

  const refreshProjects = useCallback(async () => {
    try {
      const data = await api.listProjects()
      setProjects(data.projects)
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t load projects. Check your connection.', 'warning')
    }
  }, [api])

  const refreshStatus = useCallback(async (projectId: string) => {
    try {
      const status = await api.getProjectStatus(projectId)
      setProjectStatuses((prev) => ({ ...prev, [projectId]: status }))
      markPollSuccess(projectId)
      if (!status.building) {
        setBuildingProjects((prev) => {
          const next = new Set(prev)
          next.delete(projectId)
          return next
        })
      }
    } catch {
      // Silent for background polling, but track so the UI can surface
      // a "stats stale" indicator after repeated failures.
      markPollFailure(projectId)
    }
  }, [api, markPollSuccess, markPollFailure])

  // ── Self-hydrate on project change ───────────────────────────

  // (Also re-run by retryConfigLoad, once the config load has failed.)
  useEffect(() => {
    setConfigLoadedFor(null)
    setConfigLoadFailedFor(null)
    if (!selectedProjectId) return
    setProjectConfig(DEFAULT_CONFIG)
    // The effect owns its abort: the next switch (or unmount) cancels this
    // project's loads. It used to read the hydration controller's signal,
    // which App passes in before the controller runs; the controller aborts
    // it during the switch render, so every answer was dropped and
    // projectConfig stayed DEFAULT_CONFIG for every project in a production
    // build (StrictMode's dev double render re-read the ref after the swap).
    const ac = new AbortController()
    const signal = ac.signal
    // Hydrate project status with retry — the daemon may be busy with pipeline
    // work and time out on the first attempt. refreshStatus swallows errors
    // (correct for polling), so we call the API directly for hydration.
    const hydrateStatus = async (pid: string) => {
      const delays = [2000, 4000] // retry after 2s, then 4s
      for (let attempt = 0; attempt <= delays.length; attempt++) {
        if (signal.aborted) return
        try {
          const status = await api.getProjectStatus(pid)
          if (signal.aborted) return
          setProjectStatuses((prev) => ({ ...prev, [pid]: status }))
          markPollSuccess(pid)
          if (!status.building) {
            setBuildingProjects((prev) => { const next = new Set(prev); next.delete(pid); return next })
          }
          return // success
        } catch {
          markPollFailure(pid)
          if (attempt < delays.length) {
            await new Promise(r => setTimeout(r, delays[attempt]))
          }
        }
      }
    }
    void hydrateStatus(selectedProjectId)
    // Load project config, with the same retry: until it lands the project's
    // settings pages show a loading state and take no edit, so one timeout
    // left them stuck until the user switched away and back.
    const hydrateConfig = async (pid: string) => {
      const delays = [2000, 4000] // retry after 2s, then 4s
      for (let attempt = 0; attempt <= delays.length; attempt++) {
        try {
          let data: Awaited<ReturnType<typeof api.getProject>>
          for (;;) {
            // Counted before the wait, so a write made during it counts too:
            // read after, it was neither waited for nor counted, and the GET
            // beside it loaded the config from before it as clean.
            const writes = writesStartedRef.current.get(pid) ?? 0
            // After this project's writes in flight, if any (savesInFlightRef).
            await savesInFlightRef.current.get(pid)?.catch(() => {})
            if (signal.aborted) return
            data = await api.getProject(pid)
            if (signal.aborted) return
            // A write started since the count (a toggle, a Run click's trace
            // diff, before the config loaded): the answer may be from before
            // it. Load again once it has landed.
            if ((writesStartedRef.current.get(pid) ?? 0) === writes) break
          }
          const cfg = data.project.config
          if (cfg) {
            // Every field the server has, over DEFAULT_CONFIG. Phase 145
            // review (dash-3): a fixed field list left out advanced (the
            // trace limits), hard_limit_bytes, graph_engine and
            // pipeline_mode, so Trace & Indexing showed the default limits
            // and an edit of one saved it alone, over the others. Never on
            // the previous config, which may be another project's: `active`
            // leaked that way and re-promoted deactivated projects (F-65's
            // auto_config and deep_analysis_schedule come through too).
            setProjectConfig({
              ...DEFAULT_CONFIG,
              ...cfg,
              include_globs: cfg.include_globs ?? DEFAULT_CONFIG.include_globs,
              exclude_globs: cfg.exclude_globs ?? DEFAULT_CONFIG.exclude_globs,
              max_file_bytes: cfg.max_file_bytes ?? DEFAULT_CONFIG.max_file_bytes,
              use_gitignore: cfg.use_gitignore ?? DEFAULT_CONFIG.use_gitignore,
              trace: cfg.trace ?? DEFAULT_CONFIG.trace,
              auto_rebuild: cfg.auto_rebuild ?? DEFAULT_CONFIG.auto_rebuild,
            })
            setConfigDirty(false)
          }
          setConfigLoadedFor(pid)
          return // success
        } catch {
          if (attempt < delays.length) {
            await new Promise(r => setTimeout(r, delays[attempt]))
          }
        }
      }
      if (!signal.aborted) {
        setConfigLoadFailedFor(pid)
        onErrorRef.current('Couldn\u2019t load this project\u2019s settings. Open Settings to retry.', 'warning')
      }
    }
    void hydrateConfig(selectedProjectId)
    return () => ac.abort()
  }, [api, selectedProjectId, refreshStatus, configLoadRetry])

  const configLoadFailed = selectedProjectId !== null && configLoadFailedFor === selectedProjectId
  /** Loads the selected project's config again, once every attempt failed. */
  const retryConfigLoad = useCallback(() => {
    if (configLoadFailed) setConfigLoadRetry((n) => n + 1)
  }, [configLoadFailed])

  // Auto-select the first SELECTABLE project. Locked projects (archived, or
  // over the Free-tier slot limit) are excluded: ProjectList.tsx:75-85 refuses
  // to select them, and handleArchiveProject (:342) nulls the selection while
  // leaving the archived project in the list with activity_status 'locked'
  // (services/project_helpers.py:249-250 reports archived before the tier
  // branch, on every tier). Without the filter, archiving projects[0] from the
  // operations panel immediately re-selects the project just archived.
  useEffect(() => {
    if (selectedProjectId) return
    const selectable = projects.find((p) => p.activity_status !== 'locked')
    if (selectable) setSelectedProjectId(selectable.id)
  }, [projects, selectedProjectId])

  // ── Auto-poll while building (catches scope-triggered & other auto-builds) ──
  useEffect(() => {
    if (!selectedProjectId) return
    if (isHydratingRef.current) return
    const ps = projectStatuses[selectedProjectId]
    // Only start polling if the backend reports building but we didn't
    // initiate it ourselves (handleBuild already has its own poll loop).
    if (!ps?.building || buildingProjects.has(selectedProjectId)) return

    // F-11: bumped 2s -> 5s, added document.hidden pause + in-flight guard.
    let inFlight = false
    const tick = async () => {
      if (document.hidden || inFlight) return
      inFlight = true
      try {
        const status = await api.getProjectStatus(selectedProjectId)
        setProjectStatuses((prev) => ({ ...prev, [selectedProjectId]: status }))
        markPollSuccess(selectedProjectId)
        if (!status.building) {
          clearInterval(poll)
          setTransientCompleteProjects((prev) => new Set(prev).add(selectedProjectId))
          setTimeout(() => {
            setTransientCompleteProjects((prev) => {
              const next = new Set(prev)
              next.delete(selectedProjectId)
              return next
            })
          }, 5000)
          void fetchFileTreeRef.current?.(selectedProjectId)
        }
      } catch {
        // Silent for polling — but track repeated failures so the
        // IndexStatusCard can show "stats stale" instead of leaving
        // the user staring at pre-build numbers indefinitely.
        markPollFailure(selectedProjectId)
      } finally {
        inFlight = false
      }
    }
    const poll = setInterval(tick, 5000)

    return () => clearInterval(poll)
  }, [api, selectedProjectId, projectStatuses, buildingProjects, markPollSuccess, markPollFailure])

  // ── Actions ──────────────────────────────────────────────────

  const handleAddProject = useCallback(async (path: string, name: string, mode: ProjectMode, indexPath?: string) => {
    try {
      const data = await api.createProject({ path, name, mode, ...(indexPath ? { index_path: indexPath } : {}) })
      setProjects((prev) => [...prev, data.project])
      setSelectedProjectId(data.project.id)
      if (data.warning) {
        onErrorRef.current(data.warning, 'warning')
      }
      return data.project
    } catch (e) {
      const msg = e instanceof Error ? e.message : 'Couldn\u2019t add project.'
      onErrorRef.current(msg, 'error')
      throw e
    }
  }, [api])

  const handleArchiveProject = useCallback(async (projectId: string) => {
    try {
      const { project } = await api.archiveProject(projectId)
      setSelectedProjectId((prev) => prev === projectId ? null : prev)
      await refreshProjects()
      return project
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t archive project.', 'error')
      throw e
    }
  }, [api, refreshProjects])

  const handleUnarchiveProject = useCallback(async (projectId: string) => {
    try {
      const { project } = await api.unarchiveProject(projectId)
      await refreshProjects()
      return project
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t unarchive project.', 'error')
      throw e
    }
  }, [api, refreshProjects])

  const fireBuild = useCallback(async () => {
    if (!selectedProjectId) return
    const paths = [...(includedPathsRef.current ?? [])]
    // If the frontend has explicit selections, send them.
    // Otherwise, pass undefined so the backend falls back to the
    // project config's stored included_paths (which may have been
    // set in a previous session or by the watcher).
    const sendPaths = paths.length > 0 ? paths : undefined
    try {
      setBuildingProjects((prev) => new Set(prev).add(selectedProjectId))
      await api.buildProject(selectedProjectId, false, sendPaths)
      // Poll status until build completes
      const poll = setInterval(async () => {
        try {
          const status = await api.getProjectStatus(selectedProjectId)
          setProjectStatuses((prev) => ({ ...prev, [selectedProjectId]: status }))
          markPollSuccess(selectedProjectId)
          if (!status.building) {
            clearInterval(poll)
            setBuildingProjects((prev) => {
              const next = new Set(prev)
              next.delete(selectedProjectId)
              return next
            })
            // Transient complete state for 5s
            setTransientCompleteProjects((prev) => new Set(prev).add(selectedProjectId))
            setTimeout(() => {
              setTransientCompleteProjects((prev) => {
                const next = new Set(prev)
                next.delete(selectedProjectId)
                return next
              })
            }, 5000)
            void refreshStatus(selectedProjectId)
            void fetchFileTreeRef.current?.(selectedProjectId)
            if (autoRebuildEnabledRef.current) {
              startWatchRef.current?.().then(() => refreshWatchRef.current?.(selectedProjectId)).catch(() => {})
            }
          }
        } catch (e) {
          console.warn('Poll failed', e)
          markPollFailure(selectedProjectId)
        }
      }, 2000)
    } catch (e) {
      setBuildingProjects((prev) => {
        const next = new Set(prev)
        next.delete(selectedProjectId)
        return next
      })
      onErrorRef.current(e instanceof Error ? e.message : 'Build failed — check logs for details.', 'error')
    }
  }, [api, selectedProjectId, refreshStatus, markPollSuccess, markPollFailure])

  const handleBuild = useCallback(async () => {
    if (!selectedProjectId) return
    try {
      let scan = await api.getVendorScan(selectedProjectId)
      // v1 refresh heuristic: if status is still 'pending' and scanned_at is 0,
      // this is either a legacy project or a daemon-crash case where pending is
      // permanent. Force a fresh rescan.
      if (scan.status === 'pending' && scan.scanned_at === 0) {
        scan = await api.rescanVendor(selectedProjectId)
      }
      setVendorScan(scan)
      // Gate 1 (gitignore hygiene): only fires for canonical install dirs that
      // belong in .gitignore. Vendor Pre-Exclude (mechanism 2) already pushed
      // vcpkg/cesium-native/etc. into exclude_globs at scan time — those show
      // up pre-excluded in the file tree, no modal needed.
      if (scan.gitignore_gaps.length > 0) {
        setGateState('gate1')
        return
      }
    } catch (e) {
      // If vendor scan fails (e.g. endpoint not yet deployed, transient 500,
      // network blip), fall through to fire the build directly rather than
      // blocking the user. Log so the failure is debuggable in the console.
      console.warn('[handleBuild] vendor scan failed, proceeding without gate:', e)
    }
    await fireBuild()
  }, [api, selectedProjectId, fireBuild])

  // Gate 1: "Fix .gitignore First" — recommended path. Modal closes; user
  // goes to their editor, fixes .gitignore, comes back, re-clicks Initialize.
  const handleGate1FixFirst = useCallback(() => setGateState('idle'), [])

  // Gate 1: "Force Exclude in SourcePrep" — available but not recommended.
  // Mechanism (3): adds the canonical-name gap globs to exclude_globs as a
  // SourcePrep-side workaround. .gitignore stays broken for every other tool.
  const handleGate1ForceExclude = useCallback(async () => {
    if (!selectedProjectId) {
      setGateState('idle')
      return
    }
    const gapRelPaths = (vendorScan?.gitignore_gaps ?? []).map((g) => g.rel_path)
    try {
      await api.applyVendorProposals(selectedProjectId, {
        exclude: gapRelPaths,
        dismiss: [],
        add_to_gitignore: [],
      })
    } catch (e) {
      onErrorRef.current(
        e instanceof Error ? e.message : 'Force-exclude failed',
        'error',
      )
    }
    setGateState('idle')
    await fireBuild()
  }, [api, selectedProjectId, vendorScan, fireBuild])

  // Gate 1: "Continue Anyway" — proceed without any SourcePrep-side workaround.
  // Walker still respects whatever IS in .gitignore.
  const handleGate1Continue = useCallback(() => {
    setGateState('idle')
    void fireBuild()
  }, [fireBuild])

  // Post-scan notice: when the background sniffer completes, surface a small
  // info toast so the user knows pre-excludes have been applied to the file
  // tree. Only fires once per scan completion (status transitions to
  // 'complete'); never fires for 'pending' or 'failed' states.
  const lastNoticeKeyRef = useRef<string | null>(null)
  useEffect(() => {
    if (!selectedProjectId) return
    if (!vendorScan || vendorScan.status !== 'complete') return
    // Key by project + scan time so we don't re-notify on every render.
    const key = `${selectedProjectId}::${vendorScan.scanned_at}`
    if (lastNoticeKeyRef.current === key) return
    lastNoticeKeyRef.current = key
    const total = vendorScan.auto_excluded.length + vendorScan.proposed.length
    if (total === 0) return
    onErrorRef.current(
      `Pre-excluded ${total} ${total === 1 ? 'directory' : 'directories'} — review in the file tree.`,
      'info',
    )
  }, [selectedProjectId, vendorScan])

  /** Saves a config edit to its project. */
  const saveConfig = useCallback(async (projectId: string, config: ProjectConfig) => {
    try {
      // `active` is owned exclusively by handleToggleActive's dedicated
      // write path. Including it here re-promoted deactivated projects to
      // active across project switches whenever the local state had
      // drifted from the persisted value.
      // The project's next config load waits for it (savesInFlightRef).
      await trackConfigWrite(projectId, api.updateProject(projectId, {
        config: {
          include_globs: config.include_globs,
          exclude_globs: config.exclude_globs,
          max_file_bytes: config.max_file_bytes,
          hard_limit_bytes: config.hard_limit_bytes,
          use_gitignore: config.use_gitignore,
          trace: config.trace,
          auto_rebuild: config.auto_rebuild,
          graph_engine: config.graph_engine,
          advanced: config.advanced,
        },
      }))
      // The row indicators read projects[].config, and the Settings "Live
      // updates" toggle writes auto_rebuild.enabled through this very path
      // (settings/v2/pages/TraceIndexing.tsx:53-63). Without this the row kept
      // the pre-save value until a reload. Refetch rather than merge locally:
      // the server can rewrite what it was sent (api/routers/projects/crud.py
      // forces auto_rebuild.enabled = False for a reverse_engineer project),
      // so only its response is authoritative.
      await refreshProjects()
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t save settings. Please try again.', 'warning')
    }
  }, [api, refreshProjects, trackConfigWrite])

  /** Saves the pending edit to the project it was made on (pendingSaveRef). */
  const handleSaveConfig = useCallback(async () => {
    const pending = pendingSaveRef.current
    pendingSaveRef.current = null
    setConfigDirty(false)
    if (!pending) return
    const { projectId, config } = pending
    // Its project's delete is in flight: held for the delete to settle.
    if (deletingRef.current.has(projectId)) {
      deletingRef.current.set(projectId, config)
      return
    }
    await saveConfig(projectId, config)
  }, [saveConfig])

  // Leaving a project (a switch, a deselect, unmount) saves its pending edit
  // now: the same switch cancels App's debounce, and the next project's
  // placeholder is no place to save it.
  useEffect(() => () => { void handleSaveConfig() }, [selectedProjectId, handleSaveConfig])

  // The project's pending edit waits for the answer (deletingRef).
  const handleDeleteProject = useCallback(async (projectId: string, purge: boolean = false) => {
    deletingRef.current.set(projectId, null)
    try {
      await api.deleteProject(projectId, purge)
      deletingRef.current.delete(projectId)
      if (pendingSaveRef.current?.projectId === projectId) {
        pendingSaveRef.current = null
        setConfigDirty(false)
      }
      setProjects((prev) => prev.filter((p) => p.id !== projectId))
      setSelectedProjectId((prev) => prev === projectId ? null : prev)
      // Re-fetch to ensure list is synchronized with backend
      await refreshProjects()
    } catch (e) {
      const held = deletingRef.current.get(projectId)
      deletingRef.current.delete(projectId)
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t delete project.', 'error')
      // The project stays, so the edit it held back is saved now. (One made
      // since and still pending is saved as any other, by App's debounce.)
      if (held) void saveConfig(projectId, held)
    }
  }, [api, refreshProjects, saveConfig])

  // An edit needs the selected project's own config under it: the
  // placeholder shown while that loads is not the project's to save. The
  // edit is made on the config of the render this callback came from, so
  // that render's project must still be the selection, loaded: Sources'
  // Detect Stack awaits the daemon, then calls the onChange it was rendered
  // with, and after a switch to B (loaded) it put A's config on screen as
  // B's, which B's next edit saved to B.
  const handleProjectConfigChange = useCallback((cfg: ProjectConfig) => {
    if (!selectedProjectId || configLoadedFor !== selectedProjectId) return
    if (selectedProjectIdRef.current !== selectedProjectId || configLoadedForRef.current !== selectedProjectId) return
    setProjectConfig(cfg)
    pendingSaveRef.current = { projectId: selectedProjectId, config: cfg }
    setConfigDirty(true)
    setConfigEditRev((n) => n + 1)
  }, [selectedProjectId, configLoadedFor])

  // What useTraceSystem gets as setConfigDirty (handleEnableTrace marks its
  // change for the autosave): bound to the selected project like an edit,
  // and refused on the placeholder.
  const markConfigDirty = useCallback((dirty: boolean) => {
    if (!dirty) {
      pendingSaveRef.current = null
      setConfigDirty(false)
      return
    }
    if (!selectedProjectId || configLoadedFor !== selectedProjectId) return
    pendingSaveRef.current = { projectId: selectedProjectId, config: projectConfig }
    setConfigDirty(true)
    setConfigEditRev((n) => n + 1)
  }, [selectedProjectId, configLoadedFor, projectConfig])

  const handleDetectStack = useCallback(async () => {
    if (!selectedProjectId) throw new Error("No project selected")
    return await api.detectStack(selectedProjectId)
  }, [api, selectedProjectId])

  // The toggles below also change the selected project's loaded config, so
  // a pending Settings save carries the change (Phase 145 review, dash-1).
  // Their callbacks outlive the render they were made in, so the selection
  // is read from the refs: handleSetAutoBuild compared with selectedProject
  // under deps that never named it (the first render's null), the loaded
  // config kept auto-run on, and the next Settings edit saved it back on.
  // The placeholder shown while the config loads is not the project's to
  // change; the load, waiting for the toggle's write, shows it.
  const patchLoadedConfig = useCallback((projectId: string | null, patch: (prev: ProjectConfig) => ProjectConfig) => {
    if (!projectId || projectId !== selectedProjectIdRef.current || configLoadedForRef.current !== projectId) return
    setProjectConfig(patch)
  }, [])

  // The project's auto_rebuild as known here, for a toggle that writes it
  // (dash-6): its loaded config while it is the selection (a pending edit of
  // debounce_ms included), else the project list's. Sent whole: crud.py
  // replaced auto_rebuild until Phase 145, and dropped what was left out.
  const knownAutoRebuild = useCallback((projectId: string): Partial<ProjectConfig['auto_rebuild']> => (
    (projectId === selectedProjectIdRef.current && configLoadedForRef.current === projectId
      ? projectConfigRef.current.auto_rebuild
      : projectsRef.current.find((p) => p.id === projectId)?.config?.auto_rebuild) ?? {}
  ), [])

  const handleToggleActive = useCallback(async (projectId: string, active: boolean, touch: boolean = false) => {
    // Optimistic UI update: immediately update the project summary activity_status so the toggle is responsive
    setProjects(prev => prev.map(p => {
      if (p.id === projectId) {
        return {
          ...p,
          // If we are making it active, just say active. If we are turning it off, it's inactive.
          // Note: free tier projects can't be toggled, so this only runs on Pro tier projects anyway.
          activity_status: active ? 'active' : 'inactive',
          config: { ...(p.config || {}), active } as ProjectConfig
        };
      }
      return p;
    }));

    patchLoadedConfig(projectId, prev => ({ ...prev, active }));

    try {
      // F-69: When deactivating, cancel running pipelines FIRST (fire-and-forget).
      // The pipeline cancel is async — the UI toggle is already optimistic.
      if (!active) {
        api.cancelPipeline(projectId, 'fast_sync').catch(() => {});
        api.cancelPipeline(projectId, 'deep_enrichment').catch(() => {});
        api.cancelPipeline(projectId, 'finalize').catch(() => {});
      }
      // Send the active flag directly — F-63 merge preserves other config fields
      const res = await trackConfigWrite(projectId, api.updateProject(projectId, {
        config: { active },
        touch, // If true, bumps updated_at (needed for Free tier slot stealing)
      }));
      // Refresh to ensure we have the authoritative state
      refreshProjects();
      
      // If the backend sent a warning (e.g. for performance limit), show it as a toast
      if (res.warning) {
        onErrorRef.current(res.warning, 'warning');
      }
    } catch (e) {
      // Revert on error
      refreshProjects();
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t update project status. Please try again.', 'warning');
    }
  }, [api, refreshProjects, patchLoadedConfig, trackConfigWrite]);

  /**
   * Amendment A1: dedicated write path for auto-build, independent of
   * handleSaveConfig (which closes over a stale projectConfig) and of
   * handleToggleActive (which owns the `active` / MCP-exposure flag).
   * Optimistic local update + api.updateProject, then refreshProjects
   * because the server can reject or rewrite the value.
   *
   * Phase 145 review (dash-6): it writes auto_rebuild alone. It read the
   * whole config and wrote it back, so a Settings edit saved while the read
   * was out was put back to its old value. The star and priority toggles and
   * the pipeline profile below did the same.
   */
  const handleSetAutoBuild = useCallback(async (projectId: string, enabled: boolean) => {
    const autoRebuild = { ...knownAutoRebuild(projectId), enabled }
    setProjects(prev => prev.map(p => {
      if (p.id === projectId) {
        return {
          ...p,
          config: {
            ...(p.config || {}),
            auto_rebuild: { ...(p.config?.auto_rebuild ?? {}), enabled },
          } as ProjectConfig,
        };
      }
      return p;
    }));

    patchLoadedConfig(projectId, prev => ({
      ...prev,
      auto_rebuild: { ...prev.auto_rebuild, enabled },
    }));

    try {
      await trackConfigWrite(projectId, api.updateProject(projectId, { config: { auto_rebuild: autoRebuild } }));
      refreshProjects();
    } catch (e) {
      refreshProjects();
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t update auto-build setting. Please try again.', 'warning');
    }
  }, [api, refreshProjects, patchLoadedConfig, knownAutoRebuild, trackConfigWrite]);

  /**
   * Pipeline profile picker (Plan 2026-09-08 O6): 'production' runs the
   * standard 15-stage pipeline; 'reverse_engineer' selects the archeology
   * profile — file watchers refuse it and the backend force-disables
   * auto_rebuild, which the optimistic update mirrors.
   */
  const handleSetPipelineMode = useCallback(async (projectId: string, mode: PipelineMode) => {
    const applyMode = (config: ProjectConfig | undefined): ProjectConfig => ({
      ...(config || {}),
      pipeline_mode: mode,
      ...(mode === 'reverse_engineer'
        ? { auto_rebuild: { ...(config?.auto_rebuild ?? {}), enabled: false } }
        : {}),
    } as ProjectConfig);
    // What the write sends: the profile, and auto-run off with it for
    // reverse_engineer (crud.py turns it off as well).
    const diff: Partial<ProjectConfig> = {
      pipeline_mode: mode,
      ...(mode === 'reverse_engineer'
        ? { auto_rebuild: { ...knownAutoRebuild(projectId), enabled: false } }
        : {}),
    };

    setProjects(prev => prev.map(p => {
      if (p.id === projectId) {
        return { ...p, config: applyMode(p.config) };
      }
      return p;
    }));

    patchLoadedConfig(projectId, applyMode);

    try {
      await trackConfigWrite(projectId, api.updateProject(projectId, { config: diff }));
      refreshProjects();
    } catch (e) {
      refreshProjects();
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t update the pipeline profile. Please try again.', 'warning');
    }
  }, [api, refreshProjects, patchLoadedConfig, knownAutoRebuild, trackConfigWrite]);

  const handleToggleStar = useCallback(async (projectId: string, isStarred: boolean) => {
    setProjects(prev => prev.map(p => {
      if (p.id === projectId) {
        return {
          ...p,
          config: { ...p.config, is_starred: isStarred } as ProjectConfig
        };
      }
      return p;
    }));

    patchLoadedConfig(projectId, prev => ({ ...prev, is_starred: isStarred }));

    try {
      await trackConfigWrite(projectId, api.updateProject(projectId, {
        config: { is_starred: isStarred },
        touch: false, // Don't bump updated_at just for starring
      }));
      refreshProjects();
    } catch (e) {
      refreshProjects();
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t update starred status. Please try again.', 'warning');
    }
  }, [api, refreshProjects, patchLoadedConfig, trackConfigWrite]);

  /** Cycle priority: none → boost → exclusive → none. */
  const handleCyclePriority = useCallback(async (projectId: string) => {
    // Read current level from local state
    const currentProject = projects.find((p: ProjectListItem) => p.id === projectId);
    const currentConfig = currentProject?.config;
    const currentLevel: PriorityLevel = (currentConfig?.priority_level as PriorityLevel | undefined)
      ?? (currentConfig?.is_starred ? 'boost' : 'none');
    const next: PriorityLevel = currentLevel === 'none' ? 'boost'
      : currentLevel === 'boost' ? 'exclusive'
      : 'none';

    // Optimistic: update local state immediately
    setProjects(prev => prev.map(p => {
      if (p.id === projectId) {
        return {
          ...p,
          config: {
            ...p.config,
            is_starred: next !== 'none',
            priority_level: next,
          } as ProjectConfig
        };
      }
      // If setting exclusive, clear any other project's exclusive status
      if (next === 'exclusive' && (p.config?.priority_level as PriorityLevel) === 'exclusive') {
        return {
          ...p,
          config: {
            ...p.config,
            is_starred: false,
            priority_level: 'none' as PriorityLevel,
          } as ProjectConfig
        };
      }
      return p;
    }));

    patchLoadedConfig(projectId, prev => ({ ...prev, is_starred: next !== 'none', priority_level: next }));
    if (next === 'exclusive' && projectId !== selectedProjectIdRef.current) {
      // We just took exclusive lock from the currently selected project
      patchLoadedConfig(selectedProjectIdRef.current, prev => (prev.priority_level === 'exclusive'
        ? { ...prev, is_starred: false, priority_level: 'none' }
        : prev));
    }

    try {
      await trackConfigWrite(projectId, api.updateProject(projectId, {
        config: { is_starred: next !== 'none', priority_level: next },
        touch: false,
      }));
      refreshProjects();
    } catch (e) {
      refreshProjects();
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t update priority. Please try again.', 'warning');
    }
  }, [api, projects, refreshProjects, patchLoadedConfig, trackConfigWrite]);

  /**
   * Set a named priority level directly — what the panel's radios call.
   *
   * `handleCyclePriority` (`:637`) cycles none -> boost -> exclusive -> none.
   * A radio group names a level, and a cycler cannot express "leave it where
   * it is", so wiring the radios to it would be a bug rather than a reuse.
   *
   * The body below is `handleCyclePriority`'s, unchanged, including the
   * success-path `refreshProjects()` at `:690`. That call is not optional: the
   * optimistic pass above it clears whichever OTHER project the local cache
   * says held exclusive, and the registry is the authority —
   * `pipeline_scheduler.set_priority` is invoked only for the project named in
   * the request (`src/prep/api/routers/projects/crud.py:468-480`), and never
   * rewrites the other project's persisted config. Without the refetch the
   * list keeps the guess until something unrelated refreshes it.
   *
   * The selected project's loaded config takes the change through
   * patchLoadedConfig, which reads the selection from refs (dash-1).
   */
  const handleSetPriority = useCallback(async (projectId: string, next: PriorityLevel) => {
    setProjects(prev => prev.map(p => {
      if (p.id === projectId) {
        return {
          ...p,
          config: {
            ...p.config,
            is_starred: next !== 'none',
            priority_level: next,
          } as ProjectConfig
        };
      }
      // Exclusive is singular: taking it clears whoever held it.
      if (next === 'exclusive' && (p.config?.priority_level as PriorityLevel) === 'exclusive') {
        return {
          ...p,
          config: {
            ...p.config,
            is_starred: false,
            priority_level: 'none' as PriorityLevel,
          } as ProjectConfig
        };
      }
      return p;
    }));

    patchLoadedConfig(projectId, prev => ({ ...prev, is_starred: next !== 'none', priority_level: next }));
    if (next === 'exclusive' && projectId !== selectedProjectIdRef.current) {
      // We just took the exclusive lock from the currently selected project.
      patchLoadedConfig(selectedProjectIdRef.current, prev => (prev.priority_level === 'exclusive'
        ? { ...prev, is_starred: false, priority_level: 'none' }
        : prev));
    }

    try {
      await trackConfigWrite(projectId, api.updateProject(projectId, {
        config: { is_starred: next !== 'none', priority_level: next },
        touch: false,
      }));
      refreshProjects();
    } catch (e) {
      refreshProjects();
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t update priority. Please try again.', 'warning');
    }
  }, [api, refreshProjects, patchLoadedConfig, trackConfigWrite]);

  // ── Derived ──────────────────────────────────────────────────

  const projectStatus = selectedProjectId ? projectStatuses[selectedProjectId] ?? null : null
  const projectStatusUnreachable = selectedProjectId ? projectStatusStale.has(selectedProjectId) : false

  const projectSummaries = useMemo(
    () => projects.map((p) => toProjectSummary(p, projectStatuses[p.id] ?? null, buildingProjects.has(p.id))),
    [projects, projectStatuses, buildingProjects],
  )

  // ── Return ───────────────────────────────────────────────────

  return {
    // State (read-only)
    projects,
    selectedProjectId,
    selectedProject,
    projectStatus,
    projectStatusUnreachable,
    projectSummaries,
    projectConfig,
    configLoadedFor,
    configLoadFailed,
    configDirty,
    configEditRev,
    buildingProjects,
    transientCompleteProjects,
    // Vendor-scan gate state
    gateState,
    vendorScan,
    // Selection
    setSelectedProjectId,
    // Fetch
    refreshProjects,
    refreshStatus,
    // Actions
    handleAddProject,
    handleArchiveProject,
    handleUnarchiveProject,
    handleDeleteProject,
    handleBuild,
    handleSaveConfig,
    handleProjectConfigChange,
    retryConfigLoad,
    handleDetectStack,
    handleToggleActive,
    handleSetAutoBuild,
    handleSetPipelineMode,
    handleToggleStar,
    handleCyclePriority,
    handleSetPriority,
    // Gate 1 handlers (three actions per spec)
    handleGate1FixFirst,
    handleGate1ForceExclude,
    handleGate1Continue,
    // Internal setters needed by other hooks (e.g. useTraceSystem needs setProjectConfig)
    setProjectConfig,
    setConfigDirty: markConfigDirty,
    trackConfigWrite,
  }
}
