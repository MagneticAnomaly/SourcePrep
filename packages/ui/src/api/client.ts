import { ApiClientError } from './errors';
import type {
  ArchGraphResponse, ArchSummaryResponse, ArchState,
  ArchNote, ArchNoteCreate, ArchNoteUpdate,
  ACR, ACRCreate, LinkedIssue, LinkIssueRequest,
} from '../types/architecture';
import type {
  ApiEnvelope,
  AssembleContextRequest,
  AssembleContextResponse,
  CreateProjectRequest,
  CreateProjectResponse,
  UpdateProjectRequest,
  UpdateProjectResponse,
  DeleteProjectResponse,
  BuildProjectResponse,
  ListProjectsResponse,
  SearchRequest,
  SearchResponse,
  WatchActionResponse,
} from './types';
import type { LLMStatus, LicenseStatus, Project, ProjectSummary, ProjectStatus, TraceCoverage, TraceCoverageSummary, TraceStatus, WatchStatus, GlobalConfig, ModelStatusResult, ModelReadinessStatus, AugmentationStatus, DeepAnalysisRunStatus, LLMSlotsStatus, EpistemicStatus, ModuleStatus, DeepeningStatus, KnowledgeEmbeddingStatus, GraphEngineStatus, PipelineStatus, PipelinePauseResult, PipelineResumeResult, CrashedPipelineRun, AssignmentMode, LLMAssignmentBlock, ScopeRecord, ScopesListResponse, SyncStatus, ArcheologyPreflight, ArcheologyAuthorizeArgs, ArcheologySnapshot, FolderListing, NativeFolderPickOptions, NativeFolderPickResult } from '../types';

export interface FileTreeNode {
  name: string;
  type: 'file' | 'folder';
  children?: FileTreeNode[];
  status?: 'indexed' | 'pending' | 'pending_removal' | 'ignored' | 'error';
  chunks?: number;
  has_children?: boolean;
}

// ── Vendor scan ──────────────────────────────────────────────
export interface VendorCandidate {
  path: string;
  rel_path: string;
  size_bytes: number;
  file_count: number;
  reason: string;
  tier: 'auto' | 'propose';
  in_gitignore: boolean;
  is_git_repo: boolean;
}

export interface VendorScanResult {
  auto_excluded: string[];
  proposed: VendorCandidate[];
  gitignore_gaps: VendorCandidate[];
  scanned_at: number;
  status: 'pending' | 'complete' | 'failed';
  error: string | null;
}

export interface ApplyVendorProposalsRequest {
  /** Rel-paths to ADD to exclude_globs (as `**\/rel_path/**`). */
  exclude: string[];
  /** Rel-paths to REMOVE from exclude_globs — used when the user un-checks
   * a pre-excluded item in the file tree to bring it back into the index. */
  unexclude?: string[];
  dismiss: string[];
  add_to_gitignore: string[];
}

export interface ApplyVendorProposalsResponse {
  config: Record<string, unknown>;
  dismissed_proposals: string[];
}

/** Whether the daemon runs the code on disk (`prep.services.code_freshness`). */
export interface DaemonCodeFreshness {
  stale: boolean;
  changed_count: number;
  /** Up to five changed source files, relative to the package root. */
  changed: string[];
  started_at?: string | null;
  checked_at?: string | null;
}

export interface HealthResponse {
  status: string;
  version: string;
  /** Absent on daemons older than 2026-10-17. */
  code?: DaemonCodeFreshness | null;
}

/** What a rebuild Stop would restore for the current attempt (DEC-8). */
export interface RebuildRollbackPreview {
  attempt_id: string | null;
  files: string[];
  conflicts: string[];
  missing_evidence: string[];
  missing_checkpoint: boolean;
  /** Stages whose cleared rows cannot be restored; they re-run instead. */
  rerun_stages?: string[];
  /** Files a confirmation restores now (or removes, if the rebuild created them). */
  to_restore?: string[];
  /** The running stage's files, restored once that stage's worker stops. */
  in_flight?: string[];
}

export interface RebuildRollbackResult {
  restored: string[];
  preserved_conflicts: string[];
  missing_evidence?: string[];
  /** Files whose copy or removal failed; a retry can complete them. */
  restore_failures?: string[];
  rerun_stages?: string[];
  barrier_cleared?: boolean;
  complete: boolean;
}

export interface RebuildDiscardResult {
  stopped: boolean;
  discarded: boolean;
  barrier_cleared: boolean;
  rerun_stages: string[];
}

export interface ApiClient {
  // Configuration
  readonly baseUrl: string;

  // Health
  getHealth(): Promise<HealthResponse>;

  // Native OS folder/file dialog via the local daemon (Finder, Explorer, Zenity/KDialog).
  pickFolder(opts?: NativeFolderPickOptions): Promise<NativeFolderPickResult>;

  // Fallback folder browser: the folders inside a folder on the daemon's machine.
  // No path lists the home folder.
  listFolders(path?: string, opts?: { showHidden?: boolean }): Promise<FolderListing>;

  // Projects CRUD
  listProjects(): Promise<ListProjectsResponse>;
  createProject(request: CreateProjectRequest): Promise<CreateProjectResponse>;
  getProject(projectId: string): Promise<{ project: Project }>;
  updateProject(projectId: string, request: UpdateProjectRequest): Promise<UpdateProjectResponse>;
  deleteProject(projectId: string, purge?: boolean): Promise<DeleteProjectResponse>;
  archiveProject(projectId: string): Promise<{ project: ProjectSummary }>;
  unarchiveProject(projectId: string): Promise<{ project: ProjectSummary }>;

  // Project status & build
  getProjectStatus(projectId: string): Promise<ProjectStatus>;
  buildProject(projectId: string, force?: boolean, includedPaths?: string[]): Promise<BuildProjectResponse>;

  // Team Sync (Phase 06)
  /** Force an immediate team-index sync (Team tier). Returns the refreshed SyncStatus. */
  syncNow(projectId: string): Promise<SyncStatus>;

  // Archeology (Plan 2026-09-08)
  /** Pre-flight estimate for an archeology run. Never cached — the estimate is
   *  the consent surface's evidence, and a stale one misstates the cost. */
  getArcheologyPreflight(
    projectId: string,
    opts?: { resolution?: number; windowTokens?: number },
  ): Promise<ArcheologyPreflight>;
  /** Authorize and launch. The server refuses without the consent block. */
  runArcheology(
    projectId: string,
    args: ArcheologyAuthorizeArgs,
  ): Promise<{ started: boolean; clusters: number; token_ceiling: number; estimated_input_tokens: number }>;
  /** The blueprint store, for the Subsystem Blueprints panel. */
  getArcheologySnapshot(
    projectId: string,
    includeNarrative?: boolean,
  ): Promise<ArcheologySnapshot>;
  /** The only path that removes the four output files — they survive every
   *  pipeline reset scope precisely so nothing else can take them (B3). */
  discardArcheology(projectId: string): Promise<{ removed: string[] }>;

  // Search & context
  search(projectId: string, request: SearchRequest): Promise<SearchResponse>;
  assembleContext(projectId: string, request: AssembleContextRequest): Promise<AssembleContextResponse>;

  // Trace
  getTraceStatus(projectId: string): Promise<TraceStatus>;
  searchTrace(projectId: string, query: string, kinds?: string[], limit?: number): Promise<{ nodes: any[] }>;
  getTraceNode(projectId: string, nodeId: string): Promise<{ node: any; in_degree: number; out_degree: number }>;
  getTraceNeighbors(projectId: string, nodeId: string, direction?: string): Promise<{ nodes: any[]; edges: any[] }>;
  buildTrace(projectId: string): Promise<{ started: boolean }>;
  getTraceCoverage(projectId: string): Promise<TraceCoverage>;
  getTraceCoverageSummary(projectId: string): Promise<{ summary: TraceCoverageSummary | null; building: boolean }>;
  updateTraceIgnore(projectId: string, action: 'add' | 'remove', patterns: string[]): Promise<{ ignore_patterns: string[] }>;

  // Roots & Files
  getProjectRoots(projectId: string): Promise<{ roots: string[] }>;
  getProjectFiles(projectId: string, path?: string, depth?: number): Promise<{ path: string; tree: FileTreeNode[] }>;
  getProjectFileContent(projectId: string, path: string): Promise<{ content: string; path: string; size: number }>;
  detectStack(projectId: string): Promise<{ recommended_globs: string[]; detected_presets: string[]; all_presets: Record<string, string[]> }>;

  // Watch
  startWatch(projectId: string): Promise<WatchActionResponse>;
  stopWatch(projectId: string): Promise<WatchActionResponse>;
  getWatchStatus(projectId: string): Promise<WatchStatus>;

  // Path Weights
  getPathWeights(projectId: string): Promise<{ path_weights: Record<string, number> }>;
  updatePathWeights(projectId: string, pathWeights: Record<string, number>): Promise<{ path_weights: Record<string, number> }>;

  // Included Paths (Knowledge Scope)
  getIncludedPaths(projectId: string): Promise<{ included_paths: string[] }>;
  updateIncludedPaths(projectId: string, includedPaths: string[]): Promise<{ included_paths: string[] }>;

  // LLM
  getLLMStatus(): Promise<LLMStatus>;

  // Embedding
  getEmbeddingStatus(): Promise<{ available: boolean; model: string; dim: number; downloaded: boolean }>;
  downloadEmbedding(): Promise<{ status: string }>;

  // Activity & Coverage
  getProjectActivity(projectId: string, weeks?: number): Promise<{ days: any[]; totals: { embeddings: number; trace: number; builds: number } }>;
  getProjectCoverage(projectId: string): Promise<{ tree: any[] }>;

  // License
  getLicense(): Promise<LicenseStatus>;
  activateLicense(key: string): Promise<LicenseStatus>;
  deactivateLicense(): Promise<LicenseStatus>;
  setDevTierOverride(tier: string | null): Promise<LicenseStatus>;

  // Global Config
  getGlobalConfig(): Promise<GlobalConfig>;
  updateGlobalConfig(config: GlobalConfig): Promise<GlobalConfig>;
  /**
   * Phase 119 Phase A 5b: variant of {@link updateGlobalConfig} that preserves
   * the response envelope's optional `warnings` array.  Use this on save paths
   * where the user should be nudged about advisory issues (e.g. saving an
   * Ollama Cloud endpoint without a plan tier).  Save still succeeds.
   */
  updateGlobalConfigWithWarnings(config: GlobalConfig): Promise<{ data: GlobalConfig; warnings: string[] }>;

  // LLM Proxy
  testLLMConnectivity(): Promise<{ ollama: { connected: boolean } }>;
  testLLMEndpoint(provider: string, url: string, apiKey?: string): Promise<{ success: boolean; models?: string[] }>;
  fetchLLMModels(provider: string, url: string, apiKey?: string): Promise<{ models: string[] }>;
  testLLMModel(provider: string, url: string, model: string, kind: string, apiKey?: string, slot?: string): Promise<{ success: boolean; message: string; model_status?: ModelReadinessStatus; warnings?: string[]; recommendations?: Record<string, any> }>;
  getModelStatus(provider: string, url: string, model: string, ensureReady?: boolean, apiKey?: string): Promise<ModelStatusResult>;

  // LLM Slot Connectivity
  getLLMSlotsStatus(): Promise<LLMSlotsStatus>;
  switchAssignmentMode(mode: AssignmentMode, blocks?: LLMAssignmentBlock[]): Promise<{ success: boolean; old_mode: string; new_mode: string; unloaded_models: string[]; kept_models: string[] }>;

  // Augmentation & Deep Analysis
  getAugmentStatus(projectId: string): Promise<AugmentationStatus>;
  runAugmentation(projectId: string, maxItems?: number): Promise<{ started: boolean; task_id: string }>;
  getDeepAnalysisStatus(projectId: string): Promise<DeepAnalysisRunStatus>;
  runDeepAnalysis(projectId: string, opts?: { max_items?: number; max_tokens?: number; max_minutes?: number }): Promise<{ started: boolean; task_id: string }>;
  cancelDeepAnalysis(projectId: string): Promise<{ cancelled: boolean }>;

  // Index destruction (Reset All — destroyGraph removed as redundant subset)
  destroyIndex(projectId: string, opts?: { force?: boolean }): Promise<{ deleted: string[]; errors: string[] }>;
  // Scoped Danger-Zone resets — same safety as destroyIndex but keep
  // fast_sync (stages 1-5) intact.
  destroyEnrichmentFull(projectId: string): Promise<{ deleted: string[]; errors: string[] }>;
  destroyFinalizeFull(projectId: string): Promise<{ deleted: string[]; errors: string[] }>;
  destroyCodeIndex(projectId: string, opts?: { force?: boolean }): Promise<{ deleted: string[]; errors: string[]; backup?: string }>;
  destroyAtlas(projectId: string): Promise<{ deleted: string[]; errors: string[] }>;
  destroyGroupReasoning(projectId: string): Promise<{ deleted: string[]; errors: string[] }>;
  destroyDeepEnrichment(projectId: string): Promise<{ deleted: string[]; errors: string[] }>;

