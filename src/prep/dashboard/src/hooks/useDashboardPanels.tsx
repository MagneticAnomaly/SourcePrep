import { useMemo, useState, useCallback, useEffect } from 'react'
import { useApiClient, useScopes } from '@prep/ui'
import type {
  ScopeRecord,
  UnifiedSearchViewProps,
  UnifiedScopeViewProps,
  PipelineDockGroupSummary,
} from '@prep/ui'
import { usePipelineHealth } from './usePipelineHealth'
import { useArcheologySnapshot } from './useArcheologySnapshot'
import { AtlasLensContainer } from '../components/AtlasLensContainer'
import {
  McpSnippetCard,
  AIModelsSettings,
  SidebarAIGateway,
  Button,
  TraceExplorer,
  GraphEnrichmentPipeline,
  type MCPStatusData,
  type MCPInstallResult,
  CopyButton,
  LogConsole,
  TokenBudgetPanel,
  AuditPanel,
  OpportunitiesPanel,
  ArchitectureDiagramDetail,
  ConceptsPanel,
  ConceptsDetail,
  SubsystemBlueprintsPanel,
  type SearchResult,
  type ContextMeta,
  type ProjectConfig,
  type ProjectStatus,
  type ProjectListItem,
  type TreeNode,
  type PinnedTextFile,
  type DeepAnalysisSchedule,
  type InferredEdgesStatus,
  type AugmentationStatus,
  type EpistemicStatus,
  type ModuleStatus,
  type DeepeningStatus,
  type KnowledgeEmbeddingStatus,
  type LLMConfig,
  type LLMSlotsStatus,
  type SavedEndpoint,
  type EndpointTestResult,
  type ScopeStatus,
  type TokenBudgetData,
  type AtlasStatus,
  type RulesStatus,
  type PipelineGroupRuns,
  type PipelineLastRuns,
  type ConceptsStatus,
  type AuditPipelineStatus,
  type AntibodiesStatus,
} from '@prep/ui'
import type { TraceStatus, TraceCoverage } from './useTraceSystem'
import type { UseAuditSystemReturn } from './useAuditSystem'
import type { UseOpportunitiesSystemReturn } from './useOpportunitiesSystem'
import type { UseArchitectureSystemReturn } from './useArchitectureSystem'
import type { UseConceptSystemReturn } from './useConceptSystem'

// Mirror of src/prep/core/repo_profile.py DEFAULT_EXCLUDE_FILE_GLOBS.
const DEFAULT_ALWAYS_IGNORED_GLOBS: string[] = [
  '**/AGENTS.md',
  '**/CLAUDE.md',
  '**/.cursor/rules/*.mdc',
  '**/.cursorrules',
  '**/.windsurfrules',
  '**/.windsurf/rules/*.md',
  '**/.github/copilot-instructions.md',
  '**/GEMINI.md',
  '**/.clinerules',
  '**/.roorules',
  '**/.qwencoderules',
]

// ── Sub-interfaces (grouped by domain hook) ──────────────────

export interface PanelSearchProps {
  query: string
  setQuery: (q: string) => void
  searchK: number
  setSearchK: (k: number) => void
  minScore: number
  setMinScore: (s: number) => void
  searchLoading: boolean
  searchResults: SearchResult[]
  selectedChunk: SearchResult | null
  setSelectedChunk: (c: SearchResult | null) => void
  handleSearch: (queryOverride?: string) => void
  contextK: number
  setContextK: (k: number) => void
  contextMaxChars: number
  setContextMaxChars: (n: number) => void
  contextIncludeSources: boolean
  setContextIncludeSources: (b: boolean) => void
  contextIncludeScores: boolean
  setContextIncludeScores: (b: boolean) => void
  contextStructured: boolean
  setContextStructured: (b: boolean) => void
  contextIncludeAtlas: boolean
  setContextIncludeAtlas: (b: boolean) => void
  context: string
  contextMeta: ContextMeta | null
  handleGetContext: () => void
  handleCopyContext: () => void
}

export interface PanelFileSystemProps {
  fileTree: TreeNode[]
  includedPaths: Set<string>
  handleToggleInclude: (paths: string[], action: 'add' | 'remove') => void
  pathWeights: Record<string, number>
  handlePathWeightChange: (path: string, weight: number | null) => void
  handleLoadChildren: (path: string) => Promise<TreeNode[]>
  pinnedPaths: Set<string>
  pinnedFiles: PinnedTextFile[]
  handlePinFile: (path: string) => void
  handleUnpinFile: (path: string) => void
  handleLoadFileContent: (path: string) => Promise<string>
}

export interface PanelTraceProps {
  traceStatus: TraceStatus
  traceCoverage: TraceCoverage
  projectLoading: boolean
  handleRunAll: () => void
  handleSetAutoBuild: (projectId: string, enabled: boolean) => void
  handleSearchTrace: (query: string, kinds?: string[], limit?: number) => Promise<any>
  handleGetTraceNode: (nodeId: string) => Promise<any>
  handleGetTraceNeighbors: (nodeId: string, direction?: string) => Promise<any>
  handleBuildTrace: () => void
  handleEnableTrace: () => void
  handleTraceAll: () => void
  handleRetraceStale: () => void
  handleAddExcludePattern: (pattern: string | string[]) => void
  handleRemoveExcludePattern: (pattern: string | string[]) => void
  fetchTraceCoverage: () => void
  handleRunFastSync: () => void
}

