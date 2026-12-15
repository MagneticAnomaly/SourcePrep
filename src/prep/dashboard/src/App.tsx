import { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import { FileText } from 'lucide-react'
import type {
  AdvancedConfig,
  AtlasStatus,
  UserRole,
  PipelineProvenance,
  DaemonCodeFreshness,
  WorkspaceSection,
  WorkspaceNavBadge,
  ExploreSubTab,
  HealthSubTab,
  RightAuxTab,
  WorkspaceBanner,
  WorkspaceSubTabItem,
  WorkspaceAIGatewayPill,
  OverviewFreshnessSummary,
} from '@prep/ui'
import {
  useApiClient,
  useToast,
  useEventStream,
  pipelineHeadline,
  WorkspaceShell,
  ProjectHeader,
  OverviewCanvas,
  UnifiedSearchView,
  RagFileTreeView,
  ProjectRowOverflowMenu,
  ProjectList,
  PipelineDock,
  ArcheologyPreflightModal,
  AddProjectModal,
  GitignoreHygieneModal,
  ConfirmDialog,
  EmptyState,
} from '@prep/ui'
import { StartupScreen } from './components/StartupScreen'
import { useUpdateBanner } from './components/UpdateBanner'
import { SettingsOverlay } from './components/settings/v2/SettingsOverlay'
import { renderSettingsPage } from './components/settings/v2/pages'
import type { AppearanceMode } from './components/settings/v2/pages/Appearance'
import type { SettingsPageId } from './components/settings/v2/routeParser'
import { useLicenseSystem } from './hooks/useLicenseSystem'
import { useLLMConfig } from './hooks/useLLMConfig'
import { useDeepAnalysis } from './hooks/useDeepAnalysis'
import { useWatchSystem } from './hooks/useWatchSystem'
import { useArcheologyPreflight } from './hooks/useArcheologyPreflight'
import { useTraceSystem } from './hooks/useTraceSystem'
import { useEnrichment } from './hooks/useEnrichment'
import { useSearchContext } from './hooks/useSearchContext'
import { useFileSystem } from './hooks/useFileSystem'
import { useProjectManager } from './hooks/useProjectManager'
import { useHydrationController } from './hooks/useHydrationController'
import { useProjectScopedState } from './hooks/useProjectScopedState'
import { useDashboardPanels } from './hooks/useDashboardPanels'
import { useAuditSystem } from './hooks/useAuditSystem'
import { useOpportunitiesSystem } from './hooks/useOpportunitiesSystem'
import { useArchitectureSystem } from './hooks/useArchitectureSystem'
import { useConceptSystem } from './hooks/useConceptSystem'
import { useAgentActivity } from './hooks/useAgentActivity'

// ── App ──────────────────────────────────────────────────────

function App() {
  const api = useApiClient()
  const toast = useToast()

  const showToast = useCallback(
    (text: string, variant: 'error' | 'warning' | 'info' | 'success' = 'error', duration?: number) => {
      toast.push({
        title: text,
        variant: variant === 'warning' ? 'warn' : variant,
        durationMs: duration ?? (variant === 'error' ? 10_000 : 5_000),
      })
    },
    [toast],
  )

  // ── Connection state ───────────────────────────────────────
  const [isConnected, setIsConnected] = useState(false)
  const [isDaemonUnhealthy, setIsDaemonUnhealthy] = useState(false)
  const [staleCode, setStaleCode] = useState<DaemonCodeFreshness | null>(null)
  const [staleCodeDismissedAt, setStaleCodeDismissedAt] = useState(0)

  useEffect(() => {
    let interval: ReturnType<typeof setInterval>
    let failCount = 0
    const FAIL_THRESHOLD = 3

    const checkHealth = async () => {
      if (document.hidden) return
      try {
        const health = await api.getHealth()
        setStaleCode(health.code?.stale ? health.code : null)
        if (!isConnected) setIsConnected(true)
        failCount = 0
        setIsDaemonUnhealthy(false)
      } catch {
        failCount++
        if (isConnected && failCount >= FAIL_THRESHOLD) {
          setIsDaemonUnhealthy(true)
        }
      }
    }

    const onVisibilityChange = () => {
      if (!document.hidden && isConnected) {
        failCount = 0
        setIsDaemonUnhealthy(false)
        void checkHealth()
      }
    }

    if (isConnected) {
      interval = setInterval(checkHealth, 5000)
      void checkHealth()
      document.addEventListener('visibilitychange', onVisibilityChange)
    }

    return () => {
      clearInterval(interval)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [api, isConnected])

  // ── Global workspace navigation state ──────────────────────
  const [loading, setLoading] = useState(true)
  const [addModalOpen, setAddModalOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; name: string } | null>(null)
  const [preflightProjectId, setPreflightProjectId] = useState<string | null>(null)

  const [activeSection, setActiveSection] = useState<WorkspaceSection>('overview')
  const [navHistory, setNavHistory] = useState<WorkspaceSection[]>([])
  const [pipelineDockExpanded, setPipelineDockExpanded] = useState(false)
  const [exploreTab, setExploreTab] = useState<ExploreSubTab>('search')
  const [healthTab, setHealthTab] = useState<HealthSubTab>('audit')
  const [auxOpen, setAuxOpen] = useState(false)
  const [auxTab, setAuxTab] = useState<RightAuxTab>('logs')
  const [inspectorMode, setInspectorMode] = useState<'files' | 'concepts'>('files')

  const sectionLabels: Record<WorkspaceSection, string> = {
    overview: 'Overview',
    pipeline: 'Graph Enrichment',
    scope: 'Knowledge Scope',
    explore: 'Explore',
    health: 'Knowledge Health',
  }
  const prevSection = navHistory[navHistory.length - 1] ?? null
  const stageBackLabel = prevSection ? `Back to ${sectionLabels[prevSection]}` : 'Overview'
  const stageBackTitle = prevSection ? `Back to ${sectionLabels[prevSection]}` : 'Back to Overview'

  const handlePipelineDockExpand = useCallback((expanded: boolean) => {
    setPipelineDockExpanded(expanded)
    if (expanded) {
      setFastCollapsed(false)
      setDeepCollapsed(false)
      setFinalizeCollapsed(false)
    }
  }, [])

  const navigateToSection = useCallback(
    (next: WorkspaceSection) => {
      if (next === 'pipeline') {
        handlePipelineDockExpand(true)
        return
      }
      if (next === activeSection) return
      if (next === 'overview') {
        setNavHistory([])
      } else {
        setNavHistory((hist) =>
          hist[hist.length - 1] === activeSection ? hist : [...hist, activeSection],
        )
      }
      setActiveSection(next)
    },
    [activeSection, handlePipelineDockExpand],
  )

  const handleStageBack = useCallback(() => {
    if (navHistory.length === 0) {
      setActiveSection('overview')
      return
    }
    const prev = navHistory[navHistory.length - 1]
    setNavHistory((hist) => hist.slice(0, -1))
    setActiveSection(prev)
  }, [navHistory])

  const handleCloseStageToOverview = useCallback(() => {
    setNavHistory([])
    setActiveSection('overview')
  }, [])

  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return localStorage.getItem('prep_sidebar_collapsed') === '1'
    } catch {
      return false
    }
  })
  useEffect(() => {
    try {
      localStorage.setItem('prep_sidebar_collapsed', sidebarCollapsed ? '1' : '0')
    } catch {
      /* private mode */
    }
  }, [sidebarCollapsed])

  // ── Appearance preferences (Dark default, with Light / Computer override) ──
  const [uiMode, setUiMode] = useState<AppearanceMode>(() => {
    try {
      if (localStorage.getItem('prep_ui_mode_v2') === '1') {
        const saved = localStorage.getItem('prep_ui_mode')
        if (saved === 'dark' || saved === 'light' || saved === 'system') return saved
      }
    } catch {
      /* private mode */
    }
    return 'dark'
  })
  const [systemPrefersDark, setSystemPrefersDark] = useState<boolean>(() =>
    typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches
      ? true
      : false,
  )
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const sync = () => setSystemPrefersDark(mq.matches)
    sync()
    mq.addEventListener('change', sync)
    return () => mq.removeEventListener('change', sync)
  }, [])
  const resolvedColorMode: 'light' | 'dark' =
    uiMode === 'system' ? (systemPrefersDark ? 'dark' : 'light') : uiMode

  const openSettingsAt = useCallback((page: SettingsPageId, focus?: string) => {
    const next = new URL(window.location.href)
    next.searchParams.set('settings', page)
    if (focus) next.searchParams.set('focus', focus)
    else next.searchParams.delete('focus')
    window.history.pushState(window.history.state, '', next.toString())
    window.dispatchEvent(new PopStateEvent('popstate'))
  }, [])
  /** Settings → AI Models, optionally scrolled to one row (a role key,
   *  `embedding`, `providers` or `archeology`). */
  const openAIModels = useCallback((focus?: string) => openSettingsAt('ai-models', focus), [openSettingsAt])

  const [fastCollapsed, setFastCollapsed] = useState<boolean>(true)
  const [deepCollapsed, setDeepCollapsed] = useState<boolean>(true)
  const [finalizeCollapsed, setFinalizeCollapsed] = useState<boolean>(true)
  const [maxActiveProjects, setMaxActiveProjects] = useState<number | 'infinite'>('infinite')
  const [globalAdvanced, setGlobalAdvanced] = useState<AdvancedConfig>({
    checkpoint_interval: 500,
    min_edge_confidence: 0.5,
    chunk_max_chars: 2000,
    chunk_overlap_chars: 200,
    md_chunk_max_chars: 1800,
    md_chunk_min_chars: 350,
  })
  const [schedulerStatus, setSchedulerStatus] = useState<any>(null)
  const [computeNodes, setComputeNodes] = useState<any[]>([])
  const [devRoleOverride, setDevRoleOverride] = useState<UserRole | null>(() => {
    const stored = localStorage.getItem('prep_dev_role_override')
    return stored ? (stored as UserRole) : null
  })
  const [globalConfig, setGlobalConfig] = useState<{
    developer_debug_mode?: boolean
    exploratory_testing_mode?: boolean
    developer_show_dev_panels?: boolean
  }>({})
  const [adminPolicy, setAdminPolicy] = useState<any>(null)

  // ── License (hook) ─────────────────────────────────────────
  const {
    licenseStatus,
    licenseKeyInput,
    setLicenseKeyInput,
    licenseLoading,
    licenseError,
    devTierOverride,
    fetchLicense,
    handleActivateLicense,
    handleDeactivateLicense,
    handleDevTierOverrideChange,
  } = useLicenseSystem()

  const effectiveTier = devTierOverride ?? licenseStatus?.license?.tier ?? 'free'

  const licTier = licenseStatus?.license?.tier
  useEffect(() => {
    if (licTier) project.refreshProjects()
  }, [licTier]) // eslint-disable-line react-hooks/exhaustive-deps

  // "Open AI Gateway" events (from older surfaces) land on Settings → AI Models.
  useEffect(() => {
    const handler = () => openAIModels()
    window.addEventListener('prep:open-ai-gateway', handler)
    return () => window.removeEventListener('prep:open-ai-gateway', handler)
  }, [openAIModels])

  // ── Watch & Project Manager ─────────────────────────────────
  const watchHookPlaceholder = useRef<ReturnType<typeof useWatchSystem> | null>(null)
  const fetchFileTreeRef = useRef<((projectId: string) => Promise<void>) | undefined>(undefined)
  const includedPathsRef = useRef<Set<string>>(new Set())
  const hydrationIsHydratingRef = useRef(false)

  const project = useProjectManager({
    onError: (msg, variant) => showToast(msg, variant),
    handleStartWatch: async () => {
      await watchHookPlaceholder.current?.handleStartWatch?.()
    },
    refreshWatchStatus: async (pid) => {
      await watchHookPlaceholder.current?.refreshWatchStatus?.(pid)
    },
    fetchFileTree: async (pid) => {
      await fetchFileTreeRef.current?.(pid)
    },
    includedPaths: includedPathsRef.current,
    isHydrating: hydrationIsHydratingRef.current,
  })
  const {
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
    transientCompleteProjects,
    setSelectedProjectId,
    refreshProjects,
    refreshStatus,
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
    handleSetPriority,
    handleSetPipelineMode,
    gateState,
    vendorScan,
    handleGate1FixFirst,
    handleGate1ForceExclude,
    handleGate1Continue,
    setProjectConfig,
    setConfigDirty,
    trackConfigWrite,
  } = project

  useEffect(() => {
    setNavHistory([])
  }, [selectedProjectId])

  // ⌘, (Ctrl+, on non-Mac) opens the settings overlay
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = navigator.platform.includes('Mac') ? e.metaKey : e.ctrlKey
      if (!mod || e.key !== ',') return
      const current = new URLSearchParams(window.location.search).get('settings')
      if (current) return
      e.preventDefault()
      openSettingsAt(selectedProjectId ? 'sources' : 'appearance')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selectedProjectId, openSettingsAt])

  // ── Archeology pre-flight ───────────────────────────────────
  const {
    preflightOpen,
    preflight,
    preflightLoading,
    openPreflight,
    closePreflight,
    authorizePreflight,
  } = useArcheologyPreflight(preflightProjectId ?? selectedProjectId, {
    onError: (msg, variant) => showToast(msg, variant),
  })

  const handleLaunchArcheologyPreflight = useCallback(
    (targetId?: string) => {
      const pid = targetId ?? selectedProjectId
      if (!pid) return
      setPreflightProjectId(pid)
      void openPreflight(pid)
    },
    [openPreflight, selectedProjectId],
  )

  const handleCancelArcheology = useCallback(() => {
    if (!selectedProjectId) return
    void api.cancelPipeline(selectedProjectId, 'archeology')
  }, [api, selectedProjectId])

  const handleDiscardArcheology = useCallback(() => {
    if (!selectedProjectId) return
    void api.discardArcheology(selectedProjectId)
  }, [api, selectedProjectId])

  const handleRerunArcheology = useCallback(() => {
    if (!selectedProjectId) return
    setPreflightProjectId(selectedProjectId)
    void openPreflight(selectedProjectId)
  }, [openPreflight, selectedProjectId])

  // ── Hydration controller (Phase 70) ─────────────────────────
  const hydration = useHydrationController(selectedProjectId)
  hydrationIsHydratingRef.current = hydration.isHydrating

  const exclusiveProjectId = useMemo(() => {
    const exc = projectSummaries.find((p) => p.priority_level === 'exclusive')
    return exc?.id ?? null
  }, [projectSummaries])

  // ── Search + Context ────────────────────────────────────────
  const {
    query,
    setQuery,
    searchK,
    setSearchK,
    minScore,
    setMinScore,
    searchLoading,
    searchResults,
    selectedChunk,
    setSelectedChunk,
    contextK,
    setContextK,
    contextMaxChars,
    setContextMaxChars,
    contextIncludeSources,
    setContextIncludeSources,
    contextIncludeScores,
    setContextIncludeScores,
    contextStructured,
    setContextStructured,
    contextIncludeAtlas,
    setContextIncludeAtlas,
    context,
    contextMeta,
    handleSearch,
    handleGetContext,
    handleCopyContext,
    resetSearch,
  } = useSearchContext(selectedProjectId, { onError: (msg, variant) => showToast(msg, variant) })

  // ── File system ─────────────────────────────────────────────
  const {
    fileTree,
    pathWeights,
    includedPaths,
    pinnedPaths,
    pinnedFiles,
    fetchFileTree,
    handleLoadChildren,
    handlePathWeightChange,
    handleToggleInclude,
    clearIncludedPaths,
    handlePinFile,
    handleUnpinFile,
    handleLoadFileContent,
  } = useFileSystem(selectedProjectId, { signal: hydration.signal })
  includedPathsRef.current = includedPaths

  // ── Watch ───────────────────────────────────────────────────
  const { watchStatus, watchLoading, refreshWatchStatus, handleStartWatch, handleStopWatch } =
    useWatchSystem(selectedProjectId, {
      onError: (msg, variant) => showToast(msg, variant ?? 'warning'),
    })
  watchHookPlaceholder.current = {
    watchStatus,
    watchLoading,
    refreshWatchStatus,
    handleStartWatch,
    handleStopWatch,
  }
  fetchFileTreeRef.current = fetchFileTree

  // ── Deep analysis ───────────────────────────────────────────
  const {
    deepAnalysisSchedule,
    setDeepAnalysisSchedule,
    setDeepAnalysisStatus,
    fetchDeepAnalysisStatus,
    budgetUsage,
    tokenUsageData,
  } = useDeepAnalysis(selectedProjectId, {
    onError: (msg, variant) => showToast(msg, variant),
    projectConfig,
    configLoadedFor,
    setProjectConfig,
  })

  // ── Lazy-fetched secondary domain hooks ─────────────────────
  const audit = useAuditSystem(hydration.hydratedProjectId, {
    signal: hydration.signal,
    isHydrating: hydration.isHydrating,
    visibleProjectId: selectedProjectId,
    enabled: activeSection === 'health' && healthTab === 'audit',
  })

  const opportunities = useOpportunitiesSystem(hydration.hydratedProjectId, {
    signal: hydration.signal,
    isHydrating: hydration.isHydrating,
    visibleProjectId: selectedProjectId,
    enabled: activeSection === 'health' && healthTab === 'opportunities',
    pollPipelineAgent: false,
  })

  const architecture = useArchitectureSystem(hydration.hydratedProjectId, {
    signal: hydration.signal,
    visibleProjectId: selectedProjectId,
    enabled: activeSection === 'explore' && exploreTab === 'architecture',
  })

  const concepts = useConceptSystem(hydration.hydratedProjectId, {
    signal: hydration.signal,
    visibleProjectId: selectedProjectId,
    enabled: activeSection === 'health' && healthTab === 'concepts',
  })

  // ── Honest local MCP agent supervision telemetry ────────────
  const { agentActivity } = useAgentActivity(selectedProjectId, {
    activityStatus: selectedProject?.activity_status ?? 'active',
    fallbackObservations: (projectStatus as any)?.observations,
  })

  // ── Event Stream ────────────────────────────────────────────
  const eventsUrl = import.meta.env.DEV
    ? `http://${window.location.hostname}:8400/events`
    : `${api.baseUrl}/events`
  const { logs, tasks, clearLogs, pipelineEvents, scopeEvents } = useEventStream(
    eventsUrl,
    1000,
  )

  const findActiveTask = useCallback(
    (type: 'index_build' | 'trace_build') => {
      if (!selectedProjectId) return undefined
      const matching = Object.values(tasks).filter(
        (t) =>
          t.task_id.startsWith(`${type}:${selectedProjectId}`) &&
          (t.status === 'running' || t.status === 'completed'),
      )
      return matching.find((t) => t.status === 'running') ?? matching[matching.length - 1]
    },
    [tasks, selectedProjectId],
  )

  // Pipeline status stays live on Overview and whenever Right Aux Pipeline is open
  const tracePipelinePanelVisible =
    activeSection === 'overview' || (auxOpen && auxTab === 'pipeline')

  const {
    inferredEdgesStatus,
    inferredEdgesRunning,
    augmentationStatus,
    augmenting,
    validating,
    epistemicStatus,
    epistemicRunning,
    groupReasoningRunning,
    moduleStatus,
    clusterRunning,
    atlasStatus: pipelineAtlasStatus,
    deepeningStatus,
    deepeningRunning,
    knowledgeStatus,
    deepKnowledgeStatus,
    fastKnowledgeBuilding,
    deepKnowledgeBuilding,
    groupReasoningStatus,
    rulesStatus,
    conceptsStatus,
    auditPipelineStatus,
    antibodiesStatus,
    archeologyStatus,
    finalizeRunning,
    finalizeCurrentStage,
    fastCurrentStage,
    deepCurrentStage,
    fastSyncPhase,
    deepEnrichmentPhase,
    finalizePhase,
    pipelineGroups,
    pipelineLastRuns,
    zeroOutputStages,
    handleRunAugmentation,
    handleRunEpistemic,
    handleRunModuleSynthesis,
    handleRunDeepening,
    handleRunKnowledgeBuild,
    handlePausePipeline,
    handleResumePipeline,
    handleSwapModel,
    fastPaused,
    deepPaused,
    finalizePaused,
    fastPausedStage,
    deepPausedStage,
    finalizePausedStage,
    resetAll: resetEnrichment,
    rehydrate: rehydrateEnrichment,
    refreshStageDataFromPipeline,
    triggerRebuild,
    stopRebuild,
  } = useEnrichment(selectedProjectId, {
    onError: (msg, variant) => showToast(msg, variant),
    pipelineEvents,
    onDeepCompleted: () => {
      void fetchAtlas()
      void fetchProvenance()
    },
    onFastCompleted: () => {
      void fetchProvenance()
    },
    onFinalizeCompleted: () => {
      void fetchProvenance()
      void concepts.handleRefresh()
      void audit.refresh()
    },
    signal: hydration.signal,
    isHydrating: hydration.isHydrating,
    enrichmentPanelVisible: tracePipelinePanelVisible,
  })

  // ── Atlas & Pipeline Provenance ─────────────────────────────
  const [atlasStatus, setAtlasStatus] = useProjectScopedState<AtlasStatus>(selectedProjectId)
  const [pipelineProvenance, setPipelineProvenance] =
    useProjectScopedState<PipelineProvenance>(selectedProjectId)

  const fetchProvenance = useCallback(
    async (signal?: AbortSignal) => {
      if (!selectedProjectId || signal?.aborted) return
      const pid = selectedProjectId
      try {
        const data = await api.getPipelineProvenance(pid)
        if (signal?.aborted) return
        setPipelineProvenance(pid, data)
      } catch {
        /* Provenance not available yet */
      }
    },
    [api, selectedProjectId, setPipelineProvenance],
  )

  const fetchAtlas = useCallback(
    async (signal?: AbortSignal) => {
      if (!selectedProjectId || signal?.aborted) return
      const pid = selectedProjectId
      try {
        const data = await api.getAtlas(pid)
        if (signal?.aborted) return
        setAtlasStatus(pid, data)
      } catch {
        /* Atlas not available yet */
      }
    },
    [api, selectedProjectId, setAtlasStatus],
  )

  // ── Trace system ────────────────────────────────────────────
  const {
    projectLoading,
    traceStatus,
    traceCoverage,
    fetchTraceCoverage,
    handleBuildTrace,
    handleEnableTrace,
    handleSearchTrace,
    handleGetTraceNode,
    handleGetTraceNeighbors,
    handleTraceAll,
    handleRetraceStale,
    handleAddExcludePattern,
    handleRemoveExcludePattern,
    handleRunFastSync,
    handleRunAll,
    handleDestroyIndex,
    handleRebuildPipeline,
    handleDestroyEnrichmentFull,
    handleDestroyFinalizeFull,
    handleDestroyCodeIndex,
  } = useTraceSystem(selectedProjectId, {
    projectConfig,
    setProjectConfig,
    setConfigDirty,
    configLoadedFor,
    trackConfigWrite,
    resetDeepAnalysisStatus: () => setDeepAnalysisStatus({} as any),
    refreshStatus,
    onResetSearch: resetSearch,
    onError: (msg, variant) => showToast(msg, variant),
    findActiveTask,
    pipelineEvents,
    startWatch: handleStartWatch,
    stopWatch: handleStopWatch,
    refreshWatchStatus,
    refreshFileTree: fetchFileTree,
    clearIncludedPaths,
    resetEnrichment,
    resetAtlas: () => setAtlasStatus(selectedProjectId, null),
    rehydrateEnrichment,
    fetchProvenance,
    pausePipeline: handlePausePipeline,
    signal: hydration.signal,
    isHydrating: hydration.isHydrating,
  })

  // ── Settings v2: Project autosave wiring ────────────────────
  const [projectSaving, setProjectSaving] = useState(false)
  useEffect(() => {
    if (!configDirty || !selectedProjectId || configLoadedFor !== selectedProjectId) return
    const t = window.setTimeout(() => {
      setProjectSaving(true)
      void handleSaveConfig().finally(() => setProjectSaving(false))
    }, 500)
    return () => window.clearTimeout(t)
  }, [configDirty, configEditRev, selectedProjectId, configLoadedFor, handleSaveConfig])

  // ── LLM config ──────────────────────────────────────────────
  const {
    llmConfig,
    setLLMConfig,
    availableModels,
    modelDetails,
    loadingModels,
    cloudModels,
    loadingCloudModels,
    testingSlot,
    testResults,
    llmSlotsStatus,
    handleLLMConfigChange,
    handleAddEndpoint,
    handleEditEndpoint,
    handleDeleteEndpoint,
    handleTestEndpoint,
    handleFetchModels,
    handleFetchCloudModels,
    handleTestModel,
    handleClearTestResult,
    handleDownloadModel,
    markLLMConfigClean,
    fetchLLMSlotsStatus,
  } = useLLMConfig({
    onSwapModel: handleSwapModel,
    onWarnings: (warnings) => {
      for (const w of warnings) showToast(w, 'warning', 7000)
    },
  })

  // ── Theme effect (canonical Dark / Light — clears any stale data-prep-theme) ──
  useEffect(() => {
    const root = document.documentElement
    root.removeAttribute('data-prep-theme')
    if (resolvedColorMode === 'dark') {
      root.classList.add('dark')
      root.setAttribute('data-theme', 'dark')
    } else {
      root.classList.remove('dark')
      root.setAttribute('data-theme', 'light')
    }
    const metaColorScheme = document.querySelector('meta[name="color-scheme"]')
    if (metaColorScheme) {
      metaColorScheme.setAttribute('content', resolvedColorMode)
    }
    try {
      if (localStorage.getItem('prep_ui_mode_v2') === '1') {
        localStorage.setItem('prep_ui_mode', uiMode)
      }
      localStorage.removeItem('prep_ui_theme')
      localStorage.removeItem('prep_bg_image')
    } catch {
      /* private mode */
    }
  }, [uiMode, resolvedColorMode])

  useEffect(() => {
    if (typeof window === 'undefined') return
    const handleStorage = (e: StorageEvent) => {
      if (e.key !== 'prep_ui_mode' && e.key !== 'prep_ui_mode_v2') return
      try {
        if (localStorage.getItem('prep_ui_mode_v2') !== '1') {
          setUiMode('dark')
          return
        }
        const next = localStorage.getItem('prep_ui_mode')
        if (next === 'dark' || next === 'light' || next === 'system') {
          setUiMode(next)
        }
      } catch {
        /* private mode */
      }
    }
    window.addEventListener('storage', handleStorage)
    return () => window.removeEventListener('storage', handleStorage)
  }, [])

  const handleUiModeChange = useCallback(
    (nextMode: AppearanceMode) => {
      setUiMode(nextMode)
      try {
        localStorage.setItem('prep_ui_mode', nextMode)
        localStorage.setItem('prep_ui_mode_v2', '1')
      } catch {
        /* private mode */
      }
      api
        .updateGlobalConfig({
          ui_preferences: { mode: nextMode, mode_v2: 2 },
        })
        .catch(() => {})
    },
    [api],
  )

  const handleMaxActiveProjectsChange = useCallback(
    (value: number | 'infinite') => {
      setMaxActiveProjects(value)
      api.updateGlobalConfig({ max_active_projects: value }).catch(() => {})
    },
    [api],
  )

  const handleDevRoleOverrideChange = useCallback((role: UserRole | null) => {
    setDevRoleOverride(role)
    if (role) localStorage.setItem('prep_dev_role_override', role)
    else localStorage.removeItem('prep_dev_role_override')
  }, [])

  const handleGlobalConfigChange = useCallback(
    (patch: Record<string, any>) => {
      setGlobalConfig((prev) => ({ ...prev, ...patch }))
      api.updateGlobalConfig(patch as any).catch(() => {})
    },
    [api],
  )

  const handleOpenAiGateway = useCallback(() => openAIModels(), [openAIModels])

  const handleGlobalAdvancedChange = useCallback(
    (patch: Partial<AdvancedConfig>) => {
      setGlobalAdvanced((prev) => ({ ...prev, ...patch }))
      api.updateAdvancedConfig(patch).catch(() => {})
    },
    [api],
  )

  const handleToggleGroupCollapsed = useCallback(
    (group: 'fast' | 'deep' | 'finalize') => {
      let nextFast = fastCollapsed
      let nextDeep = deepCollapsed
      let nextFin = finalizeCollapsed
      if (group === 'fast') {
        nextFast = !fastCollapsed
        setFastCollapsed(nextFast)
      }
      if (group === 'deep') {
        nextDeep = !deepCollapsed
        setDeepCollapsed(nextDeep)
      }
      if (group === 'finalize') {
        nextFin = !finalizeCollapsed
        setFinalizeCollapsed(nextFin)
      }
      api
        .updateGlobalConfig({
          pipeline_ui: {
            fast_collapsed: nextFast,
            deep_collapsed: nextDeep,
            finalize_collapsed: nextFin,
          },
        } as any)
        .catch(() => {})
    },
    [api, fastCollapsed, deepCollapsed, finalizeCollapsed],
  )

  const handleDestroyAtlas = useCallback(async () => {
    if (!selectedProjectId) return
    try {
      await api.destroyAtlas(selectedProjectId)
    } catch (e) {
      console.error('destroyAtlas failed', e)
    }
  }, [api, selectedProjectId])

  const handleDestroyGroupReasoning = useCallback(async () => {
    if (!selectedProjectId) return
    try {
      await api.destroyGroupReasoning(selectedProjectId)
    } catch (e) {
      console.error('destroyGroupReasoning failed', e)
    }
  }, [api, selectedProjectId])

  const handleDestroyDeepEnrichment = useCallback(async () => {
    if (!selectedProjectId) return
    try {
      await api.destroyDeepEnrichment(selectedProjectId)
    } catch (e) {
      console.error('destroyDeepEnrichment failed', e)
    }
  }, [api, selectedProjectId])

  // ── Scheduler status poll (visibility-gated) ────────────────
  useEffect(() => {
    if (!isConnected) return
    let inFlight = false
    const poll = async () => {
      if (document.hidden || inFlight) return
      inFlight = true
      try {
        const s = await api.getSchedulerStatus()
        setSchedulerStatus(s)
      } catch {
        // ignore
      } finally {
        inFlight = false
      }
    }
    void poll()
    const interval = setInterval(poll, 10_000)
    return () => clearInterval(interval)
  }, [isConnected, api])

  // License periodic validation + admin policy fetch
  useEffect(() => {
    if (!isConnected) return
    const validate = () => {
      api.validateLicense().catch(() => {})
    }
    api.getAdminPolicy().then(setAdminPolicy).catch(() => {})
    validate()
    const interval = setInterval(validate, 60 * 60 * 1000)
    return () => clearInterval(interval)
  }, [isConnected, api])

  // Compute nodes
  const refreshComputeNodes = useCallback(() => {
    api
      .getComputeNodes()
      .then((res) => setComputeNodes(res.nodes))
      .catch(() => {})
  }, [api])

  useEffect(() => {
    if (isConnected) refreshComputeNodes()
  }, [isConnected, refreshComputeNodes])

  const handleComputeNodeAdd = useCallback(
    async (node: any) => {
      await api.createComputeNode(node)
      refreshComputeNodes()
    },
    [api, refreshComputeNodes],
  )

  const handleComputeNodeUpdate = useCallback(
    async (nodeId: string, updates: any) => {
      await api.updateComputeNode(nodeId, updates)
      refreshComputeNodes()
    },
    [api, refreshComputeNodes],
  )

  const handleComputeNodeDelete = useCallback(
    async (nodeId: string) => {
      await api.deleteComputeNode(nodeId)
      refreshComputeNodes()
    },
    [api, refreshComputeNodes],
  )

  const handleEndpointNodeChange = useCallback(
    (endpointId: string, nodeId: string | null) => {
      const ep = llmConfig.saved_endpoints?.find((e: any) => e.id === endpointId)
      if (!ep) return
      handleEditEndpoint({ ...ep, compute_node_id: nodeId })
    },
    [llmConfig.saved_endpoints, handleEditEndpoint],
  )

  // ── Init: load projects + global config ─────────────────────
  useEffect(() => {
    if (!isConnected) return
    const init = async () => {
      try {
        await refreshProjects()
        try {
          const globalCfg = await api.getGlobalConfig()
          if (
            globalCfg.developer_debug_mode !== undefined ||
            globalCfg.developer_show_dev_panels !== undefined
          ) {
            setGlobalConfig((prev) => ({
              ...prev,
              ...(globalCfg.developer_debug_mode !== undefined && {
                developer_debug_mode: globalCfg.developer_debug_mode,
              }),
              ...(globalCfg.developer_show_dev_panels !== undefined && {
                developer_show_dev_panels: globalCfg.developer_show_dev_panels,
              }),
            }))
          }
          if (globalCfg.max_active_projects) {
            setMaxActiveProjects(globalCfg.max_active_projects)
          }
          if (globalCfg.llm_config) {
            setLLMConfig(globalCfg.llm_config)
          }
          setTimeout(() => markLLMConfigClean(), 100)
          if (globalCfg.ui_preferences) {
            const prefs = globalCfg.ui_preferences
            const hasLocalV2 = (() => {
              try {
                return localStorage.getItem('prep_ui_mode_v2') === '1'
              } catch {
                return false
              }
            })()
            if (
              !hasLocalV2 &&
              prefs.mode_v2 === 2 &&
              (prefs.mode === 'dark' || prefs.mode === 'light' || prefs.mode === 'system')
            ) {
              setUiMode(prefs.mode)
              try {
                localStorage.setItem('prep_ui_mode', prefs.mode)
                localStorage.setItem('prep_ui_mode_v2', '1')
              } catch {
                /* private mode */
              }
            }
          }
          if (globalCfg.pipeline_ui) {
            const pui = globalCfg.pipeline_ui
            if (typeof pui.fast_collapsed === 'boolean') setFastCollapsed(pui.fast_collapsed)
            if (typeof pui.deep_collapsed === 'boolean') setDeepCollapsed(pui.deep_collapsed)
            if (typeof pui.finalize_collapsed === 'boolean')
              setFinalizeCollapsed(pui.finalize_collapsed)
          }
        } catch {
          /* Global config not available */
        }
        void fetchLLMSlotsStatus()
        void fetchLicense()
      } catch {
        /* Error already surfaced */
      } finally {
        setLoading(false)
      }
    }
    void init()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshProjects, isConnected])

  useEffect(() => {
    if (!isConnected) return
    api.getAdvancedConfig().then(setGlobalAdvanced).catch(() => {})
  }, [api, isConnected])

  // Refresh project status when scope orchestrator signals a build
  useEffect(() => {
    const pid = hydration.hydratedProjectId
    if (!pid) return
    const se = scopeEvents[pid]
    if (se?.state === 'building' || se?.state === 'idle') {
      void refreshStatus(pid)
    }
  }, [scopeEvents, hydration.hydratedProjectId, refreshStatus])

  // Hydrate core project signals on project change (secondary Explore/Health tabs lazy-fetch)
  useEffect(() => {
    const pid = hydration.hydratedProjectId
    if (!pid) return
    const signal = hydration.signal
    setAtlasStatus(pid, null)
    setPipelineProvenance(pid, null)
    void refreshWatchStatus(pid)
    void fetchDeepAnalysisStatus()
    void fetchProvenance(signal)
  }, [hydration.hydratedProjectId]) // eslint-disable-line react-hooks/exhaustive-deps

  // Lazy-fetch Atlas when Explore › Atlas is active
  useEffect(() => {
    if (!hydration.hydratedProjectId) return
    if (activeSection === 'explore' && exploreTab === 'atlas') {
      void fetchAtlas(hydration.signal)
    }
  }, [activeSection, exploreTab, hydration.hydratedProjectId, hydration.signal, fetchAtlas])

  // Periodic provenance refresh while pipeline is running
  const anyPipelineRunning =
    augmenting ||
    validating ||
    inferredEdgesRunning ||
    epistemicRunning ||
    groupReasoningRunning ||
    clusterRunning ||
    deepeningRunning ||
    fastKnowledgeBuilding ||
    deepKnowledgeBuilding ||
    finalizeRunning

  useEffect(() => {
    if (!selectedProjectId || !anyPipelineRunning || hydration.isHydrating) return
    const signal = hydration.signal
    let inFlight = false
    const tick = async () => {
      if (document.hidden || inFlight || signal.aborted) return
      inFlight = true
      try {
        await fetchProvenance(signal)
      } finally {
        inFlight = false
      }
    }
    const interval = setInterval(tick, 15_000)
    return () => clearInterval(interval)
  }, [
    selectedProjectId,
    anyPipelineRunning,
    fetchProvenance,
    hydration.signal,
    hydration.isHydrating,
  ])

  // ── Composed Workspace Views (Plan B) ───────────────────────
  const {
    health,
    pipelineView,
    pipelineDockGroups,
    scopeControls,
    unifiedSearchProps,
    unifiedScopeProps,
    activeScopeName,
    excludedCount,
    exploreViews,
    healthViews,
    auxViews,
    mcpIntegration,
  } = useDashboardPanels({
    projectStatus,
    selectedProject,
    selectedProjectId,
    projectConfig,
    licenseTier: effectiveTier,
    scopeStatus: selectedProjectId ? scopeEvents[selectedProjectId] : undefined,
    logs,
    clearLogs,
    findActiveTask,
    transientComplete: selectedProjectId ? transientCompleteProjects.has(selectedProjectId) : false,
    tracePipelinePanelVisible,
    onInspectConcept: () => {
      setInspectorMode('concepts')
      setAuxTab('inspector')
      setAuxOpen(true)
    },
    onBackConceptDetail: () => setInspectorMode('files'),
    onCloseConceptDetail: () => {
      setInspectorMode('files')
      setAuxOpen(false)
    },
    onOpenAiModelsSettings: openAIModels,
    search: {
      query,
      setQuery,
      searchK,
      setSearchK,
      minScore,
      setMinScore,
      searchLoading,
      searchResults,
      selectedChunk,
      setSelectedChunk,
      handleSearch,
      contextK,
      setContextK,
      contextMaxChars,
      setContextMaxChars,
      contextIncludeSources,
      setContextIncludeSources,
      contextIncludeScores,
      setContextIncludeScores,
      contextStructured,
      setContextStructured,
      contextIncludeAtlas,
      setContextIncludeAtlas,
      context,
      contextMeta,
      handleGetContext,
      handleCopyContext,
    },
    files: {
      fileTree,
      includedPaths,
      handleToggleInclude,
      pathWeights,
      handlePathWeightChange,
      handleLoadChildren,
      pinnedPaths,
      pinnedFiles,
      handlePinFile,
      handleUnpinFile,
      handleLoadFileContent,
    },
    trace: {
      traceStatus,
      traceCoverage,
      projectLoading,
      handleRunAll,
      handleSetAutoBuild,
      handleSearchTrace,
      handleGetTraceNode,
      handleGetTraceNeighbors,
      handleBuildTrace,
      handleEnableTrace,
      handleTraceAll,
      handleRetraceStale,
      handleAddExcludePattern,
      handleRemoveExcludePattern,
      fetchTraceCoverage,
      handleRunFastSync,
    },
    enrichment: {
      pipelineProvenance,
      inferredEdgesStatus,
      inferredEdgesRunning,
      augmentationStatus,
      augmenting,
      validating,
      handleRunAugmentation,
      epistemicStatus,
      epistemicRunning,
      handleRunEpistemic,
      groupReasoningRunning,
      moduleStatus,
      clusterRunning,
      handleRunModuleSynthesis,
      deepeningStatus,
      deepeningRunning,
      handleRunDeepening,
      knowledgeStatus,
      deepKnowledgeStatus,
      fastKnowledgeBuilding,
      deepKnowledgeBuilding,
      handleRunKnowledgeBuild,
      handlePausePipeline,
      handleResumePipeline,
      fastPaused,
      deepPaused,
      finalizePaused,
      fastPausedStage,
      deepPausedStage,
      finalizePausedStage,
      fastCollapsed,
      deepCollapsed,
      finalizeCollapsed,
      onToggleGroupCollapsed: handleToggleGroupCollapsed,
      groupReasoningStatus,
      rulesStatus,
      conceptsStatus,
      auditPipelineStatus,
      antibodiesStatus,
      finalizeRunning,
      finalizeCurrentStage,
      fastCurrentStage,
      deepCurrentStage,
      fastSyncPhase,
      deepEnrichmentPhase,
      finalizePhase,
      pipelineGroups,
      pipelineLastRuns,
      zeroOutputStages,
      refreshStageDataFromPipeline,
      triggerRebuild,
      stopRebuild,
      archeologyStatus,
      onCancelArcheology: handleCancelArcheology,
      onDiscardArcheology: handleDiscardArcheology,
      onRerunArcheology: handleRerunArcheology,
    },
    llm: {
      llmConfig,
      llmSlotsStatus,
      handleLLMConfigChange,
      handleAddEndpoint,
      handleEditEndpoint,
      handleDeleteEndpoint,
      handleTestEndpoint,
      handleFetchModels,
      handleFetchCloudModels,
      handleTestModel,
      handleClearTestResult,
      handleDownloadModel,
      availableModels,
      modelDetails,
      loadingModels,
      testingSlot,
      testResults,
      cloudModels,
      loadingCloudModels,
      maxActiveProjects,
      onMaxActiveProjectsChange: handleMaxActiveProjectsChange,
      schedulerStatus,
      computeNodes,
      onComputeNodeAdd: handleComputeNodeAdd,
      onComputeNodeUpdate: handleComputeNodeUpdate,
      onComputeNodeDelete: handleComputeNodeDelete,
      onEndpointNodeChange: handleEndpointNodeChange,
    },
    deepAnalysis: { deepAnalysisSchedule, setDeepAnalysisSchedule, budgetUsage, tokenUsageData },
    atlas: {
      atlasStatus: atlasStatus
        ? ({
            ...atlasStatus,
            progress_current: pipelineAtlasStatus?.progress_current ?? atlasStatus.progress_current,
            progress_total: pipelineAtlasStatus?.progress_total ?? atlasStatus.progress_total,
            progress_baseline:
              pipelineAtlasStatus?.progress_baseline ?? atlasStatus.progress_baseline,
          } as typeof atlasStatus)
        : (pipelineAtlasStatus as typeof atlasStatus | null),
    },
    audit,
    opportunities,
    architecture,
    concepts,
  })

  // ── Single-source pipelineHeadline() across Header, Overview & Sidebar ──
  const headline = useMemo(
    () =>
      pipelineHeadline({
        live: pipelineGroups,
        lastRuns: pipelineLastRuns,
        barrier: health?.barrier,
        archeology: archeologyStatus,
        zeroOutputStages,
      }),
    [pipelineGroups, pipelineLastRuns, health?.barrier, archeologyStatus, zeroOutputStages],
  )

  const projectHeadlines = useMemo(
    () => (selectedProjectId ? { [selectedProjectId]: headline } : undefined),
    [selectedProjectId, headline],
  )

  // ── Q5 Composite Denominated Freshness Summary ──────────────
  const freshness: OverviewFreshnessSummary = useMemo(() => {
    const lastRunTimestamps = [
      pipelineLastRuns?.fast_sync?.finished_at,
      pipelineLastRuns?.deep_enrichment?.finished_at,
      pipelineLastRuns?.finalize?.finished_at,
      projectStatus?.trace?.last_build_at,
    ].filter((v): v is string => typeof v === 'string' && v.length > 0)

    const latestGraphTimestamp =
      lastRunTimestamps.sort((a, b) => Date.parse(b) - Date.parse(a))[0] ?? null

    const traceStaleCount = traceCoverage.summary?.stale ?? 0
    const untracedCount = traceCoverage.summary?.untraced ?? 0
    const ragStaleCount = projectStatus?.stale_count ?? 0
    const pendingPipelineCount = traceStaleCount + untracedCount
    const tracedFiles = traceCoverage.summary
      ? traceCoverage.summary.traced + (traceCoverage.summary.pending_embedding ?? 0)
      : undefined
    const coverageLoading = traceCoverage.loading && traceCoverage.summary == null

    const totalEnrichableNodes =
      epistemicStatus.total_file_nodes ||
      augmentationStatus?.total_nodes ||
      epistemicStatus.total_nodes ||
      0
    const enrichedNodes =
      totalEnrichableNodes > 0
        ? Math.min(epistemicStatus.enriched_nodes || 0, totalEnrichableNodes)
        : 0
    const deepComplete =
      (moduleStatus?.module_count ?? 0) > 0 &&
      (knowledgeStatus?.deep_chunks_embedded ?? 0) > 0 &&
      !(epistemicStatus.pipeline_running || epistemicStatus.running)

    const pendingFilesPreview = [
      ...traceCoverage.stale.slice(0, 4).map((f) => ({ path: f.path, kind: 'stale' as const })),
      ...traceCoverage.untraced
        .slice(0, 4)
        .map((f) => ({ path: f.path, kind: 'untraced' as const })),
    ].slice(0, 4)

    return {
      indexExists: projectStatus?.index.exists ?? false,
      traceEnabled: traceStatus.enabled,
      traceExists: traceStatus.exists,
      stale: (projectStatus?.stale ?? false) || traceStaleCount > 0 || ragStaleCount > 0,
      staleCount: traceStaleCount > 0 ? traceStaleCount : ragStaleCount,
      traceStaleCount,
      ragStaleCount,
      pendingPipelineCount,
      coverageLoading,
      untracedCount,
      coveragePct: traceCoverage.summary?.coverage_pct ?? null,
      tracedFiles,
      totalFiles: traceCoverage.summary?.total,
      totalChunks: projectStatus?.index.total_chunks || knowledgeStatus.chunks_embedded || 0,
      graphNodes: traceStatus.counts?.nodes,
      graphEdges: traceStatus.counts?.edges,
      enrichedNodes,
      totalEnrichableNodes,
      deepComplete,
      pendingFilesPreview,
      includedPathsList: [...includedPaths],
      activeScopeName,
      excludedCount,
      lastBuildAt: traceStatus.exists
        ? latestGraphTimestamp
        : (projectStatus?.index.last_build_at ?? null),
      lastError: projectStatus?.index.last_error?.message ?? null,
      statusUnreachable: projectStatusUnreachable,
    }
  }, [
    projectStatus,
    projectStatusUnreachable,
    traceStatus,
    traceCoverage,
    knowledgeStatus.chunks_embedded,
    knowledgeStatus.deep_chunks_embedded,
    epistemicStatus.enriched_nodes,
    epistemicStatus.total_file_nodes,
    epistemicStatus.total_nodes,
    epistemicStatus.pipeline_running,
    epistemicStatus.running,
    augmentationStatus?.total_nodes,
    moduleStatus?.module_count,
    pipelineLastRuns,
    includedPaths,
    activeScopeName,
    excludedCount,
  ])

  const navBadges = useMemo<Partial<Record<WorkspaceSection, WorkspaceNavBadge>>>(() => {
    const badges: Partial<Record<WorkspaceSection, WorkspaceNavBadge>> = {}
    if (headline.isAlert) {
      badges.pipeline = { count: '!', tone: 'error' }
    } else if (
      headline.state === 'running' ||
      headline.state === 'rebuilding' ||
      headline.state === 'queued'
    ) {
      badges.pipeline = { count: 'Live', tone: 'active' }
    } else if (freshness.pendingPipelineCount && freshness.pendingPipelineCount > 0) {
      badges.pipeline = { count: freshness.pendingPipelineCount, tone: 'warning' }
    }
    if (includedPaths.size > 0) {
      badges.scope = { count: includedPaths.size, tone: 'neutral' }
    }
    return badges
  }, [headline, freshness.pendingPipelineCount, includedPaths.size])

  // ── Unified in-flow BannerStack notices ─────────────────────
  const updateBanner = useUpdateBanner()
  const banners = useMemo<WorkspaceBanner[]>(() => {
    const list: WorkspaceBanner[] = []
    if (isDaemonUnhealthy) {
      list.push({
        id: 'daemon-lost',
        kind: 'daemon_lost',
        severity: 'error',
        message: 'Connection to local SourcePrep daemon lost. Attempting to reconnect…',
      })
    }
    if (staleCode && staleCode.changed_count > staleCodeDismissedAt && !isDaemonUnhealthy) {
      const sample = staleCode.changed[0]
        ? ` (${staleCode.changed[0]}${staleCode.changed_count > 1 ? ', …' : ''})`
        : ''
      list.push({
        id: 'stale-daemon',
        kind: 'stale_daemon',
        severity: 'warning',
        testId: 'stale-daemon-banner',
        message: `The SourcePrep daemon is running older code than disk: ${staleCode.changed_count} source file${staleCode.changed_count === 1 ? '' : 's'} changed${sample}. Restart the daemon to load them.`,
        dismissible: true,
        onDismiss: () => setStaleCodeDismissedAt(staleCode.changed_count),
      })
    }
    if (updateBanner) list.push(updateBanner)
    return list
  }, [isDaemonUnhealthy, staleCode, staleCodeDismissedAt, updateBanner])

  // ── Left Rail AI Gateway status pill ────────────────────────
  const aiGatewayPill = useMemo<WorkspaceAIGatewayPill>(() => {
    const nodes = schedulerStatus?.nodes ?? {}
    const activeWorkers = Object.values(nodes).reduce(
      (sum: number, n: any) => sum + (typeof n?.current_load === 'number' ? n.current_load : 0),
      0,
    )
    const slotList = llmSlotsStatus ? Object.values(llmSlotsStatus) : []
    const hasOffline = slotList.some(
      (s: any) => s && typeof s === 'object' && s.configured && s.connected === false,
    )
    if (hasOffline) {
      return { label: 'AI Gateway · Offline', status: 'offline', activeWorkers }
    }
    if (activeWorkers > 0) {
      return {
        label: `AI Gateway · ${activeWorkers} active`,
        status: 'active',
        activeWorkers,
      }
    }
    return { label: 'AI Gateway · Ready', status: 'ready', activeWorkers: 0 }
  }, [schedulerStatus, llmSlotsStatus])

  // ── Run / Pause single-authority handler ────────────────────
  const handleRunOrPause = useCallback(() => {
    if (!selectedProjectId) return
    if (headline.state === 'rebuilding') {
      void stopRebuild()
      return
    }
    if (
      headline.state === 'running' ||
      headline.state === 'queued' ||
      headline.state === 'pausing'
    ) {
      const targetGroup = headline.group ?? 'fast_sync'
      handlePausePipeline(targetGroup)
      return
    }
    if (headline.state === 'paused') {
      const targetGroup =
        headline.group ??
        (fastPaused ? 'fast_sync' : deepPaused ? 'deep_enrichment' : 'finalize')
      handleResumePipeline(targetGroup)
      return
    }
    if (!freshness.indexExists && !freshness.traceExists) {
      void handleBuild()
      return
    }
    handleRunAll()
  }, [
    selectedProjectId,
    headline,
    stopRebuild,
    handlePausePipeline,
    handleResumePipeline,
    fastPaused,
    deepPaused,
    freshness.indexExists,
    freshness.traceExists,
    handleBuild,
    handleRunAll,
  ])

  // ── Sub-tabs for Explore & Health ───────────────────────────
  const exploreSubTabs = useMemo<WorkspaceSubTabItem[]>(() => {
    const tabs: WorkspaceSubTabItem[] = [
      { id: 'search', label: 'Search' },
      { id: 'impact', label: 'Code Graph Explorer' },
      { id: 'atlas', label: 'Codebase Atlas' },
      { id: 'architecture', label: 'Architecture' },
    ]
    if (archeologyStatus?.enabled) {
      tabs.push({ id: 'blueprints', label: 'Subsystem Blueprints' })
    }
    return tabs
  }, [archeologyStatus?.enabled])

  const healthSubTabs = useMemo<WorkspaceSubTabItem[]>(
    () => [
      { id: 'audit', label: 'Codebase Audit', badge: audit.auditFindings.length || undefined },
      {
        id: 'opportunities',
        label: 'Opportunities',
        badge: opportunities.summary?.actionable_count || undefined,
      },
      { id: 'concepts', label: 'Concepts', badge: concepts.concepts.length || undefined },
    ],
    [
      audit.auditFindings.length,
      opportunities.summary?.actionable_count,
      concepts.concepts.length,
    ],
  )

  const activeSubTabs =
    activeSection === 'explore'
      ? exploreSubTabs
      : activeSection === 'health'
        ? healthSubTabs
        : undefined
  const activeSubTab =
    activeSection === 'explore'
      ? exploreTab
      : activeSection === 'health'
        ? healthTab
        : undefined

  const handleSubTabChange = useCallback(
    (tabId: string) => {
      if (activeSection === 'explore') setExploreTab(tabId as ExploreSubTab)
      else if (activeSection === 'health') setHealthTab(tabId as HealthSubTab)
    },
    [activeSection],
  )

  const alertCount = useMemo(() => {
    let count = 0
    if (headline.isAlert) count += 1
    if (freshness.lastError) count += 1
    count += agentActivity.alerts.length
    return count
  }, [headline.isAlert, freshness.lastError, agentActivity.alerts.length])

  const settingsPipelineRunning =
    inferredEdgesRunning ||
    augmenting ||
    validating ||
    epistemicRunning ||
    groupReasoningRunning ||
    clusterRunning ||
    deepeningRunning ||
    fastKnowledgeBuilding ||
    deepKnowledgeBuilding

  const selectedSummary = useMemo(
    () => projectSummaries.find((p) => p.id === selectedProjectId) ?? null,
    [projectSummaries, selectedProjectId],
  )

  // ── Loading state ───────────────────────────────────────────
  if (!isConnected || loading) {
    return (
      <StartupScreen
        apiBaseUrl={api.baseUrl}
        onReady={() => setIsConnected(true)}
        stage={isConnected ? 'initializing' : undefined}
        stageMessage={isConnected ? 'Loading projects and configuration…' : undefined}
      />
    )
  }

  // ── Render ──────────────────────────────────────────────────
  const rightAuxContent = (() => {
    switch (auxTab) {
      case 'logs':
      case 'pipeline':
        return auxViews.logConsoleView
      case 'ai':
        return auxViews.aiGatewayView
      case 'inspector':
        if (inspectorMode === 'concepts') return healthViews.conceptsDetail
        return (
          auxViews.pinnedFilesView ?? (
            <div className="py-12 text-center text-xs text-text-muted space-y-1.5">
              <p className="font-medium text-text">Inspector ready</p>
              <p>Select a Concept detail or pin a file from Knowledge Scope to inspect it here.</p>
            </div>
          )
        )
      case 'connect':
        return auxViews.mcpSnippetView
    }
  })()

  const stageContent = !selectedProject ? (
    <div className="h-full flex items-center justify-center p-8">
      <EmptyState
        icon={<FileText />}
        title="No Project Selected"
        description="Select a project from the sidebar or add a local repository to get started."
        action={{ label: 'Add Project', onClick: () => setAddModalOpen(true) }}
      />
    </div>
  ) : activeSection === 'overview' ? (
    <OverviewCanvas
      projectName={selectedProject.name}
      headline={headline}
      freshness={freshness}
      agent={agentActivity}
      mcpSnippetSlot={auxViews.mcpSnippetView}
      scopes={scopeControls.scopes}
      activeScopeId={scopeControls.activeScopeId}
      onSelectScope={scopeControls.onSelectScope}
      onCreateScope={scopeControls.onCreateScope}
      onInitializeIndex={() => void handleBuild()}
      initializing={projectStatus?.building ?? false}
      onQuickSearch={(q) => {
        setQuery(q)
        navigateToSection('explore')
        setExploreTab('search')
        void handleSearch(q)
      }}
      onOpenPipeline={() => navigateToSection('scope')}
      onOpenScope={() => navigateToSection('scope')}
      onOpenConnectIde={() => {
        setAuxTab('connect')
        setAuxOpen(true)
      }}
      onOpenIncidentLogs={() => {
        setAuxTab('logs')
        setAuxOpen(true)
      }}
      onEnableServe={() => {
        if (selectedProjectId) void handleToggleActive(selectedProjectId, true)
      }}
      onPauseOrResume={handleRunOrPause}
    />
  ) : activeSection === 'explore' ? (
    exploreTab === 'search' ? (
      <UnifiedSearchView {...unifiedSearchProps} />
    ) : exploreTab === 'impact' ? (
      exploreViews.impact
    ) : exploreTab === 'atlas' ? (
      exploreViews.atlas
    ) : exploreTab === 'architecture' ? (
      exploreViews.architecture
    ) : (
      exploreViews.blueprints
    )
  ) : activeSection === 'health' ? (
    healthTab === 'audit' ? (
      healthViews.audit
    ) : healthTab === 'opportunities' ? (
      healthViews.opportunities
    ) : (
      healthViews.concepts
    )
  ) : (
    <RagFileTreeView
      folderTreeProps={unifiedScopeProps.folderTreeProps}
      graphStructureProps={unifiedScopeProps.graphStructureProps}
      pinnedFilesSlot={auxViews.pinnedFilesView}
      onClearPinnedFiles={() => {
        pinnedPaths.forEach((p) => handleUnpinFile(p))
      }}
      includedCount={includedPaths.size}
      excludedCount={freshness.excludedCount}
      pendingPipelineCount={freshness.pendingPipelineCount}
    />
  )

  return (
    <>
      <SettingsOverlay
        renderPage={(page) =>
          renderSettingsPage(page, {
            globalConfig,
            activeProjectId: selectedProjectId,
            projectName: selectedProject?.name ?? null,
            projectConfigTyped: selectedProjectId && configLoadedFor === selectedProjectId ? projectConfig : null,
            projectConfigLoadFailed: configLoadFailed,
            onRetryProjectConfig: retryConfigLoad,
            projectSaving,
            onProjectChange: handleProjectConfigChange,
            onDetectStack: selectedProjectId ? handleDetectStack : undefined,
            deepAnalysisSchedule: selectedProjectId && configLoadedFor !== selectedProjectId ? null : deepAnalysisSchedule,
            onDeepAnalysisScheduleChange: setDeepAnalysisSchedule,
            largeModelConfigured: !!(llmConfig.large_model?.endpoint_id && llmConfig.large_model?.model),
            fastModelConfigured: !!(llmConfig.small_model?.endpoint_id && llmConfig.small_model?.model),
            onOpenAIModels: openAIModels,
            aiModels: {
              config: llmConfig,
              onConfigChange: handleLLMConfigChange,
              onAddEndpoint: handleAddEndpoint,
              onEditEndpoint: handleEditEndpoint,
              onDeleteEndpoint: handleDeleteEndpoint,
              onTestEndpoint: handleTestEndpoint,
              onFetchModels: handleFetchModels,
              onFetchCloudModels: handleFetchCloudModels,
              onTestModel: handleTestModel,
              onClearTestResult: handleClearTestResult,
              onHFDownload: handleDownloadModel,
              availableModels,
              modelDetails,
              loadingModels,
              cloudModels,
              loadingCloudModels,
              testingSlot,
              testResults,
              computeNodes,
              adminPolicy,
              schedulerStatus,
              baseUrl: api.baseUrl,
              readOnlyReason: isDaemonUnhealthy
                ? 'The SourcePrep daemon is offline \u2014 showing your saved settings. Changes are paused until it reconnects.'
                : null,
            },
            pipelineRunning: settingsPipelineRunning,
            onRebuildScoped: (scope) => {
              if (scope === 'all') {
                void handleRebuildPipeline()
              } else {
                void triggerRebuild(scope)
              }
            },
            onResetScoped: (scope) => {
              if (scope === 'all') {
                void handleDestroyIndex()
              } else if (scope === 'enrichment') {
                void handleDestroyEnrichmentFull()
              } else if (scope === 'code-index') {
                void handleDestroyCodeIndex()
              } else {
                void handleDestroyFinalizeFull()
              }
            },
            uiMode,
            onModeChange: handleUiModeChange,
            systemPrefersDark,
            globalAdvanced,
            onGlobalAdvancedChange: handleGlobalAdvancedChange,
            maxActiveProjects,
            onMaxActiveProjectsChange: handleMaxActiveProjectsChange,
            licenseStatus,
            licenseKeyInput,
            onLicenseKeyInputChange: setLicenseKeyInput,
            onActivateLicense: handleActivateLicense,
            onDeactivateLicense: handleDeactivateLicense,
            licenseLoading,
            licenseError,
            devTierOverride,
            onOpenAiGateway: handleOpenAiGateway,
            resolveMcpConfig: mcpIntegration.resolveMcpConfig,
            mcpStatus: mcpIntegration.mcpStatus,
            onMCPInstall: mcpIntegration.handleMCPInstall,
            onMCPUninstall: mcpIntegration.handleMCPUninstall,
            onMCPRefresh: mcpIntegration.fetchMcpStatus,
            onGlobalConfigChange: handleGlobalConfigChange,
            onDevTierOverrideChange: handleDevTierOverrideChange,
            devRoleOverride,
            onDevRoleOverrideChange: handleDevRoleOverrideChange,
            onDestroyAtlas: handleDestroyAtlas,
            onDestroyGroupReasoning: handleDestroyGroupReasoning,
            onDestroyDeepEnrichment: handleDestroyDeepEnrichment,
          })
        }
        projectName={selectedProject?.name ?? null}
      />

      <WorkspaceShell
        banners={banners}
        activeSection={activeSection}
        onSectionChange={navigateToSection}
        navBadges={navBadges}
        subTabs={selectedProject ? activeSubTabs : undefined}
        activeSubTab={activeSubTab}
        onSubTabChange={handleSubTabChange}
        onBack={handleStageBack}
        backLabel={stageBackLabel}
        backTitle={stageBackTitle}
        onCloseStageView={handleCloseStageToOverview}
        onAddProject={() => setAddModalOpen(true)}
        renderStageTabsInHeader
        onTogglePipelineDock={() => handlePipelineDockExpand(!pipelineDockExpanded)}
        pipelineDock={
          selectedProject ? (
            <PipelineDock
              headline={headline}
              pendingCount={freshness.pendingPipelineCount ?? 0}
              stale={freshness.stale}
              indexExists={freshness.indexExists}
              traceExists={freshness.traceExists}
              autoRun={projectConfig?.auto_rebuild?.enabled ?? false}
              onToggleAutoRun={(enabled) => {
                if (selectedProjectId) void handleSetAutoBuild(selectedProjectId, enabled)
              }}
              onRunOrPause={handleRunOrPause}
              expanded={pipelineDockExpanded}
              onExpandedChange={handlePipelineDockExpand}
              groups={pipelineDockGroups}
              onOpenQueue={() => navigateToSection('scope')}
              onOpenIncidentLogs={() => {
                setAuxTab('logs')
                setAuxOpen(true)
              }}
              disabled={selectedProject.activity_status === 'locked'}
            >
              {pipelineView}
            </PipelineDock>
          ) : undefined
        }
        sidebarCollapsed={sidebarCollapsed}
        onSidebarCollapsedChange={setSidebarCollapsed}
        auxOpen={auxOpen}
        auxTab={auxTab}
        onAuxTabChange={setAuxTab}
        onAuxOpenChange={setAuxOpen}
        auxTitle={auxTab === 'connect' ? 'MCP Setup Snippet' : undefined}
        auxContent={rightAuxContent}
        aiGateway={aiGatewayPill}
        onOpenAiGateway={() => {
          setAuxTab('ai')
          setAuxOpen(true)
        }}
        colorMode={resolvedColorMode}
        onToggleColorMode={() => handleUiModeChange(resolvedColorMode === 'dark' ? 'light' : 'dark')}
        colorModePreference={uiMode}
        onColorModePreferenceChange={handleUiModeChange}
        onOpenSettings={() => openSettingsAt(selectedProjectId ? 'sources' : 'appearance')}
        projectsSlot={({ collapsed: railCollapsed }) => (
          <ProjectList
            hideAddButton
            collapsed={railCollapsed}
            compactStatusMode
            projectHeadlines={projectHeadlines}
            projects={projectSummaries}
            selectedProjectId={selectedProjectId ?? undefined}
            onProjectSelect={setSelectedProjectId}
            onAddProject={() => setAddModalOpen(true)}
            onUnarchiveProject={handleUnarchiveProject}
            exclusiveProjectId={exclusiveProjectId}
            renderRowAction={(proj, { isLocked }) => (
              <ProjectRowOverflowMenu
                projectName={proj.name}
                isLocked={isLocked}
                onUnarchive={() => {
                  handleUnarchiveProject(proj.id).catch(() => {})
                }}
                onArchive={() => {
                  void handleArchiveProject(proj.id)
                }}
                onDelete={() => setDeleteTarget({ id: proj.id, name: proj.name })}
              />
            )}
          />
        )}
        header={({ isNarrow, tabsSlot }) =>
          selectedProject ? (
            <ProjectHeader
              compact={isNarrow}
              tabsSlot={tabsSlot}
              meta={{
                projectName: selectedProject.name,
                projectPath: selectedProject.path,
                branch: selectedProjectId ? pipelineEvents?.[selectedProjectId]?.branch : null,
                branchRestoredFrom: selectedProjectId
                  ? pipelineEvents?.[selectedProjectId]?.branch_state?.transition_from
                  : null,
                archeology: archeologyStatus,
                syncStatus: projectStatus?.sync,
                headline,
                freshness: {
                  stale: freshness.stale,
                  pendingPipelineCount: freshness.pendingPipelineCount ?? 0,
                  traceStaleCount: freshness.traceStaleCount ?? 0,
                  untracedCount: freshness.untracedCount,
                  ragStaleCount: freshness.ragStaleCount ?? 0,
                  tracedFiles: freshness.tracedFiles,
                  totalFiles: freshness.totalFiles,
                  coverageLoading: freshness.coverageLoading,
                  indexExists: freshness.indexExists,
                  traceExists: freshness.traceExists,
                },
                includedRagCount: includedPaths.size,
                served: (selectedProject.activity_status ?? 'active') === 'active',
                autoRun: projectConfig?.auto_rebuild?.enabled ?? false,
                priority: selectedSummary?.priority_level ?? 'none',
                pipelineMode: selectedSummary?.pipeline_mode ?? 'production',
                isLocked: selectedProject.activity_status === 'locked',
              }}
              auxOpen={auxOpen}
              ragTreeActive={activeSection === 'scope'}
              alertCount={alertCount}
              onToggleServe={(served) => {
                if (selectedProjectId) void handleToggleActive(selectedProjectId, served)
              }}
              onToggleAutoRun={(enabled) => {
                if (selectedProjectId) void handleSetAutoBuild(selectedProjectId, enabled)
              }}
              onRunOrPause={handleRunOrPause}
              onToggleAux={() => setAuxOpen((v) => !v)}
              onOpenRagTree={() =>
                activeSection === 'scope'
                  ? handleCloseStageToOverview()
                  : navigateToSection('scope')
              }
              onSyncNow={async () => {
                if (!selectedProjectId) return
                try {
                  const s = await api.syncNow(selectedProjectId)
                  if (s?.error) showToast(`Sync error: ${s.error}`, 'error')
                  else showToast('Sync complete', 'success')
                } catch (e) {
                  showToast(
                    `Sync failed: ${e instanceof Error ? e.message : String(e)}`,
                    'error',
                  )
                }
              }}
              onViewBlueprints={
                archeologyStatus?.enabled
                  ? () => {
                      navigateToSection('explore')
                      setExploreTab('blueprints')
                    }
                  : undefined
              }
              onCopyArcheologySnippet={
                selectedProjectId
                  ? () => {
                      navigator.clipboard
                        .writeText(
                          `# Archeology snapshot for this project is exposed via the SourcePrep MCP server.\n` +
                            `# Query subsystem blueprints:\n` +
                            `prep_search("<topic>", intent="trace")   # state machines & protocols\n` +
                            `prep_search("<topic>", intent="rationale")   # workaround rationales\n` +
                            `/prep-archeology <subsystem>   # full reverse-engineering dossier\n`,
                        )
                        .then(() => showToast('MCP prompt snippet copied', 'success'))
                        .catch(() => showToast('Copy failed', 'error'))
                    }
                  : undefined
              }
              onRerunArcheology={selectedProjectId ? handleRerunArcheology : undefined}
              onLaunchArcheologyPreflight={
                selectedProjectId ? () => handleLaunchArcheologyPreflight(selectedProjectId) : undefined
              }
              onSetPriority={(level) => {
                if (selectedProjectId) void handleSetPriority(selectedProjectId, level)
              }}
              onSetPipelineMode={(mode) => {
                if (selectedProjectId) void handleSetPipelineMode(selectedProjectId, mode)
              }}
              onArchive={
                selectedProjectId ? () => void handleArchiveProject(selectedProjectId) : undefined
              }
              onUnarchive={
                selectedProjectId
                  ? () => {
                      handleUnarchiveProject(selectedProjectId).catch(() => {})
                    }
                  : undefined
              }
              onDelete={() =>
                setDeleteTarget({ id: selectedProject.id, name: selectedProject.name })
              }
            />
          ) : undefined
        }
      >
        {stageContent}
      </WorkspaceShell>

      {/* Hoisted Root Modals — never orphaned by panel or section visibility */}
      <GitignoreHygieneModal
        open={gateState === 'gate1'}
        gaps={vendorScan?.gitignore_gaps ?? []}
        onFixFirst={handleGate1FixFirst}
        onForceExclude={handleGate1ForceExclude}
        onContinue={handleGate1Continue}
        testId="gate1"
      />

      <AddProjectModal
        isOpen={addModalOpen}
        onClose={() => setAddModalOpen(false)}
        onAdd={async (...args) => {
          await handleAddProject(...args)
          setAddModalOpen(false)
        }}
        pickFolder={(opts) => api.pickFolder(opts)}
        listFolders={(path, opts) => api.listFolders(path, opts)}
      />

      <ArcheologyPreflightModal
        open={preflightOpen}
        data={preflight}
        loading={preflightLoading}
        onClose={closePreflight}
        onAuthorize={authorizePreflight}
        onAssignModels={() => { closePreflight(); openAIModels('archeology') }}
      />

      <ConfirmDialog
        open={!!deleteTarget}
        title={deleteTarget ? `Delete ${deleteTarget.name}?` : 'Delete project?'}
        description="This removes the project from SourcePrep. Its index files stay on disk."
        confirmLabel="Delete"
        variant="destructive"
        onConfirm={() => {
          if (deleteTarget) {
            void handleDeleteProject(deleteTarget.id, false)
            setDeleteTarget(null)
          }
        }}
        onCancel={() => setDeleteTarget(null)}
      />
    </>
  )
}

export default App