  // Epistemic Enrichment, Modules & Deepening
  getEpistemicStatus(projectId: string): Promise<EpistemicStatus>;
  runEpistemic(projectId: string, maxItems?: number): Promise<{ started: boolean; task_id: string }>;
  getModuleStatus(projectId: string): Promise<ModuleStatus>;
  runModuleSynthesis(projectId: string): Promise<{ started: boolean; task_id: string }>;
  getDeepeningStatus(projectId: string): Promise<DeepeningStatus>;
  runDeepening(projectId: string, opts?: { max_iterations?: number; batch_size?: number }): Promise<{ started: boolean; task_id: string }>;

  // Knowledge Embedding (Stage 7)
  getKnowledgeStatus(projectId: string): Promise<KnowledgeEmbeddingStatus>;
  runKnowledgeBuild(projectId: string): Promise<{ started: boolean; building: boolean }>;

  // Unified Graph Engine
  getGraphEngineStatus(projectId: string): Promise<GraphEngineStatus>;

  // Pipeline Orchestrator (Phase 24 SM-6)
  runPipelineFast(projectId: string, opts?: { force_from_start?: boolean }): Promise<{ started: boolean; group: string; force_from_start?: boolean }>;
  runPipelineDeep(projectId: string, opts?: { force_from_start?: boolean }): Promise<{ started: boolean; group: string; force_from_start?: boolean }>;
  runPipelineFinalize(projectId: string, opts?: { force?: boolean }): Promise<{ started: boolean; group: string }>;
  runPipelineAll(projectId: string): Promise<{ started: boolean; group: string }>;
  rebuildPipeline(projectId: string): Promise<{ started: boolean; group: string; mode: string }>;
  rebuildPipelineStop(projectId: string): Promise<{ stopped: boolean; was_active: boolean; cancelled: boolean }>;
  rebuildRollbackPreview(projectId: string): Promise<RebuildRollbackPreview>;
  confirmRebuildRollback(projectId: string, attemptId: string): Promise<{
    stopped: boolean;
    rollback: RebuildRollbackResult;
  }>;
  /** DEC-8 decision D1: keep the current data, ending the attempt without restoring. */
  discardRebuildAttempt(projectId: string, attemptId: string): Promise<RebuildDiscardResult>;
  /** last completed duration (seconds) for each rebuild scope. Null when no history. */
  getLastRebuildDuration(projectId: string): Promise<{ sync: number | null; enrichment: number | null; all: number | null }>;
  getPipelineStatus(projectId: string): Promise<PipelineStatus>;
  cancelPipeline(projectId: string, group: string): Promise<{ cancelled: boolean; group: string }>;
  pausePipeline(projectId: string, group: string): Promise<PipelinePauseResult>;
  resumePipeline(projectId: string, group: string): Promise<PipelineResumeResult>;
  swapPipelineModel(projectId: string, group: string): Promise<{ swapped: boolean; paused_at_stage: string; resumed: boolean }>;
  getPipelineBudget(projectId: string): Promise<{ tokens_used: number; max_tokens: number; window_minutes: number; remaining: number; window_resets_in: number }>;

  // Pipeline Crash Protection (Phase 25)
  getCrashedRuns(projectId?: string): Promise<{ crashed_runs: CrashedPipelineRun[]; count: number }>;
  resumeCrashedRun(runId: string): Promise<{ resumed: boolean; run_id: string }>;
  discardCrashedRun(runId: string): Promise<{ discarded: boolean; run_id: string }>;

  // Pipeline Provenance (Phase 49)
  getPipelineProvenance(projectId: string): Promise<import('../types').PipelineProvenance>;

  // Codebase Atlas 
  getAtlas(projectId: string, role?: string): Promise<import('../types').AtlasStatus>;

  // Pipeline stage triggers
  runPipelineStage(projectId: string, stageId: string, opts?: { force?: boolean }): Promise<{ started: boolean; group: string }>;

  // Built-in Roles
  listBuiltinRoles(): Promise<{ roles: import('../types').RoleVectorPayload[]; count: number }>;

  // Role Overrides
  listRoleOverrides(projectId: string): Promise<{ overrides: import('../types').RoleOverride[]; count: number }>;
  getRoleOverride(projectId: string, roleId: string): Promise<{ override: import('../types').RoleOverride | null }>;
  putRoleOverride(projectId: string, roleId: string, body: { max_chars?: number | null }): Promise<{ override: import('../types').RoleOverride }>;
  deleteRoleOverride(projectId: string, roleId: string): Promise<{ deleted: boolean }>;
  pinConceptToRole(projectId: string, roleId: string, conceptId: string): Promise<{ pinned_concept_ids: string[] }>;
  unpinConceptFromRole(projectId: string, roleId: string, conceptId: string): Promise<{ pinned_concept_ids: string[] }>;
  getRolesPinningConcept(projectId: string, conceptId: string): Promise<{ role_ids: string[]; count: number }>;

  // Settings Store (Phase 24)
  getSettings(): Promise<Record<string, any>>;
  getSetting(key: string): Promise<{ key: string; value: any }>;
  setSetting(key: string, value: any): Promise<{ key: string; value: any }>;
  deleteSetting(key: string): Promise<{ key: string; deleted: boolean }>;
  getPipelineConfig(): Promise<any>;
  updatePipelineConfig(config: {
    fast_sync_auto?: boolean;
    deep_enrichment_mode?: string;
    schedule_frequency?: string;
    schedule_day_of_week?: number;
    schedule_hour?: number;
    schedule_threshold_enabled?: boolean;
    schedule_time_enabled?: boolean;
    threshold_percent?: number;
    budget_enabled?: boolean;
    budget_max_tokens?: number;
    budget_max_minutes?: number;
    budget_max_items?: number;
    priority?: string;
    llm_concurrency?: number;
    llm_concurrency_fast?: number;
    llm_concurrency_code?: number;
    llm_concurrency_deep?: number;
  }): Promise<any>;
  getProjectSettings(projectId: string): Promise<Record<string, any>>;
  setProjectSetting(projectId: string, key: string, value: any): Promise<{ key: string; value: any }>;

  // Advanced Config
  getAdvancedConfig(): Promise<import('../types').AdvancedConfig>;
  updateAdvancedConfig(config: Partial<import('../types').AdvancedConfig>): Promise<import('../types').AdvancedConfig>;

  // Compute Nodes (Phase 45D)
  getComputeNodes(): Promise<{ nodes: import('../types').ComputeNode[]; count: number }>;
  createComputeNode(node: Omit<import('../types').ComputeNode, 'id'>): Promise<import('../types').ComputeNode>;
  updateComputeNode(nodeId: string, updates: Partial<import('../types').ComputeNode>): Promise<import('../types').ComputeNode>;
  deleteComputeNode(nodeId: string): Promise<{ deleted: string }>;
  getComputeNodeStatus(nodeId: string): Promise<import('../types').SchedulerNodeStatus & { node_id: string; name: string }>;
  getSchedulerStatus(): Promise<import('../types').SchedulerStatus>;

  // Admin Policy (EA-C3)
  getAdminPolicy(): Promise<import('../types').AdminPolicy>;

  // Admin Security (EA-I)
  getSecurityHealth(): Promise<import('../components/enterprise/EnterpriseAdminPanel').SecurityHealthResult>;
  getSecurityEvents(limit?: number): Promise<Array<{ timestamp: number; event_type: string; severity: string; message: string }>>;
  exportSecurityReport(): Promise<any>;
  exportAuditLog(format?: 'json' | 'csv'): Promise<any>;

  // Batch Estimate
  getBatchEstimate(): Promise<any>;

  // License validation (LS-2)
  validateLicense(): Promise<any>;
  getSeatStatus(): Promise<any>;
  provisionSeat(email: string): Promise<any>;

  // Scope Orchestrator (Phase 24 SM-8)
  getScopeStatus(projectId: string): Promise<any>;
  addScopeFiles(projectId: string, paths: string[]): Promise<any>;
  removeScopeFiles(projectId: string, paths: string[]): Promise<any>;
  triggerScopeRebuild(projectId: string): Promise<any>;

  // AutoAudit (triggerAudit removed; use
  // runPipelineStage(projectId, 'audit', {force: true}) instead)
  getAuditStatus(projectId: string): Promise<import('../types').AuditStatus>;
  getAuditFindings(projectId: string, opts?: { severity?: string; category?: string; limit?: number }): Promise<{ finding_count: number; total_finding_count: number; severity_counts: Record<string, number>; findings: import('../types').AuditFinding[] }>;
  getAuditReports(projectId: string): Promise<{ reports: import('../types').AuditReport[] }>;
  getAuditReport(projectId: string, reportName: string): Promise<{ name: string; content: string; size_bytes: number }>;

  // Spaghetti Finder (Phase 52)
  getSpaghettiScores(projectId: string, opts?: { tab?: string; limit?: number; refresh?: boolean }): Promise<import('../types').SpaghettiResult>;

  // Token Telemetry (Phase 56)
  getTokenUsage(projectId: string, since?: number): Promise<{ usage: Record<string, import('../types').TaskTokenUsage> }>;

  // Goalposts (Phase 57)
  getGoalposts(projectId: string): Promise<import('../types').GoalpostsResponse>;
  triggerGoalpostsGenerate(projectId: string): Promise<{ status: string; message: string }>;
  updateGoalpostsIntent(projectId: string, intent: string): Promise<{ product_intent: string }>;
  updateGoalpostProposal(projectId: string, proposalId: string, state: 'approved' | 'dismissed'): Promise<{ id: string; state: string }>;
  answerGoalpostQuestion(projectId: string, questionId: string, answer: string): Promise<{ id: string; answered: boolean }>;

  // Roadmap (Phase 59)
  getRoadmap(projectId: string): Promise<import('../types').RoadmapResponse>;
  createRoadmapNode(projectId: string, node: { title: string; description?: string; tier?: string; category?: string; priority?: string }): Promise<{ id: string; tier: string; position: number }>;
  updateRoadmapNode(projectId: string, nodeId: string, updates: Partial<import('../types').RoadmapNode>): Promise<{ id: string; tier: string; state: string }>;
  deleteRoadmapNode(projectId: string, nodeId: string): Promise<{ deleted: string }>;
  generateRoadmapProposals(projectId: string): Promise<{ status: string; message: string }>;
  updateRoadmapEthos(projectId: string, ethos: string): Promise<{ app_ethos: string }>;
  reorderRoadmapNodes(projectId: string, tier: string, nodeIds: string[]): Promise<{ tier: string; count: number }>;
  scanRoadmapTodos(projectId: string): Promise<{ status: string; message: string }>;
  answerRoadmapQuestion(projectId: string, questionId: string, answer: string): Promise<{ id: string; answered: boolean }>;

  // Roadmap GitHub + Mining (Phase 59D)
  syncGitHub(projectId: string): Promise<{ status: string; message: string }>;
  getGitHubStatus(projectId: string): Promise<import('../types').GitHubStatus>;
  mineRoadmap(projectId: string): Promise<{ status: string; message: string }>;

  // Roadmap Webhook + Push + Sprint (Phase 59D-2/3/4)
  pushToGitHub(projectId: string, nodeIds: string[]): Promise<import('../types').PushGitHubResult>;
  getVelocity(projectId: string): Promise<import('../types').VelocityResponse>;
  suggestSprint(projectId: string): Promise<import('../types').SprintSuggestion>;

  // Roadmap Node Execution (Phase 59E)
  executeNode(projectId: string, nodeId: string): Promise<{ node_id: string; guidance: string; tokens_used: number; model: string }>;

  // Opportunities (Phase 63)
  getOpportunities(projectId: string, opts?: { category?: string; min_priority?: string; source?: string; include_dismissed?: boolean; limit?: number }): Promise<{ item_count: number; items: any[] }>;
  refreshOpportunities(projectId: string): Promise<{ item_count: number; summary: any; items: any[] }>;
  getOpportunitiesSummary(projectId: string): Promise<{ total: number; dismissed: number; critical: number; warning: number; info: number; last_refresh: string | null; by_priority: Record<string, number>; by_category: Record<string, number>; by_source: Record<string, number> }>;
  dismissOpportunity(projectId: string, itemId: string): Promise<{ dismissed: string }>;
  restoreOpportunity(projectId: string, itemId: string): Promise<{ restored: string }>;
  exportOpportunities(projectId: string, format: string, opts?: { category?: string; min_priority?: string; source?: string }): Promise<string>;