export interface PanelEnrichmentProps {
  pipelineProvenance: import('@prep/ui').PipelineProvenance | null
  inferredEdgesStatus: InferredEdgesStatus
  inferredEdgesRunning: boolean
  augmentationStatus: AugmentationStatus
  augmenting: boolean
  validating: boolean
  handleRunAugmentation: () => void
  epistemicStatus: EpistemicStatus
  epistemicRunning: boolean
  handleRunEpistemic: () => void
  groupReasoningRunning: boolean
  moduleStatus: ModuleStatus
  clusterRunning: boolean
  handleRunModuleSynthesis: () => void
  deepeningStatus: DeepeningStatus
  deepeningRunning: boolean
  handleRunDeepening: () => void
  knowledgeStatus: KnowledgeEmbeddingStatus
  deepKnowledgeStatus: KnowledgeEmbeddingStatus
  fastKnowledgeBuilding: boolean
  deepKnowledgeBuilding: boolean
  handleRunKnowledgeBuild: () => void
  handlePausePipeline: (group: 'fast_sync' | 'deep_enrichment' | 'finalize') => void
  handleResumePipeline: (group: 'fast_sync' | 'deep_enrichment' | 'finalize') => void
  fastPaused: boolean
  deepPaused: boolean
  finalizePaused: boolean
  fastPausedStage?: string
  deepPausedStage?: string
  finalizePausedStage?: string
  finalizeRunning?: boolean
  finalizeCurrentStage?: string
  fastCurrentStage?: string
  deepCurrentStage?: string
  fastSyncPhase?: string
  deepEnrichmentPhase?: string
  finalizePhase?: string
  pipelineGroups?: PipelineGroupRuns
  pipelineLastRuns?: PipelineLastRuns
  zeroOutputStages?: string[]
  rulesStatus?: RulesStatus
  conceptsStatus?: ConceptsStatus
  auditPipelineStatus?: AuditPipelineStatus
  antibodiesStatus?: AntibodiesStatus
  groupReasoningStatus: {
    enabled: boolean
    group_count: number
    analyzed: number
    running?: boolean
    slot_phase?: string
    progress_current?: number
    progress_total?: number
  }
  fastCollapsed?: boolean
  deepCollapsed?: boolean
  finalizeCollapsed?: boolean
  onToggleGroupCollapsed?: (group: 'fast' | 'deep' | 'finalize') => void
  refreshStageDataFromPipeline?: () => Promise<void> | void
  triggerRebuild: (scope: import('@prep/ui').RebuildScope) => Promise<void>
  stopRebuild: () => Promise<void>
  archeologyStatus?: import('@prep/ui').ArcheologyStatus
  onCancelArcheology?: () => void
  onDiscardArcheology?: () => void
  onRerunArcheology?: () => void
}

export interface PanelLLMProps {
  llmConfig: LLMConfig
  llmSlotsStatus: LLMSlotsStatus | null
  handleLLMConfigChange: (config: LLMConfig) => void
  handleAddEndpoint: (ep: Omit<SavedEndpoint, 'id'>) => void
  handleEditEndpoint: (ep: SavedEndpoint) => void
  handleDeleteEndpoint: (id: string) => void
  handleTestEndpoint: (ep: SavedEndpoint) => Promise<any>
  handleFetchModels: (endpointId: string) => Promise<any>
  handleTestModel: (
    slot:
      | 'embedding'
      | 'small'
      | 'large'
      | 'code'
      | 'coordinator'
      | 'frontier_archeology'
      | 'frontier_archeology_coordinator',
  ) => Promise<any>
  handleClearTestResult: (slot: string) => void
  handleDownloadModel: (slot: 'embedding') => Promise<void>
  availableModels: Record<string, string[]>
  modelDetails: Record<
    string,
    Array<{
      name: string
      context_window?: string
      cost_tier?: string
      rate_limits?: { rpd?: number; rpm?: number }
      batch_estimate?: { files_per_request: number; daily_file_capacity?: number }
    }>
  >
  loadingModels: Record<string, boolean>
  cloudModels: Record<string, string[]>
  loadingCloudModels: Record<string, boolean>
  handleFetchCloudModels: (endpointId: string) => Promise<string[]>
  testingSlot:
    | 'small'
    | 'embedding'
    | 'large'
    | 'code'
    | 'coordinator'
    | 'frontier_archeology'
    | 'frontier_archeology_coordinator'
    | null
  testResults: Record<string, EndpointTestResult>
  maxActiveProjects?: number | 'infinite'
  onMaxActiveProjectsChange?: (val: number | 'infinite') => void
  schedulerStatus?: {
    nodes: Record<
      string,
      {
        max_concurrent: number
        current_load: number
        active: Record<string, string>
        queued: Array<{ project_id: string; stage: string; waiting_seconds: number }>
      }
    >
  } | null
  computeNodes?: import('@prep/ui').ComputeNode[]
  onComputeNodeAdd?: (node: Omit<import('@prep/ui').ComputeNode, 'id'>) => void
  onComputeNodeUpdate?: (nodeId: string, updates: Partial<import('@prep/ui').ComputeNode>) => void
  onComputeNodeDelete?: (nodeId: string) => void
  onEndpointNodeChange?: (endpointId: string, nodeId: string | null) => void
}

export interface PanelDeepAnalysisProps {
  deepAnalysisSchedule: DeepAnalysisSchedule
  setDeepAnalysisSchedule: (
    s: DeepAnalysisSchedule | ((prev: DeepAnalysisSchedule) => DeepAnalysisSchedule),
  ) => void
  budgetUsage: TokenBudgetData | null
  tokenUsageData: Record<
    string,
    { prompt_tokens: number; completion_tokens: number; total_tokens: number }
  > | null
}

export interface PanelAtlasProps {
  atlasStatus: AtlasStatus | null
}

export interface DashboardPanelsProps {
  projectStatus: ProjectStatus | null
  selectedProject: ProjectListItem | null
  selectedProjectId: string | null
  projectConfig: ProjectConfig
  licenseTier: string
  scopeStatus?: ScopeStatus
  logs: any[]
  clearLogs: () => void
  findActiveTask: (type: 'index_build' | 'trace_build') => any
  transientComplete: boolean
  tracePipelinePanelVisible?: boolean
  onInspectConcept?: () => void
  onBackConceptDetail?: () => void
  onCloseConceptDetail?: () => void
  onOpenAiModelsSettings?: () => void
  search: PanelSearchProps
  files: PanelFileSystemProps
  trace: PanelTraceProps
  enrichment: PanelEnrichmentProps
  llm: PanelLLMProps
  deepAnalysis: PanelDeepAnalysisProps
  atlas: PanelAtlasProps
  audit: UseAuditSystemReturn
  opportunities: UseOpportunitiesSystemReturn
  architecture: UseArchitectureSystemReturn
  concepts: UseConceptSystemReturn
}

/**
 * Builds the composed Plan B workspace views, Right Auxiliary Pane views,
 * pipeline health state, and MCP / Paperclip integration handlers while
 * preserving all Phase 145 stage-resolver and Scope dual-write invariants.
 */