  // Agent Operations (Phase 67)
  getAgentsStatus(projectId: string): Promise<{ hr: { role_count: number; roles: string[] }; researcher: { run_count: number; latest_run: string | null }; custodian: { archive_count: number } }>;
  getHRReadiness(projectId: string): Promise<{ score: number; ready_for_list: boolean; ready_for_auto: boolean; dimensions: Record<string, number>; missing: string[] }>;
  getHRRoster(projectId: string): Promise<{ roles: Array<{ slug: string; display_name: string; has_agents_md: boolean; has_soul_md: boolean; has_knowledge_md: boolean }> }>;
  generateHRRoles(projectId: string, mode: string, roleNames: string[]): Promise<{ roles_generated: number; slugs: string[] }>;
  auditHRRoles(projectId: string): Promise<{ role_fitness: Array<{ slug: string; display_name: string; fitness_score: number; recommendation: string }>; coverage_gaps: string[] }>;
  runResearcher(projectId: string, maxTopics: number): Promise<{ plans: any[]; count: number }>;
  getResearchHistory(projectId: string): Promise<{ runs: Array<{ run_id: string; timestamp: string; topic_count: number; plan_count: number }> }>;
  runCustodian(projectId: string, dryRun: boolean, maxFiles: number): Promise<{ dry_run: boolean; branch_name: string; candidate_count: number; candidates: any[] }>;
  getCustodianManifest(projectId: string): Promise<{ entries: any[] }>;

  // Architecture Diagram (Phase 71)
  getArchitectureGraph(projectId: string, layerPath?: string, showOrphans?: boolean): Promise<ArchGraphResponse>;
  getArchitectureSummary(projectId: string): Promise<ArchSummaryResponse>;
  getArchitectureState(projectId: string): Promise<ArchState>;
  saveArchitectureState(projectId: string, state: ArchState): Promise<{ saved: boolean }>;
  listArchitectureNotes(projectId: string): Promise<ArchNote[]>;
  createArchitectureNote(projectId: string, note: ArchNoteCreate): Promise<ArchNote>;
  updateArchitectureNote(projectId: string, noteId: string, updates: ArchNoteUpdate): Promise<ArchNote>;
  deleteArchitectureNote(projectId: string, noteId: string): Promise<{ deleted: boolean }>;

  // Architecture Governance (Phase 71B)
  listACRs(projectId: string): Promise<ACR[]>;
  createACR(projectId: string, acr: ACRCreate): Promise<ACR>;
  approveACR(projectId: string, acrId: string): Promise<ACR>;
  rejectACR(projectId: string, acrId: string): Promise<ACR>;
  listIssueLinks(projectId: string): Promise<LinkedIssue[]>;
  linkIssue(projectId: string, nodeId: string, body: LinkIssueRequest): Promise<{ linked: boolean }>;
  unlinkIssue(projectId: string, nodeId: string, issueId: string): Promise<{ unlinked: boolean }>;
  generateBriefing(projectId: string, nodeId: string, scope?: 'module' | 'file'): Promise<{ briefing: string }>;

  // Per-stage restore
  listStageBackups(projectId: string, stageId: string, signal?: AbortSignal): Promise<import('../types').StageBackupsResponse>;
  restoreStageFromSnapshot(projectId: string, stageId: string, snapshotId: string): Promise<import('../types').StageRestoreResponse>;

  // Pipeline health
  getPipelineHealth(projectId: string, signal?: AbortSignal): Promise<import('../types').PipelineHealth>;
  clearResetBarrier(projectId: string): Promise<{ cleared: boolean; previous_reason: string | null }>;

  // Named Scopes (Phase 120)
  listScopes(projectId: string): Promise<ScopesListResponse>;
  getScope(projectId: string, scopeId: string): Promise<ScopeRecord>;
  createScope(
    projectId: string,
    body: { display_name: string; paths?: string[]; assigned_to_role?: string | null },
  ): Promise<ScopeRecord>;
  updateScope(
    projectId: string,
    scopeId: string,
    body: { display_name?: string; assigned_to_role?: string | null },
  ): Promise<ScopeRecord>;
  deleteScope(projectId: string, scopeId: string): Promise<void>;
  addPathsToScope(projectId: string, scopeId: string, paths: string[]): Promise<ScopeRecord>;
  removePathsFromScope(projectId: string, scopeId: string, paths: string[]): Promise<ScopeRecord>;

  // Vendor scan
  getVendorScan(projectId: string): Promise<VendorScanResult>;
  rescanVendor(projectId: string): Promise<VendorScanResult>;
  applyVendorProposals(
    projectId: string,
    request: ApplyVendorProposalsRequest,
  ): Promise<ApplyVendorProposalsResponse>;
}

export interface ApiClientConfig {
  baseUrl?: string;
  apiKey?: string;
  fetchImpl?: typeof fetch;
}

export class PrepApiClient implements ApiClient {
  public readonly baseUrl: string;
  private readonly apiKey?: string;
  private readonly fetchImpl: typeof fetch;

  constructor(config?: ApiClientConfig) {
    this.baseUrl = config?.baseUrl ?? 'http://127.0.0.1:8400';
    this.apiKey = config?.apiKey;
    this.fetchImpl = config?.fetchImpl ?? fetch.bind(globalThis);
  }

  // ── Health ──────────────────────────────────────────────────

  async getHealth(): Promise<HealthResponse> {
    // /health returns raw JSON, not an envelope
    const res = await this.fetchImpl(new URL('/health', this.baseUrl).toString(), {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new ApiClientError(`Health check failed: HTTP ${res.status}`);
    return res.json();
  }

  // ── Folder picker & browser ─────────────────────────────────

  /**
   * Opens the host OS's native folder/file dialog (macOS Finder, Windows
   * Explorer, Linux desktop picker) on the daemon's machine and returns the
   * chosen full path. Uses a generous timeout so the user can browse freely.
   */
  async pickFolder(opts?: NativeFolderPickOptions): Promise<NativeFolderPickResult> {
    return this.requestEnvelope<NativeFolderPickResult>('/folders/pick', {
      method: 'POST',
      body: {
        initial_path: opts?.initialPath ?? null,
        directory: opts?.directory ?? true,
        prompt: opts?.prompt ?? null,
      },
      timeoutMs: 10 * 60 * 1000,
      signal: opts?.signal,
    });
  }

  /**
   * A POST although it changes nothing: the daemon's Origin check covers
   * writes only, and a path in a query string would land in its access log.
   */
  async listFolders(path?: string, opts?: { showHidden?: boolean }): Promise<FolderListing> {
    return this.requestEnvelope<FolderListing>('/folders/list', {
      method: 'POST',
      body: { path: path ?? null, show_hidden: opts?.showHidden ?? false },
    });
  }

  // ── Projects CRUD ──────────────────────────────────────────

  async listProjects(): Promise<ListProjectsResponse> {
    return this.requestEnvelope<ListProjectsResponse>('/projects');
  }

  async createProject(request: CreateProjectRequest): Promise<CreateProjectResponse> {
    return this.requestEnvelope<CreateProjectResponse>('/projects', {
      method: 'POST',
      body: request,
    });
  }

  async getProject(projectId: string): Promise<{ project: Project }> {
    return this.requestEnvelope<{ project: Project }>(`/projects/${encodeURIComponent(projectId)}`);
  }

  async updateProject(projectId: string, request: UpdateProjectRequest): Promise<UpdateProjectResponse> {
    return this.requestEnvelope<UpdateProjectResponse>(`/projects/${encodeURIComponent(projectId)}`, {
      method: 'PUT',
      body: request,
    });
  }

  async deleteProject(projectId: string, purge = false): Promise<DeleteProjectResponse> {
    const url = `/projects/${projectId}${purge ? '?purge=true' : ''}`;
    return this.requestEnvelope<DeleteProjectResponse>(url, {
      method: 'DELETE',
    });
  }

  async archiveProject(projectId: string): Promise<{ project: ProjectSummary }> {
    const url = `/projects/${projectId}/archive`;
    return this.requestEnvelope<{ project: ProjectSummary }>(url, {
      method: 'POST',
    });
  }

  async unarchiveProject(projectId: string): Promise<{ project: ProjectSummary }> {
    const url = `/projects/${projectId}/unarchive`;
    return this.requestEnvelope<{ project: ProjectSummary }>(url, {
      method: 'POST',
    });
  }

  // ── Status & Build ─────────────────────────────────────────

  async getProjectStatus(projectId: string): Promise<ProjectStatus> {
    return this.requestEnvelope<ProjectStatus>(`/projects/${encodeURIComponent(projectId)}/status`);
  }

  // ── Team Sync (Phase 06) ────────────────────────────────────

  async syncNow(projectId: string): Promise<SyncStatus> {
    return this.requestEnvelope<SyncStatus>(`/projects/${encodeURIComponent(projectId)}/sync/now`, {
      method: 'POST',
    });
  }

  async buildProject(projectId: string, full = false, includedPaths?: string[]): Promise<BuildProjectResponse> {
    return this.requestEnvelope<BuildProjectResponse>(`/projects/${encodeURIComponent(projectId)}/build`, {
      method: 'POST',
      query: { full },
      body: includedPaths?.length ? { included_paths: includedPaths } : undefined,
    });
  }

  // ── Archeology (Plan 2026-09-08) ───────────────────────────

  /** Pre-flight estimate. Read before the modal opens; never cached — the
   *  estimate is the consent surface's evidence and a stale one misleads. */
  async getArcheologyPreflight(
    projectId: string,
    opts: { resolution?: number; windowTokens?: number } = {},
  ): Promise<ArcheologyPreflight> {
    return this.requestEnvelope<ArcheologyPreflight>(
      `/projects/${encodeURIComponent(projectId)}/archeology/preflight`,
      {
        query: {
          ...(opts.resolution != null ? { resolution: opts.resolution } : {}),
          ...(opts.windowTokens != null ? { window_tokens: opts.windowTokens } : {}),
        },
      },
    );
  }

  /** Authorize and launch. `acknowledged` is sent explicitly rather than
   *  inferred: the server refuses without it, and that is the point. */
  async runArcheology(
    projectId: string,
    args: ArcheologyAuthorizeArgs,
  ): Promise<{ started: boolean; clusters: number; token_ceiling: number; estimated_input_tokens: number }> {
    return this.requestEnvelope(`/projects/${encodeURIComponent(projectId)}/archeology/run`, {
      method: 'POST',
      body: {
        consent: { origin: args.origin, acknowledged: true },
        token_ceiling: args.token_ceiling,
        resolution: args.resolution,
        ...(args.window_tokens != null ? { window_tokens: args.window_tokens } : {}),
      },
    });
  }

  /** The blueprint store, for the Subsystem Blueprints panel. */
  async getArcheologySnapshot(
    projectId: string,
    includeNarrative = false,
  ): Promise<ArcheologySnapshot> {
    return this.requestEnvelope<ArcheologySnapshot>(
      `/projects/${encodeURIComponent(projectId)}/archeology/snapshot`,
      { query: includeNarrative ? { include_narrative: true } : {} },
    );
  }

  /** The only path that removes the four output files — they survive every
   *  pipeline reset scope precisely so nothing else can take them (B3). */
  async discardArcheology(projectId: string): Promise<{ removed: string[] }> {
    return this.requestEnvelope(`/projects/${encodeURIComponent(projectId)}/archeology/discard`, {
      method: 'POST',
    });
  }

  // ── Search & Context ───────────────────────────────────────

  async search(projectId: string, request: SearchRequest): Promise<SearchResponse> {
    return this.requestEnvelope<SearchResponse>(`/projects/${encodeURIComponent(projectId)}/search`, {
      method: 'POST',
      body: request,
    });
  }

  async assembleContext(projectId: string, request: AssembleContextRequest): Promise<AssembleContextResponse> {
    return this.requestEnvelope<AssembleContextResponse>(`/projects/${encodeURIComponent(projectId)}/context`, {
      method: 'POST',
      body: request,
    });
  }

  // ── Trace ──────────────────────────────────────────────────

  async getTraceStatus(projectId: string): Promise<TraceStatus> {
    return this.requestEnvelope<TraceStatus>(`/projects/${encodeURIComponent(projectId)}/trace/status`);
  }

  async searchTrace(projectId: string, query: string, kinds?: string[], limit: number = 20): Promise<{ nodes: any[] }> {
    return this.requestEnvelope<{ nodes: any[] }>(`/projects/${encodeURIComponent(projectId)}/trace/search`, {
      method: 'POST',
      body: { query, kinds, limit },
    });
  }

  async getTraceNode(projectId: string, nodeId: string): Promise<{ node: any; in_degree: number; out_degree: number }> {
    return this.requestEnvelope<{ node: any; in_degree: number; out_degree: number }>(
      `/projects/${encodeURIComponent(projectId)}/trace/nodes/${encodeURI(nodeId)}`
    );
  }

  async getTraceNeighbors(projectId: string, nodeId: string, direction: string = 'both'): Promise<{ nodes: any[]; edges: any[] }> {
    return this.requestEnvelope<{ nodes: any[]; edges: any[] }>(
      `/projects/${encodeURIComponent(projectId)}/trace/neighbors/${encodeURI(nodeId)}`,
      { query: { direction } }
    );
  }

  async buildTrace(projectId: string): Promise<{ started: boolean }> {
    return this.requestEnvelope<{ started: boolean }>(`/projects/${encodeURIComponent(projectId)}/trace/build`, {
      method: 'POST',
    });
  }

  async getTraceCoverage(projectId: string): Promise<TraceCoverage> {
    return this.requestEnvelope<TraceCoverage>(`/projects/${encodeURIComponent(projectId)}/trace/coverage`, {
      timeoutMs: 90_000,  // Coverage can be slow on large codebases (filesystem scan)
    });
  }

  async getTraceCoverageSummary(projectId: string): Promise<{ summary: TraceCoverageSummary | null; building: boolean }> {
    return this.requestEnvelope<{ summary: TraceCoverageSummary | null; building: boolean }>(
      `/projects/${encodeURIComponent(projectId)}/trace/coverage/summary`
    );
  }

  async updateTraceIgnore(projectId: string, action: 'add' | 'remove', patterns: string[]): Promise<{ ignore_patterns: string[] }> {
    return this.requestEnvelope<{ ignore_patterns: string[] }>(`/projects/${encodeURIComponent(projectId)}/trace/ignore`, {
      method: 'POST',
      body: { action, patterns },
    });
  }

  // ── Roots ──────────────────────────────────────────────────

  async getProjectRoots(projectId: string): Promise<{ roots: string[] }> {
    return this.requestEnvelope<{ roots: string[] }>(`/projects/${encodeURIComponent(projectId)}/roots`);
  }

  async getProjectFiles(projectId: string, path: string = '', depth: number = 3): Promise<{ path: string; tree: FileTreeNode[] }> {
    const params = new URLSearchParams();
    if (path) params.set('path', path);
    if (depth !== 3) params.set('depth', String(depth));
    const qs = params.toString();
    return this.requestEnvelope<{ path: string; tree: FileTreeNode[] }>(
      `/projects/${encodeURIComponent(projectId)}/files${qs ? `?${qs}` : ''}`
    );
  }

  async getProjectFileContent(projectId: string, path: string): Promise<{ content: string; path: string; size: number }> {
    const data = await this.requestEnvelope<{ file: { content: string; path: string; bytes: number } }>(
      `/projects/${encodeURIComponent(projectId)}/file?path=${encodeURIComponent(path)}`
    );
    return { content: data.file.content, path: data.file.path, size: data.file.bytes };
  }

  async detectStack(projectId: string): Promise<{ recommended_globs: string[]; detected_presets: string[]; all_presets: Record<string, string[]> }> {
    return this.requestEnvelope<{ recommended_globs: string[]; detected_presets: string[]; all_presets: Record<string, string[]> }>(
      `/projects/${encodeURIComponent(projectId)}/detect-stack`
    );
  }

  // ── Watch ──────────────────────────────────────────────────

  async startWatch(projectId: string): Promise<WatchActionResponse> {
    return this.requestEnvelope<WatchActionResponse>(`/projects/${encodeURIComponent(projectId)}/watch/start`, {
      method: 'POST',
    });
  }

  async stopWatch(projectId: string): Promise<WatchActionResponse> {
    return this.requestEnvelope<WatchActionResponse>(`/projects/${encodeURIComponent(projectId)}/watch/stop`, {
      method: 'POST',
    });
  }

  async getWatchStatus(projectId: string): Promise<WatchStatus> {
    return this.requestEnvelope<WatchStatus>(`/projects/${encodeURIComponent(projectId)}/watch/status`);
  }

  // ── Path Weights ──────────────────────────────────────────

  async getPathWeights(projectId: string): Promise<{ path_weights: Record<string, number> }> {
    return this.requestEnvelope<{ path_weights: Record<string, number> }>(
      `/projects/${encodeURIComponent(projectId)}/path_weights`
    );
  }

  async updatePathWeights(projectId: string, pathWeights: Record<string, number>): Promise<{ path_weights: Record<string, number> }> {
    return this.requestEnvelope<{ path_weights: Record<string, number> }>(
      `/projects/${encodeURIComponent(projectId)}/path_weights`,
      { method: 'PUT', body: { path_weights: pathWeights } }
    );
  }

  // ── Included Paths (Knowledge Scope) ──────────────────────

  async getIncludedPaths(projectId: string): Promise<{ included_paths: string[] }> {
    return this.requestEnvelope<{ included_paths: string[] }>(
      `/projects/${encodeURIComponent(projectId)}/included_paths`
    );
  }

  async updateIncludedPaths(projectId: string, includedPaths: string[]): Promise<{ included_paths: string[] }> {
    return this.requestEnvelope<{ included_paths: string[] }>(
      `/projects/${encodeURIComponent(projectId)}/included_paths`,
      { method: 'PUT', body: { included_paths: includedPaths } }
    );
  }

  // ── LLM ────────────────────────────────────────────────────

  async getSeatStatus(): Promise<any> {
    return this.requestEnvelope<any>('/license/seats');
  }

  async provisionSeat(email: string): Promise<any> {
    return this.requestEnvelope<any>('/license/provision-seat', {
      method: 'POST',
      body: { email },
    });
  }

  async getLLMStatus(): Promise<LLMStatus> {
    return this.requestEnvelope<LLMStatus>('/llm/status');
  }

  // ── License ────────────────────────────────────────────────

  async getLicense(): Promise<LicenseStatus> {
    return this.requestEnvelope<LicenseStatus>('/license');
  }

  async activateLicense(key: string): Promise<LicenseStatus> {
    return this.requestEnvelope<LicenseStatus>('/license/activate', {
      method: 'POST',
      body: { key },
    });
  }

  async deactivateLicense(): Promise<LicenseStatus> {
    return this.requestEnvelope<LicenseStatus>('/license/deactivate', {
      method: 'POST',
      body: {},
    });
  }

  async setDevTierOverride(tier: string | null): Promise<LicenseStatus> {
    return this.requestEnvelope<LicenseStatus>('/license/dev-override', {
      method: 'POST',
      body: { tier: tier || '' },
    });
  }

  // ── Embedding ────────────────────────────────────────────

  async getEmbeddingStatus(): Promise<{ available: boolean; model: string; dim: number; downloaded: boolean }> {
    return this.requestEnvelope<{ available: boolean; model: string; dim: number; downloaded: boolean }>('/embedding/status');
  }

  async downloadEmbedding(): Promise<{ status: string }> {
    return this.requestEnvelope<{ status: string }>('/embedding/download', { method: 'POST' });
  }

  // ── Activity & Coverage ──────────────────────────────────

  async getProjectActivity(projectId: string, weeks = 12): Promise<{ days: any[]; totals: { embeddings: number; trace: number; builds: number } }> {
    return this.requestEnvelope<{ days: any[]; totals: { embeddings: number; trace: number; builds: number } }>(
      `/projects/${encodeURIComponent(projectId)}/activity`,
      { query: { weeks } }
    );
  }

  async getProjectCoverage(projectId: string): Promise<{ tree: any[] }> {
    return this.requestEnvelope<{ tree: any[] }>(`/projects/${encodeURIComponent(projectId)}/coverage`);
  }

  // ── LLM Proxy ─────────────────────────────────────────────

  async testLLMConnectivity(): Promise<{ ollama: { connected: boolean } }> {
    return this.requestEnvelope<{ ollama: { connected: boolean } }>('/llm/test', {
      method: 'POST',
    });
  }

  async testLLMEndpoint(provider: string, url: string, apiKey?: string): Promise<{ success: boolean; models?: string[] }> {
    return this.requestEnvelope<{ success: boolean; models?: string[] }>('/api/llm/proxy/test', {
      method: 'POST',
      body: { provider, url, api_key: apiKey },
    });
  }

  async fetchLLMModels(provider: string, url: string, apiKey?: string): Promise<{ models: string[] }> {
    return this.requestEnvelope<{ models: string[] }>('/api/llm/proxy/models', {
      method: 'POST',
      body: { provider, url, api_key: apiKey },
    });
  }

  async testLLMModel(provider: string, url: string, model: string, kind: string, apiKey?: string, slot?: string): Promise<{ success: boolean; message: string; model_status?: ModelReadinessStatus; warnings?: string[]; recommendations?: Record<string, any> }> {
    return this.requestEnvelope<{ success: boolean; message: string; model_status?: ModelReadinessStatus; warnings?: string[]; recommendations?: Record<string, any> }>('/api/llm/proxy/test-model', {
      method: 'POST',
      body: { provider, url, api_key: apiKey, model, kind, slot },
    });
  }

  async getModelStatus(provider: string, url: string, model: string, ensureReady = false, apiKey?: string): Promise<ModelStatusResult> {
    return this.requestEnvelope<ModelStatusResult>('/api/llm/model-status', {
      method: 'POST',
      body: { provider, url, model, api_key: apiKey, ensure_ready: ensureReady },
    });
  }

  // ── Global Config ──────────────────────────────────────────

  async getGlobalConfig(): Promise<GlobalConfig> {
    return this.requestEnvelope<GlobalConfig>('/global/config');
  }

  async updateGlobalConfig(config: GlobalConfig): Promise<GlobalConfig> {
    return this.requestEnvelope<GlobalConfig>('/global/config', {
      method: 'PUT',
      body: config,
    });
  }

  /**
   * Phase 119 Phase A 5b: variant of {@link updateGlobalConfig} that preserves
   * the envelope's `warnings` field.  The Phase A backend validator
   * (`_validate_endpoint_concurrency` in `api/routers/system.py`) attaches
   * non-blocking advisories to PUT /global/config — e.g. saving an Ollama Cloud
   * endpoint without a `plan_tier`.  The default `updateGlobalConfig` strips
   * these because `requestEnvelope` only returns `envelope.data`; this method
   * returns both so callers can surface the warnings via toasts/banners.
   */
  async updateGlobalConfigWithWarnings(
    config: GlobalConfig
  ): Promise<{ data: GlobalConfig; warnings: string[] }> {
    return this.requestEnvelopeWithWarnings<GlobalConfig>('/global/config', {
      method: 'PUT',
      body: config,
    });
  }

  // ── Architecture (Phase 71) ────────────────────────────────────────

  async getArchitectureGraph(projectId: string, layerPath?: string, showOrphans?: boolean): Promise<ArchGraphResponse> {
    const query: Record<string, string> = {};
    if (layerPath) query.layer_path = layerPath;
    if (showOrphans) (query as any).show_orphans = 'true';
    return this.requestEnvelope<ArchGraphResponse>(
      `/projects/${encodeURIComponent(projectId)}/architecture/graph`,
      { query },
    );
  }

  async getArchitectureSummary(projectId: string): Promise<ArchSummaryResponse> {
    return this.requestEnvelope<ArchSummaryResponse>(
      `/projects/${encodeURIComponent(projectId)}/architecture/summary`,
    );
  }

  async getArchitectureState(projectId: string): Promise<ArchState> {
    return this.requestEnvelope<ArchState>(
      `/projects/${encodeURIComponent(projectId)}/architecture/state`,
    );
  }

  async saveArchitectureState(projectId: string, state: ArchState): Promise<{ saved: boolean }> {
    return this.requestEnvelope<{ saved: boolean }>(
      `/projects/${encodeURIComponent(projectId)}/architecture/state`,
      { method: 'PUT', body: state },
    );
  }

  async listArchitectureNotes(projectId: string): Promise<ArchNote[]> {
    return this.requestEnvelope<ArchNote[]>(
      `/projects/${encodeURIComponent(projectId)}/architecture/notes`,
    );
  }

  async createArchitectureNote(projectId: string, note: ArchNoteCreate): Promise<ArchNote> {
    return this.requestEnvelope<ArchNote>(
      `/projects/${encodeURIComponent(projectId)}/architecture/notes`,
      { method: 'POST', body: note },
    );
  }

  async updateArchitectureNote(projectId: string, noteId: string, updates: ArchNoteUpdate): Promise<ArchNote> {
    return this.requestEnvelope<ArchNote>(
      `/projects/${encodeURIComponent(projectId)}/architecture/notes/${encodeURIComponent(noteId)}`,
      { method: 'PUT', body: updates },
    );
  }

  async deleteArchitectureNote(projectId: string, noteId: string): Promise<{ deleted: boolean }> {
    return this.requestEnvelope<{ deleted: boolean }>(
      `/projects/${encodeURIComponent(projectId)}/architecture/notes/${encodeURIComponent(noteId)}`,
      { method: 'DELETE' },
    );
  }

  // ── Architecture: ACRs (Phase 71B) ─────────────────────────────

  async listACRs(projectId: string): Promise<ACR[]> {
    return this.requestEnvelope<ACR[]>(
      `/projects/${encodeURIComponent(projectId)}/architecture/acrs`,
    );
  }

  async createACR(projectId: string, acr: ACRCreate): Promise<ACR> {
    return this.requestEnvelope<ACR>(
      `/projects/${encodeURIComponent(projectId)}/architecture/acrs`,
      { method: 'POST', body: acr },
    );
  }

  async approveACR(projectId: string, acrId: string): Promise<ACR> {
    return this.requestEnvelope<ACR>(
      `/projects/${encodeURIComponent(projectId)}/architecture/acrs/${encodeURIComponent(acrId)}/approve`,
      { method: 'PUT' },
    );
  }

  async rejectACR(projectId: string, acrId: string): Promise<ACR> {
    return this.requestEnvelope<ACR>(
      `/projects/${encodeURIComponent(projectId)}/architecture/acrs/${encodeURIComponent(acrId)}/reject`,
      { method: 'PUT' },
    );
  }

  // ── Architecture: Issue Linking (Phase 71B) ────────────────────

  async listIssueLinks(projectId: string): Promise<LinkedIssue[]> {
    return this.requestEnvelope<LinkedIssue[]>(
      `/projects/${encodeURIComponent(projectId)}/architecture/issue-links`,
    );
  }

  async linkIssue(projectId: string, nodeId: string, body: LinkIssueRequest): Promise<{ linked: boolean }> {
    return this.requestEnvelope<{ linked: boolean }>(
      `/projects/${encodeURIComponent(projectId)}/architecture/nodes/${encodeURIComponent(nodeId)}/link-issue`,
      { method: 'POST', body },
    );
  }

  async unlinkIssue(projectId: string, nodeId: string, issueId: string): Promise<{ unlinked: boolean }> {
    return this.requestEnvelope<{ unlinked: boolean }>(
      `/projects/${encodeURIComponent(projectId)}/architecture/nodes/${encodeURIComponent(nodeId)}/link-issue/${encodeURIComponent(issueId)}`,
      { method: 'DELETE' },
    );
  }

  // ── Architecture: Briefing (Phase 71B) ─────────────────────────

  async generateBriefing(projectId: string, nodeId: string, scope: 'module' | 'file' = 'module'): Promise<{ briefing: string }> {
    return this.requestEnvelope<{ briefing: string }>(
      `/projects/${encodeURIComponent(projectId)}/architecture/briefing`,
      { method: 'POST', body: { node_id: nodeId, scope } },
    );
  }

  // ── Named Scopes (Phase 120) ───────────────────────────────────

  async listScopes(projectId: string): Promise<ScopesListResponse> {
    return this.requestEnvelope<ScopesListResponse>(
      `/projects/${encodeURIComponent(projectId)}/scopes`,
    );
  }

  async getScope(projectId: string, scopeId: string): Promise<ScopeRecord> {
    return this.requestEnvelope<ScopeRecord>(
      `/projects/${encodeURIComponent(projectId)}/scopes/${encodeURIComponent(scopeId)}`,
    );
  }

  async createScope(
    projectId: string,
    body: { display_name: string; paths?: string[]; assigned_to_role?: string | null },
  ): Promise<ScopeRecord> {
    return this.requestEnvelope<ScopeRecord>(
      `/projects/${encodeURIComponent(projectId)}/scopes`,
      { method: 'POST', body },
    );
  }

  async updateScope(
    projectId: string,
    scopeId: string,
    body: { display_name?: string; assigned_to_role?: string | null },
  ): Promise<ScopeRecord> {
    return this.requestEnvelope<ScopeRecord>(
      `/projects/${encodeURIComponent(projectId)}/scopes/${encodeURIComponent(scopeId)}`,
      { method: 'PUT', body },
    );
  }

  async deleteScope(projectId: string, scopeId: string): Promise<void> {
    await this.requestEnvelope<{ deleted: boolean }>(
      `/projects/${encodeURIComponent(projectId)}/scopes/${encodeURIComponent(scopeId)}`,
      { method: 'DELETE' },
    );
  }

  async addPathsToScope(projectId: string, scopeId: string, paths: string[]): Promise<ScopeRecord> {
    return this.requestEnvelope<ScopeRecord>(
      `/projects/${encodeURIComponent(projectId)}/scopes/${encodeURIComponent(scopeId)}/add`,
      { method: 'POST', body: { paths } },
    );
  }

  async removePathsFromScope(projectId: string, scopeId: string, paths: string[]): Promise<ScopeRecord> {
    return this.requestEnvelope<ScopeRecord>(
      `/projects/${encodeURIComponent(projectId)}/scopes/${encodeURIComponent(scopeId)}/remove`,
      { method: 'POST', body: { paths } },
    );
  }

  /**
   * Phase 119 Phase A 5b: variant of {@link requestEnvelope} that returns the
   * envelope's `data` AND its optional `warnings` array.  Default
   * `requestEnvelope` discards warnings; callers that need them (currently
   * just `updateGlobalConfigWithWarnings`) use this helper.
   */
  private async requestEnvelopeWithWarnings<T>(
    path: string,
    opts?: { method?: string; query?: Record<string, string | number | boolean | undefined>; body?: unknown; timeoutMs?: number; signal?: AbortSignal }
  ): Promise<{ data: T; warnings: string[] }> {
    const envelope = await this.fetchEnvelope<T>(path, opts);
    const warnings = Array.isArray(envelope.warnings) ? envelope.warnings : [];
    return { data: envelope.data as T, warnings };
  }

  private async requestEnvelope<T>(
    path: string,
    opts?: { method?: string; query?: Record<string, string | number | boolean | undefined>; body?: unknown; timeoutMs?: number; signal?: AbortSignal }
  ): Promise<T> {
    const envelope = await this.fetchEnvelope<T>(path, opts);
    if (envelope.data === null || envelope.data === undefined) {
      throw new ApiClientError('Envelope success=true but data was null', {
        url: path,
      });
    }
    return envelope.data;
  }

  /**
   * Phase 119 Phase A 5b: shared transport that returns the validated envelope
   * (data + warnings).  {@link requestEnvelope} unwraps `data`;
   * {@link requestEnvelopeWithWarnings} also exposes `warnings`.
   */
  private async fetchEnvelope<T>(
    path: string,
    opts?: { method?: string; query?: Record<string, string | number | boolean | undefined>; body?: unknown; timeoutMs?: number; signal?: AbortSignal }
  ): Promise<ApiEnvelope<T>> {
    const baseUrl = this.baseUrl.endsWith('/') ? this.baseUrl : `${this.baseUrl}/`;
    const relativePath = path.startsWith('/') ? path.slice(1) : path;
    const url = new URL(relativePath, baseUrl);

    if (opts?.query) {
      for (const [k, v] of Object.entries(opts.query)) {
        if (v === undefined) continue;
        url.searchParams.set(k, String(v));
      }
    }

    const headers: Record<string, string> = {
      Accept: 'application/json',
      'Cache-Control': 'no-store, no-cache, must-revalidate',
      'Pragma': 'no-cache',
    };

    if (opts?.body !== undefined) {
      headers['Content-Type'] = 'application/json';
    }

    if (this.apiKey) {
      headers.Authorization = `Bearer ${this.apiKey}`;
    }

    console.log(`[ApiClient] Requesting: ${url.toString()}`, {
      method: opts?.method ?? 'GET',
      headers,
      body: opts?.body
    });

    // Phase 60D: Increased from 8s to 30s.  During pipeline activity,
    // endpoints like /trace/coverage and /status do filesystem scans
    // that take >8s, causing the dashboard to show "no data" state.
    const timeoutMs = opts?.timeoutMs ?? 30_000
    const timeoutController = new AbortController()
    const timeoutId = setTimeout(() => timeoutController.abort(), timeoutMs)
    const signals = [timeoutController.signal]
    if (opts?.signal) signals.push(opts.signal)
    // AbortSignal.any() is available in all modern browsers and Node 20+
    const combinedSignal = typeof AbortSignal.any === 'function'
      ? AbortSignal.any(signals)
      : timeoutController.signal

    let res: Response;
    try {
      res = await this.fetchImpl(url.toString(), {
        method: opts?.method ?? 'GET',
        headers,
        body: opts?.body !== undefined ? JSON.stringify(opts.body) : undefined,
        signal: combinedSignal,
      });
    } catch (err) {
      clearTimeout(timeoutId)
      if (timeoutController.signal.aborted) {
        throw new ApiClientError(`Request timed out after ${timeoutMs}ms`, { url: url.toString(), aborted: true });
      }
      if (opts?.signal?.aborted) {
        throw new ApiClientError('Request aborted', { url: url.toString(), aborted: true });
      }
      console.error('[ApiClient] Network Error Details:', {
        url: url.toString(),
        error: err,
        message: err instanceof Error ? err.message : String(err),
        stack: err instanceof Error ? err.stack : undefined
      });
      throw new ApiClientError('Network error contacting SourcePrep daemon', { url: url.toString() });
    }
    clearTimeout(timeoutId)

    let json: unknown;
    try {
      json = await res.json();
    } catch {
      console.error(`[ApiClient] Invalid JSON from ${url.toString()}:`, res.status);
      throw new ApiClientError('Invalid JSON response from SourcePrep daemon', {
        status: res.status,
        url: url.toString(),
      });
    }

    console.log(`[ApiClient] Response from ${url.toString()}:`, json);

    const envelope = json as ApiEnvelope<T>;
    if (typeof envelope !== 'object' || envelope === null || typeof envelope.success !== 'boolean') {
      throw new ApiClientError(`Unexpected response shape from SourcePrep daemon: ${url.pathname} (HTTP ${res.status})`, {
        status: res.status,
        url: url.toString(),
      });
    }

    if (!envelope.success) {
      const message = envelope.error?.message ?? 'Request failed';
      throw new ApiClientError(message, {
        status: res.status,
        code: envelope.error?.code,
        apiError: envelope.error ?? undefined,
        url: url.toString(),
      });
    }

    return envelope;
  }

  // ── LLM Slot Connectivity ─────────────────────────────────

  async getLLMSlotsStatus(): Promise<LLMSlotsStatus> {
    return this.requestEnvelope<LLMSlotsStatus>('/llm/slots/status');
  }

  async switchAssignmentMode(mode: AssignmentMode, blocks?: LLMAssignmentBlock[]): Promise<{ success: boolean; old_mode: string; new_mode: string; unloaded_models: string[]; kept_models: string[] }> {
    return this.requestEnvelope('/api/llm/mode-switch', {
      method: 'POST',
      body: { mode, assignment_blocks: blocks ?? null },
    });
  }

  // ── Augmentation & Deep Analysis ──────────────────────────

  async getAugmentStatus(projectId: string): Promise<AugmentationStatus> {
    return this.requestEnvelope<AugmentationStatus>(`/projects/${projectId}/augment/status`);
  }

  async runAugmentation(projectId: string, maxItems?: number): Promise<{ started: boolean; task_id: string }> {
    return this.requestEnvelope<{ started: boolean; task_id: string }>(`/projects/${projectId}/augment/run`, {
      method: 'POST',
      body: maxItems != null ? { max_items: maxItems } : {},
    });
  }

  async getDeepAnalysisStatus(projectId: string): Promise<DeepAnalysisRunStatus> {
    return this.requestEnvelope<DeepAnalysisRunStatus>(`/projects/${projectId}/deep-analysis/status`);
  }

  async runDeepAnalysis(projectId: string, opts?: { max_items?: number; max_tokens?: number; max_minutes?: number }): Promise<{ started: boolean; task_id: string }> {
    return this.requestEnvelope<{ started: boolean; task_id: string }>(`/projects/${projectId}/deep-analysis/run`, {
      method: 'POST',
      body: opts ?? {},
    });
  }

  async cancelDeepAnalysis(projectId: string): Promise<{ cancelled: boolean }> {
    return this.requestEnvelope<{ cancelled: boolean }>(`/projects/${projectId}/deep-analysis/cancel`, {
      method: 'POST',
      body: {},
    });
  }

  // ── Graph Destruction ─────────────────────────────────────
  // destroyGraph() removed — use destroyIndex() for a full clean wipe.

  async destroyIndex(projectId: string, opts: { force?: boolean } = {}): Promise<{ deleted: string[]; errors: string[] }> {
    const qs = opts.force ? '?force=true' : '';
    return this.requestEnvelope<{ deleted: string[]; errors: string[] }>(`/projects/${projectId}/index/destroy${qs}`, {
      method: 'DELETE',
    });
  }

  async destroyEnrichmentFull(projectId: string): Promise<{ deleted: string[]; errors: string[] }> {
    return this.requestEnvelope<{ deleted: string[]; errors: string[] }>(`/projects/${projectId}/enrichment/full-reset`, {
      method: 'DELETE',
    });
  }

  async destroyFinalizeFull(projectId: string): Promise<{ deleted: string[]; errors: string[] }> {
    return this.requestEnvelope<{ deleted: string[]; errors: string[] }>(`/projects/${projectId}/finalize/full-reset`, {
      method: 'DELETE',
    });
  }

  async destroyCodeIndex(
    projectId: string,
    opts: { force?: boolean } = {},
  ): Promise<{ deleted: string[]; errors: string[]; backup?: string }> {
    const qs = opts.force ? '?force=true' : '';
    return this.requestEnvelope<{ deleted: string[]; errors: string[]; backup?: string }>(
      `/projects/${projectId}/code-index/destroy${qs}`,
      { method: 'DELETE' },
    );
  }

  async destroyAtlas(projectId: string): Promise<{ deleted: string[]; errors: string[] }> {
    return this.requestEnvelope<{ deleted: string[]; errors: string[] }>(`/projects/${projectId}/atlas/destroy`, {
      method: 'DELETE',
    });
  }

  async destroyGroupReasoning(projectId: string): Promise<{ deleted: string[]; errors: string[] }> {
    return this.requestEnvelope<{ deleted: string[]; errors: string[] }>(`/projects/${projectId}/group-reasoning/destroy`, {
      method: 'DELETE',
    });
  }

  async destroyDeepEnrichment(projectId: string): Promise<{ deleted: string[]; errors: string[] }> {
    return this.requestEnvelope<{ deleted: string[]; errors: string[] }>(`/projects/${projectId}/deep-enrichment/destroy`, {
      method: 'DELETE',
    });
  }

  // ── Epistemic Enrichment ────────────────────────────────────

  async getEpistemicStatus(projectId: string): Promise<EpistemicStatus> {
    return this.requestEnvelope<EpistemicStatus>(`/projects/${projectId}/epistemic/status`);
  }

  async runEpistemic(projectId: string, maxItems?: number): Promise<{ started: boolean; task_id: string }> {
    return this.requestEnvelope<{ started: boolean; task_id: string }>(`/projects/${projectId}/epistemic/run`, {
      method: 'POST',
      body: maxItems != null ? { max_items: maxItems } : {},
    });
  }

  // ── Module Synthesis ────────────────────────────────────────

  async getModuleStatus(projectId: string): Promise<ModuleStatus> {
    return this.requestEnvelope<ModuleStatus>(`/projects/${projectId}/modules/status`);
  }

  async runModuleSynthesis(projectId: string): Promise<{ started: boolean; task_id: string }> {
    return this.requestEnvelope<{ started: boolean; task_id: string }>(`/projects/${projectId}/modules/run`, {
      method: 'POST',
      body: {},
    });
  }

  // ── Deepening Loop ─────────────────────────────────────────

  async getDeepeningStatus(projectId: string): Promise<DeepeningStatus> {
    return this.requestEnvelope<DeepeningStatus>(`/projects/${projectId}/deepening/status`);
  }

  async runDeepening(projectId: string, opts?: { max_iterations?: number; batch_size?: number }): Promise<{ started: boolean; task_id: string }> {
    return this.requestEnvelope<{ started: boolean; task_id: string }>(`/projects/${projectId}/deepening/run`, {
      method: 'POST',
      body: opts ?? {},
    });
  }

  // ── Knowledge Embedding ─────────────────────────────────────

  async getKnowledgeStatus(projectId: string): Promise<KnowledgeEmbeddingStatus> {
    return this.requestEnvelope<KnowledgeEmbeddingStatus>(`/projects/${projectId}/knowledge/status`);
  }

  async runKnowledgeBuild(projectId: string): Promise<{ started: boolean; building: boolean }> {
    return this.requestEnvelope<{ started: boolean; building: boolean }>(`/projects/${projectId}/knowledge/build`, {
      method: 'POST',
    });
  }

  // ── Unified Graph Engine ────────────────────────────────────

  async getGraphEngineStatus(projectId: string): Promise<GraphEngineStatus> {
    return this.requestEnvelope<GraphEngineStatus>(`/projects/${projectId}/engine/status`);
  }

  // ── Pipeline Orchestrator (Phase 24 SM-6) ───────────────────

  async runPipelineFast(
    projectId: string,
    opts: { force_from_start?: boolean } = {},
  ): Promise<{ started: boolean; group: string; force_from_start?: boolean }> {
    return this.requestEnvelope<{ started: boolean; group: string; force_from_start?: boolean }>(
      `/projects/${projectId}/pipeline/fast`,
      {
        method: 'POST',
        body: opts.force_from_start ? { force_from_start: true } : undefined,
      },
    );
  }

  async runPipelineDeep(
    projectId: string,
    opts: { force_from_start?: boolean } = {},
  ): Promise<{ started: boolean; group: string; force_from_start?: boolean }> {
    return this.requestEnvelope<{ started: boolean; group: string; force_from_start?: boolean }>(
      `/projects/${projectId}/pipeline/deep`,
      {
        method: 'POST',
        body: opts.force_from_start ? { force_from_start: true } : undefined,
      },
    );
  }

  async runPipelineFinalize(
    projectId: string,
    opts: { force?: boolean } = {},
  ): Promise<{ started: boolean; group: string }> {
    const qs = opts.force ? '?force=true' : '';
    return this.requestEnvelope<{ started: boolean; group: string }>(
      `/projects/${projectId}/pipeline/finalize${qs}`,
      { method: 'POST' },
    );
  }

  async runPipelineAll(projectId: string): Promise<{ started: boolean; group: string }> {
    return this.requestEnvelope<{ started: boolean; group: string }>(`/projects/${projectId}/pipeline/all`, {
      method: 'POST',
    });
  }

  async rebuildPipeline(projectId: string): Promise<{ started: boolean; group: string; mode: string }> {
    return this.requestEnvelope<{ started: boolean; group: string; mode: string }>(`/projects/${projectId}/pipeline/rebuild`, {
      method: 'POST',
    });
  }

  async rebuildPipelineStop(
    projectId: string,
  ): Promise<{ stopped: boolean; was_active: boolean; cancelled: boolean }> {
    return this.requestEnvelope<{ stopped: boolean; was_active: boolean; cancelled: boolean }>(
      `/projects/${projectId}/pipeline/rebuild/stop`,
      { method: 'POST' },
    );
  }

  async rebuildRollbackPreview(projectId: string) {
    return this.requestEnvelope<RebuildRollbackPreview>(
      `/projects/${encodeURIComponent(projectId)}/pipeline/rebuild/stop`,
      { method: 'POST', body: { preview: true } },
    );
  }

  async confirmRebuildRollback(projectId: string, attemptId: string) {
    return this.requestEnvelope<{ stopped: boolean; rollback: RebuildRollbackResult }>(
      `/projects/${encodeURIComponent(projectId)}/pipeline/rebuild/stop`,
      { method: 'POST', body: { confirm_attempt_id: attemptId } },
    );
  }

  async discardRebuildAttempt(projectId: string, attemptId: string) {
    return this.requestEnvelope<RebuildDiscardResult>(
      `/projects/${encodeURIComponent(projectId)}/pipeline/rebuild/stop`,
      { method: 'POST', body: { discard_attempt_id: attemptId } },
    );
  }

  async getLastRebuildDuration(
    projectId: string,
  ): Promise<{ sync: number | null; enrichment: number | null; all: number | null }> {
    return this.requestEnvelope<{ sync: number | null; enrichment: number | null; all: number | null }>(
      `/projects/${projectId}/pipeline/last-rebuild-duration`,
    );
  }

  async getPipelineStatus(projectId: string): Promise<PipelineStatus> {
    return this.requestEnvelope<PipelineStatus>(`/projects/${projectId}/pipeline/status`);
  }

  async cancelPipeline(projectId: string, group: string): Promise<{ cancelled: boolean; group: string }> {
    return this.requestEnvelope<{ cancelled: boolean; group: string }>(`/projects/${projectId}/pipeline/cancel`, {
      method: 'POST',
      body: { group },
    });
  }

  async pausePipeline(projectId: string, group: string): Promise<PipelinePauseResult> {
    return this.requestEnvelope<PipelinePauseResult>(`/projects/${projectId}/pipeline/pause`, {
      method: 'POST',
      body: { group },
    });
  }

  async resumePipeline(projectId: string, group: string): Promise<PipelineResumeResult> {
    return this.requestEnvelope<PipelineResumeResult>(`/projects/${projectId}/pipeline/resume`, {
      method: 'POST',
      body: { group },
    });
  }

  async swapPipelineModel(projectId: string, group: string): Promise<{ swapped: boolean; paused_at_stage: string; resumed: boolean }> {
    return this.requestEnvelope<{ swapped: boolean; paused_at_stage: string; resumed: boolean }>(`/projects/${projectId}/pipeline/swap-model`, {
      method: 'POST',
      body: { group },
    });
  }

  async getPipelineBudget(projectId: string): Promise<{ tokens_used: number; max_tokens: number; window_minutes: number; remaining: number; window_resets_in: number }> {
    return this.requestEnvelope<{ tokens_used: number; max_tokens: number; window_minutes: number; remaining: number; window_resets_in: number }>(`/projects/${projectId}/pipeline/budget`);
  }

  async getTokenUsage(projectId: string, since?: number): Promise<{ usage: Record<string, import('../types').TaskTokenUsage> }> {
    return this.requestEnvelope<{ usage: Record<string, import('../types').TaskTokenUsage> }>(
      `/projects/${projectId}/token-usage`,
      { query: since !== undefined ? { since } : undefined }
    );
  }

  // ── Pipeline Crash Protection (Phase 25) ───────────────────────

  async getCrashedRuns(projectId?: string): Promise<{ crashed_runs: CrashedPipelineRun[]; count: number }> {
    const query = projectId ? `?project_id=${projectId}` : '';
    return this.requestEnvelope<{ crashed_runs: CrashedPipelineRun[]; count: number }>(`/pipeline/crashed${query}`);
  }

  async resumeCrashedRun(runId: string): Promise<{ resumed: boolean; run_id: string }> {
    return this.requestEnvelope<{ resumed: boolean; run_id: string }>('/pipeline/resume', {
      method: 'POST',
      body: { run_id: runId },
    });
  }

  async discardCrashedRun(runId: string): Promise<{ discarded: boolean; run_id: string }> {
    return this.requestEnvelope<{ discarded: boolean; run_id: string }>('/pipeline/discard', {
      method: 'POST',
      body: { run_id: runId },
    });
  }

  // ── Pipeline Provenance (Phase 49) ─────────────────────────────

  async getPipelineProvenance(projectId: string): Promise<import('../types').PipelineProvenance> {
    return this.requestEnvelope<import('../types').PipelineProvenance>(`/projects/${encodeURIComponent(projectId)}/pipeline/provenance`);
  }

  // ── Codebase Atlas (Phase 29) ──────────────────────────────────

  async getAtlas(projectId: string, role?: string): Promise<import('../types').AtlasStatus> {
    const pid = encodeURIComponent(projectId);
    const qs = role ? `?role=${encodeURIComponent(role)}` : '';
    return this.requestEnvelope<import('../types').AtlasStatus>(`/projects/${pid}/atlas${qs}`);
  }

  async runPipelineStage(
    projectId: string,
    stageId: string,
    opts: { force?: boolean } = {},
  ): Promise<{ started: boolean; group: string }> {
    const pid = encodeURIComponent(projectId);
    const sid = encodeURIComponent(stageId);
    const qs = opts.force ? '?force=true' : '';
    return this.requestEnvelope(
      `/projects/${pid}/pipeline/stages/${sid}/run${qs}`,
      { method: 'POST' },
    );
  }

  // ── Built-in Roles ─────────────────────────────────

  async listBuiltinRoles(): Promise<{ roles: import('../types').RoleVectorPayload[]; count: number }> {
    return this.requestEnvelope('/roles');
  }

  // ── Role Overrides ─────────────────────────────────

  async listRoleOverrides(
    projectId: string,
  ): Promise<{ overrides: import('../types').RoleOverride[]; count: number }> {
    return this.requestEnvelope(
      `/projects/${encodeURIComponent(projectId)}/role-overrides`,
    );
  }

  async getRoleOverride(
    projectId: string,
    roleId: string,
  ): Promise<{ override: import('../types').RoleOverride | null }> {
    return this.requestEnvelope(
      `/projects/${encodeURIComponent(projectId)}/role-overrides/${encodeURIComponent(roleId)}`,
    );
  }

  async putRoleOverride(
    projectId: string,
    roleId: string,
    body: { max_chars?: number | null },
  ): Promise<{ override: import('../types').RoleOverride }> {
    return this.requestEnvelope(
      `/projects/${encodeURIComponent(projectId)}/role-overrides/${encodeURIComponent(roleId)}`,
      { method: 'PUT', body },
    );
  }

  async deleteRoleOverride(
    projectId: string,
    roleId: string,
  ): Promise<{ deleted: boolean }> {
    return this.requestEnvelope(
      `/projects/${encodeURIComponent(projectId)}/role-overrides/${encodeURIComponent(roleId)}`,
      { method: 'DELETE' },
    );
  }

  async pinConceptToRole(
    projectId: string,
    roleId: string,
    conceptId: string,
  ): Promise<{ pinned_concept_ids: string[] }> {
    return this.requestEnvelope(
      `/projects/${encodeURIComponent(projectId)}/role-overrides/${encodeURIComponent(roleId)}/pin`,
      { method: 'POST', body: { concept_id: conceptId } },
    );
  }

  async unpinConceptFromRole(
    projectId: string,
    roleId: string,
    conceptId: string,
  ): Promise<{ pinned_concept_ids: string[] }> {
    return this.requestEnvelope(
      `/projects/${encodeURIComponent(projectId)}/role-overrides/${encodeURIComponent(roleId)}/pin/${encodeURIComponent(conceptId)}`,
      { method: 'DELETE' },
    );
  }

  async getRolesPinningConcept(
    projectId: string,
    conceptId: string,
  ): Promise<{ role_ids: string[]; count: number }> {
    return this.requestEnvelope(
      `/projects/${encodeURIComponent(projectId)}/concepts/${encodeURIComponent(conceptId)}/pinned-roles`,
    );
  }

  // ── Settings Store (Phase 24) ─────────────────────────────────

  async getSettings(): Promise<Record<string, any>> {
    return this.requestEnvelope<Record<string, any>>('/settings');
  }

  async getSetting(key: string): Promise<{ key: string; value: any }> {
    return this.requestEnvelope<{ key: string; value: any }>(`/settings/${key}`);
  }

  async setSetting(key: string, value: any): Promise<{ key: string; value: any }> {
    return this.requestEnvelope<{ key: string; value: any }>(`/settings/${key}`, {
      method: 'PUT',
      body: { value },
    });
  }

  async deleteSetting(key: string): Promise<{ key: string; deleted: boolean }> {
    return this.requestEnvelope<{ key: string; deleted: boolean }>(`/settings/${key}`, {
      method: 'DELETE',
    });
  }

  async getPipelineConfig(): Promise<any> {
    return this.requestEnvelope<any>('/settings/pipeline-config');
  }

  async updatePipelineConfig(config: {
    fast_sync_auto?: boolean;
    deep_enrichment_mode?: string;
    schedule_frequency?: string;
    schedule_day_of_week?: number;
    schedule_hour?: number;
    schedule_threshold_enabled?: boolean;
    schedule_time_enabled?: boolean;
    threshold_percent?: number;
    budget_enabled?: boolean;
    budget_max_tokens?: number;
    budget_max_minutes?: number;
    budget_max_items?: number;
    priority?: string;
    llm_concurrency?: number;
    llm_concurrency_fast?: number;
    llm_concurrency_code?: number;
    llm_concurrency_deep?: number;
  }): Promise<any> {
    return this.requestEnvelope<any>('/settings/pipeline-config', {
      method: 'POST',
      body: config,
    });
  }

  async getProjectSettings(projectId: string): Promise<Record<string, any>> {
    return this.requestEnvelope<Record<string, any>>(`/projects/${projectId}/settings`);
  }

  async setProjectSetting(projectId: string, key: string, value: any): Promise<{ key: string; value: any }> {
    return this.requestEnvelope<{ key: string; value: any }>(`/projects/${projectId}/settings/${key}`, {
      method: 'PUT',
      body: { value },
    });
  }

  // ── Advanced Config ────────────────────────────────────────────

  async getAdvancedConfig(): Promise<import('../types').AdvancedConfig> {
    return this.requestEnvelope<import('../types').AdvancedConfig>('/settings/advanced-config');
  }

  async updateAdvancedConfig(config: Partial<import('../types').AdvancedConfig>): Promise<import('../types').AdvancedConfig> {
    return this.requestEnvelope<import('../types').AdvancedConfig>('/settings/advanced-config', {
      method: 'POST',
      body: config,
    });
  }

  // ── Scope Orchestrator (Phase 24 SM-8) ────────────────────────

  async getScopeStatus(projectId: string): Promise<any> {
    return this.requestEnvelope<any>(`/projects/${projectId}/scope/status`);
  }

  async addScopeFiles(projectId: string, paths: string[]): Promise<any> {
    return this.requestEnvelope<any>(`/projects/${projectId}/scope/add`, {
      method: 'POST',
      body: { paths },
    });
  }

  async removeScopeFiles(projectId: string, paths: string[]): Promise<any> {
    return this.requestEnvelope<any>(`/projects/${projectId}/scope/remove`, {
      method: 'POST',
      body: { paths },
    });
  }

  async triggerScopeRebuild(projectId: string): Promise<any> {
    return this.requestEnvelope<any>(`/projects/${projectId}/scope/rebuild`, {
      method: 'POST',
    });
  }

  // AutoAudit (triggerAudit removed; audit runs
  // route through POST /pipeline/stages/audit/run via runPipelineStage)

  async getAuditStatus(projectId: string): Promise<import('../types').AuditStatus> {
    return this.requestEnvelope<import('../types').AuditStatus>(`/projects/${projectId}/audit/status`);
  }

  async getAuditFindings(projectId: string, opts?: { severity?: string; category?: string; limit?: number }): Promise<{ finding_count: number; total_finding_count: number; severity_counts: Record<string, number>; findings: import('../types').AuditFinding[] }> {
    const params = new URLSearchParams();
    if (opts?.severity) params.set('severity', opts.severity);
    if (opts?.category) params.set('category', opts.category);
    if (opts?.limit) params.set('limit', String(opts.limit));
    const qs = params.toString();
    return this.requestEnvelope(`/projects/${projectId}/audit/findings${qs ? `?${qs}` : ''}`);
  }

  async getAuditReports(projectId: string): Promise<{ reports: import('../types').AuditReport[] }> {
    return this.requestEnvelope(`/projects/${projectId}/audit/reports`);
  }

  async getAuditReport(projectId: string, reportName: string): Promise<{ name: string; content: string; size_bytes: number }> {
    return this.requestEnvelope(`/projects/${projectId}/audit/report/${encodeURIComponent(reportName)}`);
  }

  // ── Spaghetti Finder (Phase 52) ──────────────────────────────

  async getSpaghettiScores(projectId: string, opts?: { tab?: string; limit?: number; refresh?: boolean }): Promise<import('../types').SpaghettiResult> {
    const params = new URLSearchParams();
    if (opts?.tab) params.set('tab', opts.tab);
    if (opts?.limit) params.set('limit', String(opts.limit));
    if (opts?.refresh) params.set('refresh', 'true');
    const qs = params.toString();
    return this.requestEnvelope(`/projects/${projectId}/audit/spaghetti${qs ? `?${qs}` : ''}`);
  }

  // ── Compute Nodes (Phase 45D) ─────────────────────────────────

  async getComputeNodes(): Promise<{ nodes: import('../types').ComputeNode[]; count: number }> {
    return this.requestEnvelope<{ nodes: import('../types').ComputeNode[]; count: number }>('/compute/nodes');
  }

  async createComputeNode(node: Omit<import('../types').ComputeNode, 'id'>): Promise<import('../types').ComputeNode> {
    return this.requestEnvelope<import('../types').ComputeNode>('/compute/nodes', {
      method: 'POST',
      body: node,
    });
  }

  async updateComputeNode(nodeId: string, updates: Partial<import('../types').ComputeNode>): Promise<import('../types').ComputeNode> {
    return this.requestEnvelope<import('../types').ComputeNode>(`/compute/nodes/${encodeURIComponent(nodeId)}`, {
      method: 'PUT',
      body: updates,
    });
  }

  async deleteComputeNode(nodeId: string): Promise<{ deleted: string }> {
    return this.requestEnvelope<{ deleted: string }>(`/compute/nodes/${encodeURIComponent(nodeId)}`, {
      method: 'DELETE',
    });
  }

  async getComputeNodeStatus(nodeId: string): Promise<import('../types').SchedulerNodeStatus & { node_id: string; name: string }> {
    return this.requestEnvelope(`/compute/nodes/${encodeURIComponent(nodeId)}/status`);
  }

  async getSchedulerStatus(): Promise<import('../types').SchedulerStatus> {
    return this.requestEnvelope<import('../types').SchedulerStatus>('/compute/scheduler');
  }

  async getAdminPolicy(): Promise<import('../types').AdminPolicy> {
    return this.requestEnvelope<import('../types').AdminPolicy>('/settings/admin-policy');
  }

  async getBatchEstimate(): Promise<any> {
    return this.requestEnvelope<any>('/settings/batch-estimate');
  }

  async validateLicense(): Promise<any> {
    return this.requestEnvelope<any>('/license/validate', { method: 'POST' });
  }

  // ── Admin Security (EA-I) ──────────────────────────────────

  async getSecurityHealth(): Promise<import('../components/enterprise/EnterpriseAdminPanel').SecurityHealthResult> {
    return this.requestEnvelope<import('../components/enterprise/EnterpriseAdminPanel').SecurityHealthResult>('/admin/security-health');
  }

  async getSecurityEvents(limit: number = 50): Promise<Array<{ timestamp: number; event_type: string; severity: string; message: string }>> {
    const data = await this.requestEnvelope<{ events: any[]; count: number }>('/admin/audit-log', {
      method: 'POST',
      body: { severity: null, event_type: null, limit },
    });
    return (data.events || []).map((e: any) => ({
      timestamp: e.timestamp,
      event_type: e.event_type,
      severity: e.severity,
      message: e.message || e.event_type,
    }));
  }

  async exportSecurityReport(): Promise<any> {
    return this.requestEnvelope<any>('/admin/security-report');
  }

  async exportAuditLog(format: 'json' | 'csv' = 'json'): Promise<any> {
    return this.requestEnvelope<any>(`/admin/audit-log/export?format=${format}`);
  }

  // ── Goalposts (Phase 57) ──────────────────────────────────────

  async getGoalposts(projectId: string): Promise<import('../types').GoalpostsResponse> {
    return this.requestEnvelope<import('../types').GoalpostsResponse>(`/projects/${projectId}/goalposts`);
  }

  async triggerGoalpostsGenerate(projectId: string): Promise<{ status: string; message: string }> {
    return this.requestEnvelope<{ status: string; message: string }>(`/projects/${projectId}/goalposts/generate`, {
      method: 'POST',
    });
  }

  async updateGoalpostsIntent(projectId: string, intent: string): Promise<{ product_intent: string }> {
    return this.requestEnvelope<{ product_intent: string }>(`/projects/${projectId}/goalposts/intent`, {
      method: 'PUT',
      body: { product_intent: intent },
    });
  }

  async updateGoalpostProposal(projectId: string, proposalId: string, state: 'approved' | 'dismissed'): Promise<{ id: string; state: string }> {
    return this.requestEnvelope<{ id: string; state: string }>(`/projects/${projectId}/goalposts/proposals/${encodeURIComponent(proposalId)}`, {
      method: 'PATCH',
      body: { state },
    });
  }

  async answerGoalpostQuestion(projectId: string, questionId: string, answer: string): Promise<{ id: string; answered: boolean }> {
    return this.requestEnvelope<{ id: string; answered: boolean }>(`/projects/${projectId}/goalposts/questions/${encodeURIComponent(questionId)}/answer`, {
      method: 'POST',
      body: { answer },
    });
  }

  // ── Roadmap (Phase 59) ──────────────────────────────────────────

  async getRoadmap(projectId: string): Promise<import('../types').RoadmapResponse> {
    return this.requestEnvelope<import('../types').RoadmapResponse>(`/projects/${projectId}/roadmap`);
  }

  async createRoadmapNode(projectId: string, node: { title: string; description?: string; tier?: string; category?: string; priority?: string }): Promise<{ id: string; tier: string; position: number }> {
    return this.requestEnvelope<{ id: string; tier: string; position: number }>(`/projects/${projectId}/roadmap/nodes`, {
      method: 'POST',
      body: node,
    });
  }

  async updateRoadmapNode(projectId: string, nodeId: string, updates: Partial<import('../types').RoadmapNode>): Promise<{ id: string; tier: string; state: string }> {
    return this.requestEnvelope<{ id: string; tier: string; state: string }>(`/projects/${projectId}/roadmap/nodes/${encodeURIComponent(nodeId)}`, {
      method: 'PATCH',
      body: updates,
    });
  }

  async deleteRoadmapNode(projectId: string, nodeId: string): Promise<{ deleted: string }> {
    return this.requestEnvelope<{ deleted: string }>(`/projects/${projectId}/roadmap/nodes/${encodeURIComponent(nodeId)}`, {
      method: 'DELETE',
    });
  }

  async generateRoadmapProposals(projectId: string): Promise<{ status: string; message: string }> {
    return this.requestEnvelope<{ status: string; message: string }>(`/projects/${projectId}/roadmap/generate`, {
      method: 'POST',
    });
  }

  async updateRoadmapEthos(projectId: string, ethos: string): Promise<{ app_ethos: string }> {
    return this.requestEnvelope<{ app_ethos: string }>(`/projects/${projectId}/roadmap/ethos`, {
      method: 'PUT',
      body: { app_ethos: ethos },
    });
  }

  async reorderRoadmapNodes(projectId: string, tier: string, nodeIds: string[]): Promise<{ tier: string; count: number }> {
    return this.requestEnvelope<{ tier: string; count: number }>(`/projects/${projectId}/roadmap/reorder`, {
      method: 'POST',
      body: { tier, node_ids: nodeIds },
    });
  }

  async scanRoadmapTodos(projectId: string): Promise<{ status: string; message: string }> {
    return this.requestEnvelope<{ status: string; message: string }>(`/projects/${projectId}/roadmap/scan-todos`, {
      method: 'POST',
    });
  }

  async answerRoadmapQuestion(projectId: string, questionId: string, answer: string): Promise<{ id: string; answered: boolean }> {
    return this.requestEnvelope<{ id: string; answered: boolean }>(`/projects/${projectId}/roadmap/questions/${encodeURIComponent(questionId)}/answer`, {
      method: 'POST',
      body: { answer },
    });
  }

  // ── Roadmap GitHub + Mining (Phase 59D) ────────────────────────

  async syncGitHub(projectId: string): Promise<{ status: string; message: string }> {
    return this.requestEnvelope<{ status: string; message: string }>(`/projects/${projectId}/roadmap/sync-github`, {
      method: 'POST',
    });
  }

  async getGitHubStatus(projectId: string): Promise<import('../types').GitHubStatus> {
    return this.requestEnvelope<import('../types').GitHubStatus>(`/projects/${projectId}/roadmap/github-status`);
  }

  async mineRoadmap(projectId: string): Promise<{ status: string; message: string }> {
    return this.requestEnvelope<{ status: string; message: string }>(`/projects/${projectId}/roadmap/mine`, {
      method: 'POST',
    });
  }

  // ── Roadmap Push + Sprint (Phase 59D-2/3/4) ───────────────────

  async pushToGitHub(projectId: string, nodeIds: string[]): Promise<import('../types').PushGitHubResult> {
    return this.requestEnvelope<import('../types').PushGitHubResult>(`/projects/${projectId}/roadmap/push-github`, {
      method: 'POST',
      body: JSON.stringify({ node_ids: nodeIds }),
    });
  }

  async getVelocity(projectId: string): Promise<import('../types').VelocityResponse> {
    return this.requestEnvelope<import('../types').VelocityResponse>(`/projects/${projectId}/roadmap/velocity`);
  }

  async suggestSprint(projectId: string): Promise<import('../types').SprintSuggestion> {
    return this.requestEnvelope<import('../types').SprintSuggestion>(`/projects/${projectId}/roadmap/suggest-sprint`, {
      method: 'POST',
    });
  }
  async executeNode(projectId: string, nodeId: string): Promise<{ node_id: string; guidance: string; tokens_used: number; model: string }> {
    return this.requestEnvelope<{ node_id: string; guidance: string; tokens_used: number; model: string }>(`/projects/${projectId}/roadmap/nodes/${encodeURIComponent(nodeId)}/execute`, {
      method: 'POST',
    });
  }

  // ── Opportunities (Phase 63) ─────────────────────────────────

  async getOpportunities(projectId: string, opts?: { category?: string; min_priority?: string; source?: string; include_dismissed?: boolean; limit?: number }): Promise<{ item_count: number; items: any[] }> {
    const query: Record<string, string | number | boolean | undefined> = {};
    if (opts?.category) query.category = opts.category;
    if (opts?.min_priority) query.min_priority = opts.min_priority;
    if (opts?.source) query.source = opts.source;
    if (opts?.include_dismissed) query.include_dismissed = true;
    if (opts?.limit) query.limit = opts.limit;
    return this.requestEnvelope<{ item_count: number; items: any[] }>(`/projects/${projectId}/opportunities`, { query });
  }

  async refreshOpportunities(projectId: string): Promise<{ item_count: number; summary: any; items: any[] }> {
    return this.requestEnvelope<{ item_count: number; summary: any; items: any[] }>(`/projects/${projectId}/opportunities/refresh`, {
      method: 'POST',
    });
  }

  async getOpportunitiesSummary(projectId: string): Promise<{ total: number; dismissed: number; critical: number; warning: number; info: number; last_refresh: string | null; by_priority: Record<string, number>; by_category: Record<string, number>; by_source: Record<string, number> }> {
    return this.requestEnvelope(`/projects/${projectId}/opportunities/summary`);
  }

  async dismissOpportunity(projectId: string, itemId: string): Promise<{ dismissed: string }> {
    return this.requestEnvelope<{ dismissed: string }>(`/projects/${projectId}/opportunities/${encodeURIComponent(itemId)}/dismiss`, {
      method: 'POST',
    });
  }

  async restoreOpportunity(projectId: string, itemId: string): Promise<{ restored: string }> {
    return this.requestEnvelope<{ restored: string }>(`/projects/${projectId}/opportunities/${encodeURIComponent(itemId)}/restore`, {
      method: 'POST',
    });
  }

  async exportOpportunities(projectId: string, format: string, opts?: { category?: string; min_priority?: string; source?: string }): Promise<string> {
    const params = new URLSearchParams({ format });
    if (opts?.category) params.set('category', opts.category);
    if (opts?.min_priority) params.set('min_priority', opts.min_priority);
    if (opts?.source) params.set('source', opts.source);
    const res = await this.fetchImpl(`${this.baseUrl}/projects/${projectId}/opportunities/export?${params}`, {
      headers: this.apiKey ? { Authorization: `Bearer ${this.apiKey}` } : {},
    });
    return res.text();
  }

  // ── Agent Operations (Phase 67) ────────────────────────────

  async getAgentsStatus(projectId: string) {
    return this.requestEnvelope<{ hr: { role_count: number; roles: string[] }; researcher: { run_count: number; latest_run: string | null }; custodian: { archive_count: number } }>(`/projects/${projectId}/agents/status`);
  }

  async getHRReadiness(projectId: string) {
    return this.requestEnvelope<{ score: number; ready_for_list: boolean; ready_for_auto: boolean; dimensions: Record<string, number>; missing: string[] }>(`/projects/${projectId}/agents/hr/readiness`);
  }

  async getHRRoster(projectId: string) {
    return this.requestEnvelope<{ roles: Array<{ slug: string; display_name: string; has_agents_md: boolean; has_soul_md: boolean; has_knowledge_md: boolean }> }>(`/projects/${projectId}/agents/hr/roster`);
  }

  async generateHRRoles(projectId: string, mode: string, roleNames: string[]) {
    return this.requestEnvelope<{ roles_generated: number; slugs: string[] }>(`/projects/${projectId}/agents/hr/generate`, {
      method: 'POST',
      body: JSON.stringify({ mode, role_names: roleNames }),
    });
  }

  async auditHRRoles(projectId: string) {
    return this.requestEnvelope<{ role_fitness: Array<{ slug: string; display_name: string; fitness_score: number; recommendation: string }>; coverage_gaps: string[] }>(`/projects/${projectId}/agents/hr/audit`, {
      method: 'POST',
    });
  }

  async runResearcher(projectId: string, maxTopics: number) {
    return this.requestEnvelope<{ plans: any[]; count: number }>(`/projects/${projectId}/agents/researcher/run`, {
      method: 'POST',
      body: JSON.stringify({ max_topics: maxTopics }),
    });
  }

  async getResearchHistory(projectId: string) {
    return this.requestEnvelope<{ runs: Array<{ run_id: string; timestamp: string; topic_count: number; plan_count: number }> }>(`/projects/${projectId}/agents/researcher/history`);
  }

  async runCustodian(projectId: string, dryRun: boolean, maxFiles: number) {
    return this.requestEnvelope<{ dry_run: boolean; branch_name: string; candidate_count: number; candidates: any[] }>(`/projects/${projectId}/agents/custodian/run`, {
      method: 'POST',
      body: JSON.stringify({ dry_run: dryRun, max_files: maxFiles }),
    });
  }

  async getCustodianManifest(projectId: string) {
    return this.requestEnvelope<{ entries: any[] }>(`/projects/${projectId}/agents/custodian/manifest`);
  }

  // ── Per-stage restore ─────────────────────────────

  async listStageBackups(
    projectId: string,
    stageId: string,
    signal?: AbortSignal,
  ): Promise<import('../types').StageBackupsResponse> {
    const pid = encodeURIComponent(projectId);
    const sid = encodeURIComponent(stageId);
    return this.requestEnvelope<import('../types').StageBackupsResponse>(
      `/projects/${pid}/pipeline/stages/${sid}/backups`,
      { method: 'GET', signal },
    );
  }

  async restoreStageFromSnapshot(
    projectId: string,
    stageId: string,
    snapshotId: string,
  ): Promise<import('../types').StageRestoreResponse> {
    const pid = encodeURIComponent(projectId);
    const sid = encodeURIComponent(stageId);
    return this.requestEnvelope<import('../types').StageRestoreResponse>(
      `/projects/${pid}/pipeline/stages/${sid}/restore`,
      { method: 'POST', body: { snapshot_id: snapshotId } },
    );
  }

  async getPipelineHealth(
    projectId: string,
    signal?: AbortSignal,
  ): Promise<import('../types').PipelineHealth> {
    return this.requestEnvelope<import('../types').PipelineHealth>(
      `/projects/${encodeURIComponent(projectId)}/pipeline/health`,
      { signal },
    );
  }

  async clearResetBarrier(
    projectId: string,
  ): Promise<{ cleared: boolean; previous_reason: string | null }> {
    return this.requestEnvelope<{ cleared: boolean; previous_reason: string | null }>(
      `/projects/${encodeURIComponent(projectId)}/pipeline/reset-barrier`,
      { method: 'DELETE' },
    );
  }

  // ── Vendor scan ────────────────────────────────────────────

  async getVendorScan(projectId: string): Promise<VendorScanResult> {
    return this.requestEnvelope<VendorScanResult>(
      `/projects/${encodeURIComponent(projectId)}/vendor_scan`,
    );
  }

  async rescanVendor(projectId: string): Promise<VendorScanResult> {
    return this.requestEnvelope<VendorScanResult>(
      `/projects/${encodeURIComponent(projectId)}/vendor_scan/rescan`,
      { method: 'POST' },
    );
  }

  async applyVendorProposals(
    projectId: string,
    request: ApplyVendorProposalsRequest,
  ): Promise<ApplyVendorProposalsResponse> {
    return this.requestEnvelope<ApplyVendorProposalsResponse>(
      `/projects/${encodeURIComponent(projectId)}/exclude_proposals/apply`,
      { method: 'POST', body: request },
    );
  }
}

export function createPrepApiClient(config?: ApiClientConfig): ApiClient {
  return new PrepApiClient(config);
}