export function useDashboardPanels(props: DashboardPanelsProps) {
  const {
    search,
    files,
    trace,
    enrichment,
    llm,
    deepAnalysis,
    atlas,
    audit: auditProps,
    opportunities: opportunitiesProps,
    architecture: archProps,
    concepts: conceptsProps,
    ...core
  } = props
  const p = { ...core, ...search, ...files, ...trace, ...enrichment, ...llm, ...deepAnalysis }

  const apiClient = useApiClient()

  // ── Named Scopes (Phase 120) ─────────────────────────────────
  const scopes = useScopes(p.selectedProjectId, apiClient)
  const [activeScopeRecord, setActiveScopeRecord] = useState<ScopeRecord | null>(null)
  useEffect(() => {
    if (scopes.activeScopeId === 'global' || !p.selectedProjectId) {
      setActiveScopeRecord(null)
      return
    }
    void apiClient
      .getScope(p.selectedProjectId, scopes.activeScopeId)
      .then(setActiveScopeRecord)
      .catch(() => setActiveScopeRecord(null))
  }, [scopes.activeScopeId, p.selectedProjectId, apiClient])

  const scopeIncludedPaths =
    scopes.activeScopeId === 'global' ? p.includedPaths : new Set(activeScopeRecord?.paths ?? [])

  // ── Pipeline health polling (Phase 114) ──────────────────────
  const { health, refetch: refetchHealth, clearBarrier } = usePipelineHealth(
    p.selectedProjectId,
    p.tracePipelinePanelVisible ?? true,
  )

  const archeologySnapshot = useArcheologySnapshot(
    p.selectedProjectId,
    p.archeologyStatus?.snapshot_complete,
  )

  const handleStageRestored = useCallback(
    (_stageId: string, _snapshotId: string) => {
      void refetchHealth()
      void p.refreshStageDataFromPipeline?.()
    },
    [refetchHealth, p],
  )

  // ── Paperclip skill & MCP snippet resolver ──────────────────
  const [mcpStatus, setMcpStatus] = useState<MCPStatusData | null>(null)

  const fetchMcpStatus = useCallback(() => {
    fetch('/paperclip/skill-status')
      .then((r) => r.json())
      .then((json) => setMcpStatus(json.data ?? json))
      .catch(() => {})
  }, [])

  useEffect(() => {
    fetchMcpStatus()
  }, [fetchMcpStatus])

  const handleMCPInstall = useCallback(async (): Promise<MCPInstallResult> => {
    const res = await fetch('/paperclip/install-skill', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: 'symlink' }),
    })
    const json = await res.json()
    return json.data ?? json
  }, [])

  const handleMCPUninstall = useCallback(async (): Promise<void> => {
    await fetch('/paperclip/uninstall-skill', { method: 'POST' })
  }, [])

  const resolveMcpConfig = useCallback(async (ideId: string) => {
    const res = await fetch(`/mcp/config?ide=${encodeURIComponent(ideId)}`)
    if (!res.ok) return null
    const json = await res.json()
    const data = json.data ?? json
    if (!data || typeof data !== 'object' || !data.config) return null
    return {
      file: String(data.file ?? ''),
      path_hint: data.path_hint ? String(data.path_hint) : undefined,
      config: data.config as object,
    }
  }, [])

  // ── Excluded paths optimistic state + dual-write ────────────
  const [localExcludedPaths, setLocalExcludedPaths] = useState<Set<string>>(new Set())

  useEffect(() => {
    setLocalExcludedPaths(new Set())
  }, [p.selectedProject?.id])

  const persistedIgnorePatterns = p.projectConfig?.trace?.ignore_patterns
  const ignorePatternKey = persistedIgnorePatterns?.join('|') ?? ''
  useEffect(() => {
    if (!persistedIgnorePatterns || persistedIgnorePatterns.length === 0) return
    setLocalExcludedPaths((prev) => {
      const merged = new Set(prev)
      for (const pattern of persistedIgnorePatterns) {
        if (pattern.endsWith('/**')) continue
        if (pattern.includes('*') || pattern.includes('?')) continue
        const clean = pattern.replace(/\/$/, '')
        if (clean) merged.add(clean)
      }
      if (merged.size === prev.size) return prev
      return merged
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p.selectedProject?.id, ignorePatternKey])

  useEffect(() => {
    if (p.traceCoverage?.excluded) {
      setLocalExcludedPaths((prev) => {
        const merged = new Set(prev)
        for (const f of p.traceCoverage!.excluded!) {
          merged.add(f.path)
        }
        if (merged.size === prev.size) return prev
        return merged
      })
    }
  }, [p.traceCoverage?.excluded])

  const excludeGlobs = p.projectConfig?.exclude_globs
  const excludeGlobsKey = excludeGlobs?.join('|') ?? ''
  useEffect(() => {
    if (!excludeGlobs || excludeGlobs.length === 0) return
    setLocalExcludedPaths((prev) => {
      const merged = new Set(prev)
      for (const glob of excludeGlobs) {
        let stripped = glob
        if (stripped.startsWith('**/')) stripped = stripped.slice(3)
        if (stripped.endsWith('/**')) stripped = stripped.slice(0, -3)
        if (stripped.includes('*') || stripped.includes('?')) continue
        const clean = stripped.replace(/\/$/, '').replace(/^\//, '')
        if (clean) merged.add(clean)
      }
      if (merged.size === prev.size) return prev
      return merged
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p.selectedProject?.id, excludeGlobsKey])

  const handleToggleExclude = useCallback(
    (paths: string[], action: 'add' | 'remove') => {
      function getExplodedPaths(ancestorPath: string, targetPath: string): string[] {
        const tree = p.fileTree
        const ancestorParts = ancestorPath.split('/')
        const targetParts = targetPath.split('/')
        let currentNodes = tree
        for (const part of ancestorParts) {
          const node = currentNodes.find((n: { name: string }) => n.name === part)
          if (!node || !node.children) return []
          currentNodes = node.children
        }
        const relativeParts = targetParts.slice(ancestorParts.length)
        const result: string[] = []
        let currentBasePath = ancestorPath
        for (const part of relativeParts) {
          for (const child of currentNodes) {
            if (child.name !== part && child.status !== 'ignored') {
              result.push(`${currentBasePath}/${child.name}`)
            }
          }
          const nextNode = currentNodes.find((n: { name: string }) => n.name === part)
          if (!nextNode || !nextNode.children) break
          currentNodes = nextNode.children
          currentBasePath = `${currentBasePath}/${part}`
        }
        return result
      }

      setLocalExcludedPaths((prev) => {
        const next = new Set(prev)
        for (const rawPath of paths) {
          const cleanPath = rawPath.replace(/\/$/, '')
          if (action === 'add') {
            next.add(cleanPath)
            const prefix = cleanPath + '/'
            for (const existing of prev) {
              if (existing.startsWith(prefix)) next.delete(existing)
            }
          } else {
            let ancestorFound: string | null = null
            const parts = cleanPath.split('/')
            for (let i = parts.length - 1; i >= 1; i--) {
              const ancestor = parts.slice(0, i).join('/')
              if (next.has(ancestor)) {
                ancestorFound = ancestor
                break
              }
            }
            if (ancestorFound) {
              next.delete(ancestorFound)
              const siblingsToKeep = getExplodedPaths(ancestorFound, cleanPath)
              siblingsToKeep.forEach((s) => next.add(s))
            }
            next.delete(cleanPath)
            const prefix = cleanPath + '/'
            for (const existing of prev) {
              if (existing.startsWith(prefix)) next.delete(existing)
            }
          }
        }
        return next
      })

      const addBatch: string[] = []
      const removeBatch: string[] = []
      const cleanPaths: string[] = []
      for (const rawPath of paths) {
        const cleanPath = rawPath.replace(/\/$/, '')
        cleanPaths.push(cleanPath)
        const bucket = action === 'add' ? addBatch : removeBatch
        bucket.push(cleanPath)
        bucket.push(`${cleanPath}/**`)
      }
      if (addBatch.length > 0) p.handleAddExcludePattern(addBatch)
      if (removeBatch.length > 0) p.handleRemoveExcludePattern(removeBatch)

      const projectId = p.selectedProject?.id
      if (projectId && cleanPaths.length > 0) {
        apiClient
          .applyVendorProposals(projectId, {
            exclude: action === 'add' ? cleanPaths : [],
            unexclude: action === 'remove' ? cleanPaths : [],
            dismiss: [],
            add_to_gitignore: [],
          })
          .catch((e) => {
            console.warn('[handleToggleExclude] applyVendorProposals failed:', e)
          })
      }
    },
    [p.handleAddExcludePattern, p.handleRemoveExcludePattern, p.fileTree, p.selectedProject?.id, apiClient],
  )

  const excludedPaths = localExcludedPaths

  // ── Inline Pipeline View (Overview + PipelineQueueView + Phase 145 DOM contract) ──
  const pipelineView = (
    <GraphEnrichmentPipeline
      horizontalGroups
      projectLoading={p.projectLoading}
      trace={{
        enabled: p.traceStatus.enabled,
        exists: p.traceStatus.exists,
        building: p.traceStatus.building,
        counts: p.traceStatus.counts,
        last_build_at: null,
      }}
      inferredEdges={p.inferredEdgesStatus}
      augmentation={p.augmentationStatus}
      epistemic={p.epistemicStatus}
      modules={p.moduleStatus}
      deepening={p.deepeningStatus}
      knowledge={p.knowledgeStatus}
      deepKnowledge={p.deepKnowledgeStatus}
      atlas={atlas.atlasStatus ?? undefined}
      groupReasoning={p.groupReasoningStatus}
      smallModelConfigured={!!(p.llmConfig.small_model?.endpoint_id && p.llmConfig.small_model?.model)}
      largeModelConfigured={!!(p.llmConfig.large_model?.endpoint_id && p.llmConfig.large_model?.model)}
      codeModelConfigured={!!(p.llmConfig.code_model?.endpoint_id && p.llmConfig.code_model?.model)}
      onBuildTrace={p.handleBuildTrace}
      onRunAugmentation={p.handleRunAugmentation}
      onRunEpistemic={p.handleRunEpistemic}
      onRunModuleSynthesis={p.handleRunModuleSynthesis}
      onRunDeepening={p.handleRunDeepening}
      onRunKnowledgeBuild={p.handleRunKnowledgeBuild}
      onRunFastSync={p.handleRunFastSync}
      augmenting={p.augmenting}
      validating={p.validating}
      inferredEdgesRunning={p.inferredEdgesRunning}
      epistemicRunning={p.epistemicRunning}
      groupReasoningRunning={p.groupReasoningRunning}
      clusterRunning={p.clusterRunning}
      deepeningRunning={p.deepeningRunning}
      fastKnowledgeBuilding={p.fastKnowledgeBuilding}
      deepKnowledgeBuilding={p.deepKnowledgeBuilding}
      onPausePipeline={p.handlePausePipeline}
      onResumePipeline={p.handleResumePipeline}
      fastPaused={p.fastPaused}
      deepPaused={p.deepPaused}
      finalizePaused={p.finalizePaused}
      fastPausedStage={p.fastPausedStage}
      deepPausedStage={p.deepPausedStage}
      finalizePausedStage={p.finalizePausedStage}
      finalizeGroupRunning={p.finalizeRunning}
      finalizeCurrentStage={p.finalizeCurrentStage}
      fastCurrentStage={p.fastCurrentStage}
      deepCurrentStage={p.deepCurrentStage}
      fastSyncPhase={p.fastSyncPhase}
      deepEnrichmentPhase={p.deepEnrichmentPhase}
      finalizePhase={p.finalizePhase}
      pipelineGroups={p.pipelineGroups}
      pipelineLastRuns={p.pipelineLastRuns}
      zeroOutputStages={p.zeroOutputStages}
      rulesStatus={p.rulesStatus}
      conceptsStatus={p.conceptsStatus}
      auditPipelineStatus={p.auditPipelineStatus}
      antibodiesStatus={p.antibodiesStatus}
      autoRunEnabled={p.projectConfig?.auto_rebuild?.enabled ?? false}
      onRunAll={p.handleRunAll}
      staleCounts={{
        total: p.traceCoverage.summary?.traced ?? 0,
        stale: p.traceCoverage.summary?.stale ?? 0,
      }}
      provenance={p.pipelineProvenance?.current_data}
      fastCollapsed={p.fastCollapsed}
      deepCollapsed={p.deepCollapsed}
      finalizeCollapsed={p.finalizeCollapsed}
      onToggleFastCollapsed={
        p.onToggleGroupCollapsed ? () => p.onToggleGroupCollapsed!('fast') : undefined
      }
      onToggleDeepCollapsed={
        p.onToggleGroupCollapsed ? () => p.onToggleGroupCollapsed!('deep') : undefined
      }
      onToggleFinalizeCollapsed={
        p.onToggleGroupCollapsed ? () => p.onToggleGroupCollapsed!('finalize') : undefined
      }
      projectId={p.selectedProjectId ?? undefined}
      apiClient={apiClient}
      barrier={health?.barrier}
      health={health ?? undefined}
      onClearBarrier={clearBarrier}
      onStageRestored={handleStageRestored}
      onRebuild={(scope) => {
        void p.triggerRebuild(scope)
      }}
      onStopRebuild={() => p.stopRebuild()}
      archeology={p.archeologyStatus}
      onCancelArcheology={p.onCancelArcheology}
      onDiscardArcheology={p.onDiscardArcheology}
      onRerunArcheology={p.onRerunArcheology}
    />
  )

  // ── Unified Search Props (Explore › Search) ─────────────────
  const unifiedSearchProps: UnifiedSearchViewProps = useMemo(
    () => ({
      searchProps: {
        query: p.query,
        onQueryChange: p.setQuery,
        k: p.searchK,
        onKChange: p.setSearchK,
        minScore: p.minScore,
        onMinScoreChange: p.setMinScore,
        onSearch: () => p.handleSearch(),
        loading: p.searchLoading,
      },
      contextOptionsProps: {
        k: p.contextK,
        onKChange: p.setContextK,
        maxChars: p.contextMaxChars,
        onMaxCharsChange: p.setContextMaxChars,
        includeSources: p.contextIncludeSources,
        onIncludeSourcesChange: p.setContextIncludeSources,
        includeScores: p.contextIncludeScores,
        onIncludeScoresChange: p.setContextIncludeScores,
        structured: p.contextStructured,
        onStructuredChange: p.setContextStructured,
        includeAtlas: search.contextIncludeAtlas,
        onIncludeAtlasChange: search.setContextIncludeAtlas,
        onGetContext: p.handleGetContext,
        onCopyContext: p.handleCopyContext,
        hasContext: !!p.context,
        disabled: !p.query.trim(),
      },
      results: p.searchResults,
      selectedResult: p.selectedChunk,
      selectedChunkContent: p.selectedChunk?.content ?? null,
      onSelectResult: p.setSelectedChunk,
      onClearSelection: () => p.setSelectedChunk(null),
      assembledContext: p.context,
      contextMeta: p.contextMeta,
      onCopyContext: p.handleCopyContext,
    }),
    [p, search.contextIncludeAtlas, search.setContextIncludeAtlas],
  )

  // ── Unified Scope Props (Scope view) ────────────────────────
  const unifiedScopeProps: UnifiedScopeViewProps = useMemo(
    () => ({
      folderTreeProps: {
        data: p.fileTree,
        includedPaths: scopeIncludedPaths,
        scopeStatus: p.scopeStatus,
        onToggleInclude: async (paths, action) => {
          if (scopes.activeScopeId === 'global') {
            p.handleToggleInclude(paths, action)
          } else {
            if (action === 'add') {
              await scopes.addPaths(scopes.activeScopeId, paths)
            } else {
              await scopes.removePaths(scopes.activeScopeId, paths)
            }
            if (p.selectedProjectId && scopes.activeScopeId !== 'global') {
              const updated = await apiClient.getScope(p.selectedProjectId, scopes.activeScopeId)
              setActiveScopeRecord(updated)
            }
          }
        },
        pathWeights: p.pathWeights,
        onWeightChange: p.handlePathWeightChange,
        excludedPaths,
        onToggleExclude: handleToggleExclude,
        alwaysIgnoredPatterns: DEFAULT_ALWAYS_IGNORED_GLOBS,
        onLoadChildren: p.handleLoadChildren,
        title: 'Knowledge Scope',
        bare: true,
        scopes: scopes.scopes,
        activeScopeId: scopes.activeScopeId,
        onSetActiveScope: scopes.setActiveScopeId,
        onCreateScope: scopes.createScope,
        onRenameScope: scopes.renameScope,
        onDeleteScope: scopes.deleteScope,
      },
      graphStructureProps: {
        summary: p.traceCoverage.summary,
        epistemic: p.epistemicStatus,
        augmentation: p.augmentationStatus,
        moduleStatus: p.moduleStatus,
        knowledgeStatus: p.knowledgeStatus,
        untracedFiles: p.traceCoverage.untraced,
        staleFiles: p.traceCoverage.stale,
        tracedFiles: p.traceCoverage.traced,
        excludedFiles: p.traceCoverage.excluded,
        building:
          p.traceStatus.building ||
          p.traceCoverage.building ||
          p.inferredEdgesRunning ||
          p.augmenting ||
          p.validating ||
          p.fastKnowledgeBuilding,
        progress: p.findActiveTask('trace_build'),
        loading: p.traceCoverage.loading,
        onTraceAll: p.handleTraceAll,
        onRetraceStale: p.handleRetraceStale,
        onAddExcludePattern: p.handleAddExcludePattern,
        onRemoveExcludePattern: p.handleRemoveExcludePattern,
        onRefresh: p.fetchTraceCoverage,
        traceExists: p.traceStatus.exists,
      },
    }),
    [p, scopeIncludedPaths, scopes, excludedPaths, handleToggleExclude, apiClient],
  )

  // ── Explore & Health Sub-Views ──────────────────────────────
  const exploreViews = useMemo(
    () => ({
      impact: (
        <div className="h-full p-5">
          <TraceExplorer
            traceEnabled={p.traceStatus.enabled}
            traceExists={p.traceStatus.exists}
            traceBuilding={p.traceStatus.building}
            traceCounts={p.traceStatus.counts}
            engine={p.traceStatus.engine}
            onSearchTrace={p.handleSearchTrace}
            onGetNode={p.handleGetTraceNode}
            onGetNeighbors={p.handleGetTraceNeighbors}
            onBuildTrace={p.handleBuildTrace}
            onEnableTrace={p.handleEnableTrace}
            progress={p.findActiveTask('trace_build')}
          />
        </div>
      ),
      atlas: (
        <div className="h-full p-4">
          <AtlasLensContainer projectId={p.selectedProjectId} className="h-full" />
        </div>
      ),
      architecture: (
        <div className="h-full min-h-[540px]">
          <ArchitectureDiagramDetail
            graph={archProps.graph}
            notes={archProps.notes}
            acrs={archProps.acrs}
            issueLinks={archProps.issueLinks}
            layerPath={archProps.layerPath}
            loading={archProps.loading}
            onDrillInto={archProps.drillInto}
            onNavigateToLayer={archProps.navigateToLayer}
            onSavePositions={archProps.savePositions}
            onCreateNote={archProps.createNote}
            onUpdateNote={archProps.updateNote}
            onDeleteNote={archProps.deleteNote}
            onSelectNode={archProps.selectNode}
            selectedNodeId={archProps.selectedNodeId}
            savedPositions={archProps.savedPositions}
            savedViewport={archProps.savedViewport}
            showOrphans={archProps.showOrphans}
            onToggleOrphans={archProps.toggleOrphans}
          />
        </div>
      ),
      blueprints: (
        <div className="h-full p-5 overflow-y-auto">
          <SubsystemBlueprintsPanel
            snapshot={archeologySnapshot.snapshot}
            loading={archeologySnapshot.loading}
            onRunArcheology={p.onRerunArcheology}
            className="h-full"
          />
        </div>
      ),
    }),
    [p, archProps, archeologySnapshot],
  )

  const healthViews = useMemo(
    () => ({
      audit: (
        <div className="p-5 max-w-5xl mx-auto">
          <AuditPanel
            status={auditProps.auditStatus}
            findings={auditProps.auditFindings}
            reports={auditProps.auditReports}
            onRunAudit={auditProps.handleRunAudit}
            onViewReport={auditProps.handleViewAuditReport}
            reportContent={auditProps.auditReportContent}
            viewingReport={auditProps.viewingAuditReport}
          />
        </div>
      ),
      opportunities: (
        <div className="p-5 max-w-5xl mx-auto">
          <OpportunitiesPanel
            items={opportunitiesProps.items}
            summary={opportunitiesProps.summary}
            loading={opportunitiesProps.loading}
            refreshing={opportunitiesProps.refreshing}
            error={opportunitiesProps.error}
            onRefresh={opportunitiesProps.handleRefresh}
            onDismiss={opportunitiesProps.handleDismiss}
            onRestore={opportunitiesProps.handleRestore}
            onExport={opportunitiesProps.handleExport}
            categoryFilter={opportunitiesProps.categoryFilter}
            onCategoryFilterChange={opportunitiesProps.setCategoryFilter}
            priorityFilter={opportunitiesProps.priorityFilter}
            onPriorityFilterChange={opportunitiesProps.setPriorityFilter}
            sourceFilter={opportunitiesProps.sourceFilter}
            onSourceFilterChange={opportunitiesProps.setSourceFilter}
            showDismissed={opportunitiesProps.showDismissed}
            onShowDismissedChange={opportunitiesProps.setShowDismissed}
            agentStatus={opportunitiesProps.agentStatus}
          />
        </div>
      ),
      concepts: (
        <div className="p-5 max-w-5xl mx-auto">
          <ConceptsPanel
            concepts={conceptsProps.concepts}
            questions={conceptsProps.questions}
            stats={conceptsProps.stats}
            loading={conceptsProps.loading}
            initializing={conceptsProps.initializing}
            error={conceptsProps.error}
            onInitialize={conceptsProps.handleInitialize}
            onApprove={conceptsProps.handleApprove}
            onArchive={conceptsProps.handleArchive}
            onDelete={conceptsProps.handleDelete}
            onMarkFresh={conceptsProps.handleMarkFresh}
            onAnswerQuestion={conceptsProps.handleAnswerQuestion}
            onRefresh={conceptsProps.handleRefresh}
            onOpenDetail={props.onInspectConcept}
          />
        </div>
      ),
      conceptsDetail: (
        <ConceptsDetail
          concepts={conceptsProps.concepts}
          questions={conceptsProps.questions}
          stats={conceptsProps.stats}
          loading={conceptsProps.loading}
          onApprove={conceptsProps.handleApprove}
          onArchive={conceptsProps.handleArchive}
          onDelete={conceptsProps.handleDelete}
          onMarkFresh={conceptsProps.handleMarkFresh}
          onAnswerQuestion={conceptsProps.handleAnswerQuestion}
          onRefresh={conceptsProps.handleRefresh}
          onBack={props.onBackConceptDetail}
          onClose={props.onCloseConceptDetail}
        />
      ),
    }),
    [
      auditProps,
      opportunitiesProps,
      conceptsProps,
      props.onInspectConcept,
      props.onBackConceptDetail,
      props.onCloseConceptDetail,
    ],
  )

  // ── Full-width AI Models Settings (rendered in Settings › AI Models) ──
  const aiModelsSettingsView = (
    <AIModelsSettings
      config={p.llmConfig}
      onConfigChange={p.handleLLMConfigChange}
      onAddEndpoint={p.handleAddEndpoint}
      onEditEndpoint={p.handleEditEndpoint}
      onDeleteEndpoint={p.handleDeleteEndpoint}
      onTestEndpoint={p.handleTestEndpoint}
      onFetchModels={p.handleFetchModels}
      onFetchCloudModels={p.handleFetchCloudModels}
      onTestModel={p.handleTestModel}
      onClearTestResult={p.handleClearTestResult}
      onHFDownload={p.handleDownloadModel}
      availableModels={p.availableModels}
      modelDetails={p.modelDetails}
      loadingModels={p.loadingModels}
      cloudModels={p.cloudModels}
      loadingCloudModels={p.loadingCloudModels}
      testingSlot={p.testingSlot}
      testResults={p.testResults}
      maxActiveProjects={p.maxActiveProjects}
      onMaxActiveProjectsChange={p.onMaxActiveProjectsChange}
      schedulerStatus={p.schedulerStatus}
      computeNodes={p.computeNodes}
      onComputeNodeAdd={p.onComputeNodeAdd}
      onComputeNodeUpdate={p.onComputeNodeUpdate}
      onComputeNodeDelete={p.onComputeNodeDelete}
      onEndpointNodeChange={p.onEndpointNodeChange}
      baseUrl={apiClient.baseUrl}
    />
  )

  // ── Drawer-sized AI & Budget Summary (380px Right Auxiliary Pane) ──
  const aiGatewayView = (
    <div className="space-y-4">
      <div className="rounded-lg border border-border-subtle bg-background/40 overflow-hidden">
        <SidebarAIGateway
          slotsStatus={p.llmSlotsStatus}
          onOpenDetails={props.onOpenAiModelsSettings}
        />
      </div>
      <TokenBudgetPanel
        data={
          p.deepAnalysisSchedule.budget_enabled
            ? (p.budgetUsage ?? {
                tokens_used: 0,
                max_tokens: p.deepAnalysisSchedule.budget_max_tokens,
                window_minutes: p.deepAnalysisSchedule.budget_max_minutes,
                remaining: p.deepAnalysisSchedule.budget_max_tokens,
                window_resets_in: 0,
              })
            : null
        }
        deepMode={p.deepAnalysisSchedule.mode}
      />
      {props.onOpenAiModelsSettings && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={props.onOpenAiModelsSettings}
          className="w-full justify-center text-xs"
        >
          Configure AI Models &amp; Concurrency →
        </Button>
      )}
    </div>
  )

  const logConsoleView = (
    <LogConsole
      logs={p.logs}
      onClear={p.clearLogs}
      className="h-full border-none shadow-none bg-transparent"
      defaultExpanded
      diagnosticData={{
        license_tier: p.licenseTier,
        project: p.selectedProject
          ? {
              id: p.selectedProject.id,
              name: p.selectedProject.name,
              path: p.selectedProject.path,
              mode: p.selectedProject.mode,
            }
          : null,
        project_status: p.projectStatus
          ? {
              building: p.projectStatus.building,
              stale: p.projectStatus.stale,
              stale_since: p.projectStatus.stale_since,
              stale_count: p.projectStatus.stale_count,
              index: p.projectStatus.index,
              trace: p.projectStatus.trace,
              watch: p.projectStatus.watch,
            }
          : null,
        project_config: {
          include_globs: p.projectConfig.include_globs,
          exclude_globs: p.projectConfig.exclude_globs,
          max_file_bytes: p.projectConfig.max_file_bytes,
          use_gitignore: p.projectConfig.use_gitignore,
          trace: p.projectConfig.trace,
          auto_rebuild: p.projectConfig.auto_rebuild,
        },
        trace_status: p.traceStatus ?? null,
        trace_coverage: p.traceCoverage ?? null,
        scope_status: p.scopeStatus ?? null,
        enrichment: {
          inferred_edges: p.inferredEdgesStatus,
          inferred_edges_running: p.inferredEdgesRunning,
          augmentation: p.augmentationStatus,
          augmenting: p.augmenting,
          validating: p.validating,
          epistemic: p.epistemicStatus,
          epistemic_running: p.epistemicRunning,
          modules: p.moduleStatus,
          cluster_running: p.clusterRunning,
          deepening: p.deepeningStatus,
          deepening_running: p.deepeningRunning,
          knowledge: p.knowledgeStatus,
          fast_knowledge_building: p.fastKnowledgeBuilding,
          deep_knowledge_building: p.deepKnowledgeBuilding,
        },
        llm_config: {
          embedding: p.llmConfig.embedding,
          small_model: p.llmConfig.small_model
            ? {
                endpoint_id: p.llmConfig.small_model.endpoint_id,
                model: p.llmConfig.small_model.model,
              }
            : null,
          large_model: p.llmConfig.large_model
            ? {
                endpoint_id: p.llmConfig.large_model.endpoint_id,
                model: p.llmConfig.large_model.model,
              }
            : null,
          saved_endpoints: p.llmConfig.saved_endpoints?.map((ep: SavedEndpoint) => ({
            id: ep.id,
            name: ep.name,
            provider: ep.provider,
            url: ep.url,
          })),
        },
        llm_slots_status: p.llmSlotsStatus ?? null,
        deep_analysis_schedule: p.deepAnalysisSchedule ?? null,
        active_tasks: {
          index_build: p.findActiveTask('index_build') ?? null,
          trace_build: p.findActiveTask('trace_build') ?? null,
        },
        transient_complete: p.transientComplete,
      }}
    />
  )

  const mcpSnippetView = useMemo(
    () => <McpSnippetCard resolveConfig={resolveMcpConfig} />,
    [resolveMcpConfig],
  )

  const pinnedFilesView = useMemo(() => {
    if (p.pinnedPaths.size === 0) return null
    return (
      <div className="space-y-4">
        {[...p.pinnedPaths].map((path) => {
          const file = p.pinnedFiles.find((f) => f.path === path)
          return (
            <div
              key={path}
              className="rounded-lg border border-border bg-background/40 overflow-hidden"
            >
              <div className="flex items-center justify-between gap-2 px-3 py-2 border-b border-border-subtle">
                <span className="text-xs font-mono text-text-muted truncate flex-1">{path}</span>
                {file && <CopyButton text={file.content} label="Copy" />}
                <button
                  type="button"
                  onClick={() => p.handleUnpinFile(path)}
                  className="text-xs text-text-muted hover:text-text px-1.5 py-0.5 rounded hover:bg-surface-raised"
                >
                  Unpin
                </button>
              </div>
              {file ? (
                <pre className="p-3 text-xs whitespace-pre-wrap font-mono text-text overflow-y-auto max-h-72">
                  {file.content}
                </pre>
              ) : (
                <div className="p-4 text-xs text-text-muted">Loading {path.split('/').pop()}…</div>
              )}
            </div>
          )
        })}
      </div>
    )
  }, [p.pinnedPaths, p.pinnedFiles, p.handleUnpinFile])

  const activeScopeName =
    scopes.activeScopeId === 'global'
      ? 'Global'
      : (scopes.scopes.find((s) => s.id === scopes.activeScopeId)?.display_name ?? 'Custom')
  const excludedCount = p.traceCoverage.summary?.excluded ?? excludedPaths.size

  const pipelineDockGroups = useMemo<PipelineDockGroupSummary[]>(() => {
    const fastRun = p.pipelineGroups?.fast_sync
    const deepRun = p.pipelineGroups?.deep_enrichment
    const finRun = p.pipelineGroups?.finalize

    const fastRunning = Boolean(
      p.traceStatus.building ||
        p.inferredEdgesRunning ||
        p.augmenting ||
        p.validating ||
        p.fastKnowledgeBuilding ||
        fastRun?.phase === 'running' ||
        fastRun?.phase === 'queued',
    )
    const deepRunning = Boolean(
      p.epistemicRunning ||
        p.groupReasoningRunning ||
        p.clusterRunning ||
        p.deepeningRunning ||
        p.deepKnowledgeBuilding ||
        deepRun?.phase === 'running' ||
        deepRun?.phase === 'queued',
    )
    const finRunning = Boolean(
      p.finalizeRunning || finRun?.phase === 'running' || finRun?.phase === 'queued',
    )

    const countCompleted = (flags: boolean[], results?: Record<string, string>) => {
      const byFlags = flags.filter(Boolean).length
      if (!results || Object.keys(results).length === 0) return byFlags
      const byVerdict = Object.values(results).filter((v) => v === 'completed').length
      return Math.max(byFlags, Math.min(flags.length, byVerdict))
    }

    const resolveGroup = (
      id: PipelineDockGroupSummary['id'],
      label: PipelineDockGroupSummary['label'],
      running: boolean,
      paused: boolean,
      flags: boolean[],
      runObj: typeof fastRun,
      lastObj: typeof fastRun,
    ): PipelineDockGroupSummary => {
      const results = runObj?.stage_results ?? lastObj?.stage_results
      const done = countCompleted(flags, results)
      const hasFailed =
        runObj?.phase === 'failed' ||
        Object.values(results ?? {}).some((v) => typeof v === 'string' && v.startsWith('failed'))
      if (running) {
        return {
          id,
          label,
          state: 'running',
          detail: runObj?.current_stage ? `${done}/${flags.length}` : 'running',
        }
      }
      if (paused) return { id, label, state: 'paused', detail: 'paused' }
      if (hasFailed) return { id, label, state: 'error', detail: 'failed' }
      if (done >= flags.length || runObj?.phase === 'completed' || lastObj?.phase === 'completed') {
        return { id, label, state: 'complete', detail: `${flags.length}/${flags.length}` }
      }
      return { id, label, state: 'idle', detail: `${done}/${flags.length}` }
    }

    return [
      resolveGroup(
        'fast_sync',
        'Fast Sync',
        fastRunning,
        p.fastPaused,
        [
          p.traceStatus.exists,
          Boolean(p.inferredEdgesStatus?.exists),
          Boolean(p.augmentationStatus?.total_nodes),
          Boolean(p.augmentationStatus?.total_nodes && !p.validating),
          Boolean(p.knowledgeStatus?.chunks_embedded),
        ],
        fastRun,
        p.pipelineLastRuns?.fast_sync as typeof fastRun,
      ),
      resolveGroup(
        'deep_enrichment',
        'Deep Enrichment',
        deepRunning,
        p.deepPaused,
        [
          Boolean(p.epistemicStatus?.enriched_nodes),
          Boolean(p.groupReasoningStatus?.analyzed),
          Boolean(p.moduleStatus?.module_count),
          Boolean(p.deepeningStatus?.settled_count),
          Boolean(p.deepKnowledgeStatus?.chunks_embedded),
        ],
        deepRun,
        p.pipelineLastRuns?.deep_enrichment as typeof fastRun,
      ),
      resolveGroup(
        'finalize',
        'Finalize',
        finRunning,
        p.finalizePaused,
        [
          Boolean(atlas.atlasStatus?.exists),
          Boolean(p.rulesStatus?.generated),
          Boolean(p.conceptsStatus?.seeded),
          Boolean(p.auditPipelineStatus?.exists),
          Boolean(p.antibodiesStatus?.count),
        ],
        finRun,
        p.pipelineLastRuns?.finalize as typeof fastRun,
      ),
    ]
  }, [
    p.pipelineGroups,
    p.pipelineLastRuns,
    p.traceStatus.building,
    p.traceStatus.exists,
    p.inferredEdgesRunning,
    p.inferredEdgesStatus?.exists,
    p.augmenting,
    p.augmentationStatus?.total_nodes,
    p.validating,
    p.fastKnowledgeBuilding,
    p.knowledgeStatus?.chunks_embedded,
    p.fastPaused,
    p.epistemicRunning,
    p.epistemicStatus?.enriched_nodes,
    p.groupReasoningRunning,
    p.groupReasoningStatus?.analyzed,
    p.clusterRunning,
    p.moduleStatus?.module_count,
    p.deepeningRunning,
    p.deepeningStatus?.settled_count,
    p.deepKnowledgeBuilding,
    p.deepKnowledgeStatus?.chunks_embedded,
    p.deepPaused,
    p.finalizeRunning,
    p.finalizePaused,
    p.rulesStatus?.generated,
    p.conceptsStatus?.seeded,
    p.auditPipelineStatus?.exists,
    p.antibodiesStatus?.count,
    atlas.atlasStatus,
  ])

  const scopeControls = useMemo(
    () => ({
      scopes: scopes.scopes,
      activeScopeId: scopes.activeScopeId,
      onSelectScope: scopes.setActiveScopeId,
      onCreateScope: scopes.createScope,
    }),
    [scopes.scopes, scopes.activeScopeId, scopes.setActiveScopeId, scopes.createScope],
  )

  return {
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
    auxViews: {
      logConsoleView,
      aiGatewayView,
      aiModelsSettingsView,
      mcpSnippetView,
      pinnedFilesView,
    },
    mcpIntegration: {
      resolveMcpConfig,
      mcpStatus,
      handleMCPInstall,
      handleMCPUninstall,
      fetchMcpStatus,
    },
  }
}
