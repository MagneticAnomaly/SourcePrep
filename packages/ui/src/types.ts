/**
 * SourcePrep UI Type Definitions
 */

/**
 * Status states for index/build indicators
 * These are the core states that appear throughout the UI
 */
export type StatusState =
  | 'fresh'      // Index is up-to-date
  | 'stale'      // Changes detected, rebuild needed
  | 'building'   // Build in progress
  | 'pending'    // Build queued
  | 'paused'     // User/system paused — resumable
  | 'cancelled'  // User cancelled — terminal
  | 'error'      // Build failed or error state
  | 'disabled';  // Feature disabled

/**
 * Search result from the SourcePrep API
 */
export interface SearchResult {
  chunk_id: string;
  source_path: string;
  span: {
    start_line: number;
    end_line: number;
  };
  preview: string;
  score: number;
  // Optional extras for different contexts
  section?: string;
  content?: string;
}

/**
 * Code chunk for display
 */
export interface CodeChunk {
  id: string;
  source_path: string;
  span: {
    start_line: number;
    end_line: number;
  };
  content: string;
  language?: string;
}

/**
 * Project summary for list display
 */
/**
 * Project activity status (Phase 97)
 * - active: full functionality
 * - inactive: Pro explicit deactivation (manual-only)
 * - locked: archived
 */
export type ActivityStatus = 'active' | 'inactive' | 'locked';

export type PriorityLevel = 'none' | 'boost' | 'exclusive';

/**
 * The project's pipeline mode — determines whether auto-build is allowed.
 * `reverse_engineer` projects do not rebuild themselves (crud.py:377-383).
 */
export type PipelineMode = 'production' | 'reverse_engineer';

export interface ProjectSummary {
  id: string;
  name: string;
  path: string;
  /** False when the registered folder is missing on disk (Phase 152). */
  path_exists?: boolean;
  mode: ProjectMode;
  status: StatusState;
  chunk_count?: number;
  last_build_at?: string;
  activity_status?: ActivityStatus;
  /** @deprecated Use priority_level instead */
  is_starred?: boolean;
  priority_level?: PriorityLevel;
  /**
   * Whether auto-build is *configured* on for this project — sourced from
   * `config.auto_rebuild.enabled`, which the list endpoint ships for every
   * project (`project_to_dict`, `services/project_helpers.py:79`).
   *
   * PERSISTED INTENT, NOT LIVE WATCHER STATE. The dashboard starts watchers
   * from the global localStorage flag `prep_index_auto_rebuild`
   * (`useTraceSystem.ts:136`, arriving here as `deps.indexAutoRebuild` ->
   * `indexAutoRebuildRef`, `useProjectManager.ts:100-101`, read at `:381`)
   * reconciled with `config.auto_config.fastSync`. Nothing on either side of
   * the wire reads this key to launch a watcher, so a surface built on it says
   * "Auto-build configured" — never "on", "armed", or "watcher running".
   *
   * Amendment A1 makes this a live control in the operations panel (Task 7),
   * but the label still distinguishes *configured* from *running*.
   */
  auto_rebuild_enabled?: boolean;
  /**
   * Whether `status` reflects a real observation or the mapper's fallback.
   *
   * `projectStatuses` in useProjectManager is a never-cleared accumulator
   * keyed by project id, so `status` is truthful for any project whose status
   * has ever been fetched, and for any project currently building — but
   * `deriveStatus` also returns 'pending' when no status exists at all, which
   * is indistinguishable from a genuinely queued build. Render build-status
   * affordances only when this is true.
   */
  status_known?: boolean;
  /**
   * The project's pipeline mode — `production` or `reverse_engineer`.
   *
   * Amendment A1: the backend refuses to enable auto-build for a
   * `reverse_engineer` project (`crud.py:377-383`, HTTP 400
   * `AUTO_REBUILD_NOT_ALLOWED`), so the panel's auto-build toggle must be
   * disabled with an explanatory label for those. Sourced from
   * `config.pipeline_mode`, which the list endpoint already ships
   * (`project_to_dict`, `project_helpers.py:79`). Defaults to `production`
   * when absent.
   */
  pipeline_mode?: PipelineMode;
}

// ============================================================
// Phase 03 - Auto-Rebuild Types
// ============================================================

/**
 * Watch state for file watcher
 */
export type WatchState = 'disabled' | 'idle' | 'debouncing' | 'building' | 'throttled';

/**
 * Build phase for progress reporting
 */
export type BuildPhase = 
  | 'scanning' 
  | 'chunking' 
  | 'embedding' 
  | 'writing' 
  | 'complete'
  | 'trace_scan'
  | 'trace_parse'
  | 'trace_write';

/**
 * Watch status from API
 */
export interface WatchStatus {
  enabled: boolean;
  state: WatchState;
  debounce_ms: number;
  stale: boolean;
  stale_since: string | null;
  pending: boolean;
  pending_paths_count: number;
  next_rebuild_at: string | null;
  last_event_at: string | null;
  last_rebuild_at: string | null;
}

/**
 * Team remote sync status from API (Phase 06)
 */
export interface SyncStatus {
  enabled: boolean;
  last_sync_at: number | null;
  last_sync_commit: string;
  remote_version: number | null;
  remote_timestamp: number | null;
  is_syncing: boolean;
  behind_minutes: number | null;
  error: string | null;
}

/**
 * Build history entry
 */
export interface BuildHistoryEntry {
  id: string;
  project_id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  started_at: string;
  completed_at?: string;
  stats?: {
    files_scanned: number;
    chunks_created: number;
    chunks_embedded: number;
    duration_ms: number;
  };
  error?: string;
}

// ============================================================
// Phase 04 - Trace Index Types
// ============================================================

/**
 * Node kind in code graph
 */
export type NodeKind = 'file' | 'symbol' | 'external_module';

/**
 * Edge kind in code graph
 */
export type EdgeKind = 'contains' | 'imports' | 'calls' | 'implements' | 'documented_by';

/**
 * Trace node from API
 */
export interface TraceNode {
  id: string;
  kind: NodeKind;
  name: string;
  file_path: string;
  span: { start_line: number; end_line: number };
  language: string | null;
  metadata: {
    symbol_type?: string;
    qualname?: string;
    docstring?: string;
    decorators?: string[];
    is_async?: boolean;
    is_public?: boolean;
    [key: string]: unknown;
  };
}

/**
 * Trace edge from API
 */
export interface TraceEdge {
  id: string;
  kind: EdgeKind;
  source: string;
  target: string;
  metadata: {
    confidence: number;
    import?: string;
    [key: string]: unknown;
  };
}

/**
 * Code Graph status from API
 */
export interface TraceStatus {
  enabled: boolean;
  exists: boolean;
  building: boolean;
  counts: { nodes: number; edges: number };
  last_build_at: string | null;
  last_error: string | null;
  /** Which engine is active: 'rust' or 'python' */
  engine?: string;
  /** Languages the engine can parse (e.g. python, typescript, go, rust, java, c, cpp) */
  supported_languages?: string[];
  /** True when graph has nodes but 0 edges (degenerate graph) */
  degraded?: boolean;
  /** Human-readable reason for degradation */
  degraded_reason?: string | null;
}

/**
 * File entry in trace coverage report
 */
export interface TraceCoverageFile {
  path: string;
  language: string | null;
  size: number;
  modified: string;
  created: string;
}

/**
 * Code Graph coverage summary
 */
export interface TraceCoverageSummary {
  total: number;
  traced: number;
  pending_embedding?: number;
  untraced: number;
  stale: number;
  excluded: number;
  coverage_pct: number;
  last_build_at: string | null;
}

/**
 * Full trace coverage report from API
 */
export interface TraceCoverage {
  traced: TraceCoverageFile[];
  pending_embedding?: TraceCoverageFile[];
  untraced: TraceCoverageFile[];
  stale: TraceCoverageFile[];
  excluded: TraceCoverageFile[];
  summary: TraceCoverageSummary;
  building: boolean;
}

/**
 * Trace expand options for context assembly
 */
export interface TraceExpandOptions {
  enabled: boolean;
  hops: number;
  direction: 'in' | 'out' | 'both';
  edge_kinds: EdgeKind[];
  max_nodes: number;
  max_additional_chunks: number;
  max_additional_chars: number;
}

// ============================================================
// Phase 04B - Deep Analysis / LLM Augmentation Types
// ============================================================

/**
 * Evidence tier for retrieval scoping.
 * Tier 0 = ground truth only (no LLM content), used by validation.
 * Tier 1 = ground truth + verified high-confidence augmentations.
 * Tier 2 = everything including unverified augmentations (default search).
 */
export type EvidenceTier = 0 | 1 | 2;

/**
 * Deep enrichment mode (Phase 26: standardized terminology)
 */
export type DeepEnrichmentMode = 'manual' | 'threshold' | 'scheduled' | 'auto';
/** @deprecated Use DeepEnrichmentMode */
export type DeepAnalysisMode = DeepEnrichmentMode;

/**
 * Deep enrichment priority ordering
 */
export type DeepEnrichmentPriority = 'lowest_confidence' | 'highest_connectivity';
/** @deprecated Use DeepEnrichmentPriority */
export type DeepAnalysisPriority = DeepEnrichmentPriority;

/**
 * Schedule frequency
 */
export type ScheduleFrequency = 'daily' | 'weekly' | 'biweekly' | 'monthly';

/**
 * Deep enrichment configuration (persisted in global config)
 */
export interface DeepEnrichmentConfig {
  mode: DeepEnrichmentMode;
  threshold_percent?: number;
  frequency?: ScheduleFrequency;
  day_of_week?: number;
  hour?: number;
  budget_enabled: boolean;
  budget_max_tokens: number;
  budget_max_minutes: number;
  budget_max_items: number;
  priority: DeepEnrichmentPriority;
}
/** @deprecated Use DeepEnrichmentConfig */
export type DeepAnalysisScheduleConfig = DeepEnrichmentConfig;
/** @deprecated Use DeepEnrichmentConfig */
export type DeepAnalysisSchedule = DeepEnrichmentConfig;

/**
 * Deep enrichment run status from API
 */
export interface DeepEnrichmentRunStatus {
  last_run_at?: string;
  last_run_items?: number;
  last_run_tokens?: number;
  next_run_at?: string;
  queue_size?: number;
  avg_confidence?: number;
  running?: boolean;
  current_item?: string;
  progress_pct?: number;
  progress_current?: number;
  progress_total?: number;
  stop_reason?: string;
  budget_exhausted?: boolean;
  queue_remaining?: number;
}
/** @deprecated Use DeepEnrichmentRunStatus */
export type DeepAnalysisRunStatus = DeepEnrichmentRunStatus;

/**
 * Trace augmentation entry (per-node overlay)
 */
export interface TraceAugmentation {
  node_id: string;
  summary: string;
  role: string;
  confidence: number;
  augmented_at: string;
  model: string;
  version: number;
  validated?: boolean;
  validated_at?: string;
  validated_by?: string;
}

/**
 * Inferred edges status (Stage 2 — code model edge discovery)
 */
export interface InferredEdgesStatus {
  enabled: boolean;
  exists: boolean;
  edge_count: number;
  running?: boolean;
  slot_progress?: { message: string; current: number; total: number; baseline?: number };
  slot_phase?: string;
}

/**
 * Augmentation status summary
 */
export interface AugmentationStatus {
  enabled: boolean;
  total_nodes: number;
  augmented_nodes: number;
  validated_nodes: number;
  avg_confidence: number;
  low_confidence_count: number;
  last_augment_at?: string;
  last_validate_at?: string;
  model?: string;
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
}

/**
 * Epistemic enrichment status (Pass 2)
 */
export interface EpistemicStatus {
  enabled: boolean;
  enriched_nodes: number;
  total_file_nodes?: number;
  /** Total nodes of all kinds (files + functions + classes etc) — matches enrichment scope */
  total_nodes?: number;
  avg_confidence: number;
  running: boolean;
  /** True when ANY deep enrichment stage (5-8) is active (for DeepCoverageBar) */
  pipeline_running?: boolean;
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
  /** F-76: Baseline count persisted in the manifest, used for two-tone
   * progress bars across page refresh and daemon restart. */
  incremental_baseline?: number;
}

/**
 * Module/cluster synthesis status (Pass 3)
 */
export interface ModuleStatus {
  enabled: boolean;
  module_count: number;
  total_files_clustered: number;
  running: boolean;
  last_run_at?: string | null;
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
}

/**
 * Deepening loop status (Pass 4+)
 */
export interface DeepeningStatus {
  running: boolean;
  total_scored: number;
  settled_count: number;
  settled_ratio: number;
  avg_score: number;
  min_score?: number;
  max_score?: number;
  iteration?: number;
  max_iterations?: number;
  /** Live slot progress fields (populated when running). Enables the
   *  two-tone incremental progress bar instead of plain "blue running". */
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
}

/**
 * Per-segment metadata for the sub-atlas tree.
 */
export interface AtlasSegmentStatus {
  segment_id: string;
  segment_name: string;
  dir_path: string;
  file_count: number;
  char_count: number;
  mode?: 'llm' | 'structural';
  generated_at?: string;
  stale?: boolean;
  /** Full rendered segment content. Sent inline on GET /atlas so the
   *  sub-atlas tree can preview a segment without a second round trip. */
  content?: string;
}

/**
 * Shape of a RoleVector for the `applied_role` field on atlas responses
 *. Matches RoleVector.to_dict() from role_vectors.py.
 */
export interface RoleVectorPayload {
  role_id: string;
  display_name: string;
  layer_weights: Record<string, number>;
  domain_affinity: string[];
  centrality_weight: number;
  detail_level: number;
  max_chars: number;
}

/**
 * Persistent per-role override layered on top of the built-in RoleVector
 *. Unset fields fall through to the built-in defaults.
 */
export interface RoleOverride {
  role_id: string;
  max_chars?: number | null;
  pinned_concept_ids: string[];
  updated_at: number;
}

/**
 * Codebase Atlas status (sub-atlas tree)
 */
export interface AtlasStatus {
  exists: boolean;
  content: string | null;
  mode?: 'llm' | 'structural';
  model?: string;
  generated_at?: string;
  file_count?: number;
  module_count?: number;
  char_count?: number;
  stale?: boolean;
  segmented?: boolean;
  segments?: AtlasSegmentStatus[];
  routing?: boolean;
  running?: boolean;
  /** Phase 64A — role-filtered sub-atlas, when ?role= is supplied */
  role?: string;
  role_atlas?: string;
  role_atlas_chars?: number;
  role_atlas_error?: string;
  /** Effective role vector after any override is merged in */
  applied_role?: RoleVectorPayload;
  /** The override that was applied, or null */
  override?: RoleOverride | null;
  /** Live progress merged in from slot_progress on /pipeline/status */
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
}

// ============================================================
// Phase 96 - Finalize Stage Status Types
// ============================================================

/** Stage 12: Rules file generation status */
export interface RulesStatus {
  generated: boolean;
  stale: boolean;
  mode?: string;
  atlas_chars?: number;
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
}

/** Stage 13: Concept seeding status */
export interface ConceptsStatus {
  seeded: boolean;
  count: number;
  questions?: number;
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
}

/** Stage 14: Structural audit status */
export interface AuditPipelineStatus {
  exists: boolean;
  finding_count: number;
  tier2?: boolean;
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
}

/** Stage 15: Antibody derivation status */
export interface AntibodiesStatus {
  count: number;
  firing?: number;
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
}

// ============================================================
// Phase 49 - Process Metadata & Data Provenance
// ============================================================

/**
 * Per-stage provenance metadata — which model produced this data, when, and how well.
 */
export interface StageProvenance {
  stage_id: string;
  model?: string;
  provider?: string;
  generated_at?: string;
  age_days?: number;
  elapsed_seconds?: number;
  prep_version?: string;
  quality?: {
    avg_confidence?: number;
    success_rate?: number;
    total_items?: number;
  };
  /** Present when multiple models contributed to this stage (mid-stage model swap) */
  model_breakdown?: {
    model: string;
    count: number;
    percentage: number;
    avg_confidence?: number;
  }[];
  /** Selfheal stub — data resurrected from a checkpoint rather than freshly produced. */
  restored?: boolean;
  source?: string;
  backup_type?: string;
  restored_at?: string;
  /** Crash-recovery placeholder — manifest synthesized because the stage's real manifest went missing. */
  recovered?: boolean;
  recovery_note?: string;
}

/**
 * Full pipeline provenance response from GET /projects/{id}/pipeline/provenance
 */
export interface PipelineProvenance {
  current_data: Record<string, StageProvenance>;
  last_run?: Record<string, unknown>;
  oldest_data_age_days?: number;
  staleness_warning?: boolean;
}

// ============================================================
// Phase 05 - MCP Types
// ============================================================

/**
 * MCP tool definition
 */
export interface MCPTool {
  name: string;
  description: string;
  inputs: MCPToolInput[];
  example?: string;
}

export interface MCPToolInput {
  name: string;
  type: string;
  required: boolean;
  description: string;
  default?: unknown;
}

// ============================================================
// Phase 06 - Team & Enterprise Types
// ============================================================

/**
 * Project mode
 */
export type ProjectMode = 'standalone' | 'embedded' | 'custom';

/**
 * Server mode for network access
 */
export type ServerMode = 'local' | 'remote';

/**
 * License tier
 */
export type LicenseTier = 'free' | 'pro' | 'team' | 'enterprise';

export type UserRole = 'user' | 'admin';


/**
 * Team config status
 */
export type TeamConfigStatus = 'none' | 'applied' | 'overridden' | 'conflict';

/**
 * LLM service status (basic)
 */
export interface LLMStatus {
  ollama: {
    url: string;
    connected: boolean;
    models: string[];
  };
}

// ============================================================
// Phase 44 - LLM Mapping Types
// ============================================================

/**
 * Canonical task IDs for LLM assignment (Phase 44).
 * Each represents an atomic execution point that requires an LLM.
 */
export type PrepTaskId =
  | 'catalogue'
  | 'inferred_edges'
  | 'enrichment'
  | 'group_reasoning'
  | 'clustering'
  | 'atlas'
  | 'deepening'
  | 'search_intent'
  | 'audit'
  | 'augmentation'
  | 'archeology.subsystem'
  | 'archeology.protocol'
  | 'archeology.redteam';

export const ALL_TASK_IDS: PrepTaskId[] = [
  'inferred_edges', 'catalogue', 'enrichment', 'group_reasoning', 'clustering',
  'atlas', 'deepening', 'search_intent', 'audit', 'augmentation',
  'archeology.subsystem', 'archeology.protocol', 'archeology.redteam',
];

export const TASK_LABELS: Record<PrepTaskId, string> = {
  catalogue: 'Catalogue Summarization',
  inferred_edges: 'Inferred Edge Discovery',
  enrichment: 'Deep Reasoning',
  group_reasoning: 'Group Reasoning',
  clustering: 'Module Synthesis',
  atlas: 'Atlas Generation',
  deepening: 'Deepening Loop',
  search_intent: 'Search Preprocessing',
  audit: 'Automated Audits',
  augmentation: 'Trace Augmentation',
  'archeology.subsystem': 'Subsystem Archeologist',
  'archeology.protocol': 'Archeology Coordinator',
  'archeology.redteam': 'Archeology Red-Team',
};

export const TASK_TAGS: Record<PrepTaskId, string> = {
  inferred_edges: 'Code',
  catalogue: 'Fast',
  search_intent: 'Fast',
  augmentation: 'Fast',
  enrichment: 'Reasoning (optional)',
  group_reasoning: 'Reasoning (recommended)',
  clustering: 'Reasoning (optional)',
  atlas: 'Reasoning (optional)',
  deepening: 'Reasoning (optional)',
  audit: 'Reasoning (optional)',
  'archeology.subsystem': 'Frontier (recommended)',
  'archeology.protocol': 'Frontier (recommended)',
  'archeology.redteam': 'Frontier (recommended)',
};

export type CloudPreference = 'local-preferred' | 'cloud-preferred' | 'neutral';

export const TASK_CLOUD_PREF: Record<PrepTaskId, CloudPreference> = {
  catalogue: 'local-preferred',
  search_intent: 'local-preferred',
  augmentation: 'local-preferred',
  inferred_edges: 'neutral',
  enrichment: 'neutral',
  group_reasoning: 'cloud-preferred',
  clustering: 'neutral',
  atlas: 'cloud-preferred',
  deepening: 'cloud-preferred',
  audit: 'cloud-preferred',
  'archeology.subsystem': 'cloud-preferred',
  'archeology.protocol': 'cloud-preferred',
  'archeology.redteam': 'cloud-preferred',
};

/**
 * LLM assignment mode (Phase 44)
 */
export type AssignmentMode = 'structured' | 'mapped';

/**
 * A single LLM assignment block in Mapped mode (Phase 44).
 * Groups one model with one or more tasks.
 */
export interface LLMAssignmentBlock {
  id: string;
  endpoint_id: string;
  model: string;
  tasks: PrepTaskId[];
  enable_reasoning?: boolean;
  always_on?: boolean;
  /** Per-model LLM concurrency (1 or 2). Default: 1. Only for local endpoints. */
  concurrency?: number;
}

// ============================================================
// LLM Configuration Types (AI Models Settings)
// ============================================================

/**
 * Provider types for LLM endpoints
 */
export type LLMProvider = 'ollama' | 'openai' | 'openai-compatible' | 'lm-studio' | 'anthropic' | 'google';

/**
 * Model source for embedding
 */
export type ModelSource = 'endpoint' | 'huggingface';

/**
 * Saved endpoint configuration
 */

export type ComputeHardwareProfile = 'apple_silicon' | 'nvidia' | 'amd' | 'intel' | 'cloud';

export interface ComputeNode {
  id: string;
  name: string;
  type: 'local' | 'remote' | 'cloud';
  hardware_profile?: ComputeHardwareProfile;
  max_concurrent: number;
  gpu_name?: string;
  gpu_vram_gb?: number;
  endpoint_ids: string[];
}

export interface SavedEndpoint {
  id: string;
  name: string;
  provider: LLMProvider;
  url: string;
  api_key?: string;
  compute_node_id?: string | null;
  /** Max concurrent local model requests (VRAM-bound). Default: 1. */
  local_concurrency?: number;
  /** Max concurrent cloud-proxied model requests (rate-limit-bound). Default: 1. */
  cloud_concurrency?: number;
  /** Phase 119 Phase A: dropdown selection (e.g. "max", "tier_3", "auto"). */
  plan_tier?: string;
  /** Server-populated endpoint model catalog & overrides preserved across auto-save. */
  models?: Array<string | Record<string, unknown>>;
  model_details?: Array<Record<string, unknown>>;
  model_overrides?: Record<string, Record<string, unknown>>;
  context_window?: number | string;
  blocked?: boolean;
}

export interface TaskTokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cached_tokens?: number;
  reasoning_tokens?: number;
  cost_usd?: number;
}

/**
 * Embedding model configuration
 */
export interface EmbeddingConfig {
  source: ModelSource;
  // Endpoint mode
  endpoint_id?: string;
  model?: string;
  // HuggingFace mode
  hf_repo_id?: string;
  hf_downloaded?: boolean;
  hf_model_path?: string;
  hf_download_progress?: number;
}

/**
 * Generic LLM slot configuration (small/large/code models)
 */
export interface LLMSlotConfig {
  enabled: boolean;
  endpoint_id?: string;
  model?: string;
  always_on?: boolean;
  /** Per-model LLM concurrency (1 or 2). Default: 1. Only for local endpoints. */
  concurrency?: number;
}

/**
 * Advanced LLM Settings — power-user overrides for cloud token
 * safety and thinking budget. All default to conservative values so
 * out-of-the-box behavior matches the documented profile sizes.
 * See docs/Phase112_Gemini/SWARM_UI_PLAN_v2.md §6.
 */
export interface AdvancedLLMSettings {
  /** When true (default), :cloud models force CLOUD_SMALL profile
   *  (batch sizes 3-8). Disable only on paid plans with deep pockets. */
  enforce_cloud_token_safety: boolean;

  /** Hard cap on Kimi's `num_predict` when `think=True`. Default 24576. */
  max_thinking_budget: number;
}

/**
 * Full LLM configuration
 */
export interface LLMConfig {
  assignment_mode?: AssignmentMode;
  embedding: EmbeddingConfig;
  small_model: LLMSlotConfig;
  large_model: LLMSlotConfig;
  code_model: LLMSlotConfig;
  /**
   * Optional Swarm Coordinator model. When unset (or `inherit_from_large`),
   * the swarm orchestrator falls back to `large_model` for planning/synthesis.
   */
  coordinator_model?: LLMSlotConfig & { inherit_from_large?: boolean };
  /**
   * Deep Codebase Archeology worker slot (`archeology.subsystem` task).
   * Requires a large-context model — pre-flight refuses to launch without it.
   */
  frontier_archeology_model?: LLMSlotConfig;
  /**
   * Archeology coordinator slot (`archeology.protocol` + `archeology.redteam`).
   * When unset (or `inherit_from_worker`), falls back to `frontier_archeology_model`.
   */
  frontier_archeology_coordinator_model?: LLMSlotConfig & { inherit_from_worker?: boolean };
  /** Advanced overrides — see {@link AdvancedLLMSettings}. */
  advanced?: AdvancedLLMSettings;
  saved_endpoints: SavedEndpoint[];
  compute_nodes?: ComputeNode[];
  assignment_blocks?: LLMAssignmentBlock[];
  /** Cached context window sizes keyed by model name, auto-populated when models are fetched. */
  model_context_cache?: Record<string, number>;
}

/**
 * Model slot type for UI
 */
export type ModelSlotType =
  | 'embedding'
  | 'small'
  | 'large'
  | 'code'
  | 'coordinator'
  | 'frontier_archeology'
  | 'frontier_archeology_coordinator';

/**
 * HuggingFace download status
 */
export interface HFDownloadStatus {
  model_type: ModelSlotType;
  status: 'idle' | 'downloading' | 'complete' | 'error';
  progress?: number;
  bytes_downloaded?: string;
  error?: string;
}

/**
 * Model readiness status from the backend.
 * Ollama models can be: not_found (not downloaded), downloaded (on disk
 * but not in VRAM), loading (being loaded into memory), ready (serving),
 * or error (provider unreachable).
 */
export type ModelReadinessStatus = 'not_found' | 'downloaded' | 'loading' | 'ready' | 'error' | 'unknown';

/**
 * Result from the /api/llm/model-status endpoint
 */
export interface ModelStatusResult {
  status: ModelReadinessStatus;
  message: string;
  model: string;
  provider: string;
  details?: Record<string, unknown>;
}

/**
 * Endpoint test result
 */
export interface EndpointTestResult {
  success: boolean;
  message: string;
  models?: string[];
  model_status?: ModelReadinessStatus;
  warnings?: string[];
  recommendations?: Record<string, any>;
}

/**
 * Server status (team/enterprise mode)
 */
export interface ServerStatus {
  mode: ServerMode;
  requires_auth: boolean;
  bind_address?: string;
}

/**
 * Team configuration
 */
export interface TeamConfig {
  include_globs: string[];
  exclude_globs: string[];
  trace_enabled: boolean;
  embedding_model: string;
}

/**
 * License information
 */
export interface LicenseInfo {
  tier: LicenseTier;
  valid: boolean;
  expires_at?: string;
  seats_used?: number;
  seats_total?: number;
  features: string[];
  activation_method?: string;
}

/**
 * Project configuration
 */
export interface ProjectConfig {
  include_globs: string[];
  exclude_globs: string[];
  max_file_bytes: number;
  active?: boolean;  // explicit active/inactive toggle (default true)
  /** @deprecated Use priority_level instead */
  is_starred?: boolean;
  priority_level?: PriorityLevel;
  /** The project's pipeline mode — `production` or `reverse_engineer`. */
  pipeline_mode?: PipelineMode;
  hard_limit_bytes?: number;
  use_gitignore: boolean;
  trace: { enabled: boolean; paused?: boolean; ignore_patterns?: string[] };
  auto_rebuild: { enabled: boolean; debounce_ms?: number };
  graph_engine?: GraphEngineConfig;
  advanced?: ProjectAdvancedConfig;
  max_branch_backups?: number; // Phase 60B
  /** F-65: Per-project Auto/Manual/Sched state for pipeline groups */
  auto_config?: { fastSync?: boolean; deepEnrichment?: string; finalize?: string };
  /** F-56: Per-project deep analysis schedule */
  deep_analysis_schedule?: Record<string, unknown>;
}

/**
 * Per-project advanced trace limits
 */
export interface ProjectAdvancedConfig {
  max_files?: number;
  max_nodes?: number;
  max_edges?: number;
}

/**
 * Global advanced configuration (pipeline + chunking)
 */
export interface AdvancedConfig {
  checkpoint_interval: number;
  min_edge_confidence: number;
  chunk_max_chars: number;
  chunk_overlap_chars: number;
  md_chunk_max_chars: number;
  md_chunk_min_chars: number;
}

/**
 * Graph Engine Configuration (Auto-run toggles)
 */
export interface GraphEngineConfig {
  stages: {
    trace: { auto: boolean };
    vector: { auto: boolean };
    catalogue: { auto: boolean };
    validation: { auto: boolean };
    epistemic: { auto: boolean };
    clustering: { auto: boolean };
    knowledge: { auto: boolean };
  };
}

/**
 * Knowledge Embedding Status (Stage 7)
 */
export interface KnowledgeEmbeddingStatus {
  enabled: boolean;
  running: boolean;
  chunks_embedded: number;
  deep_chunks_embedded?: number;
  last_run_at: string | null;
  progress_current?: number;
  progress_total?: number;
  progress_baseline?: number;
}

/**
 * Full project details
 */
export interface Project {
  id: string;
  name: string;
  path: string;
  path_exists?: boolean;
  mode: ProjectMode;
  config: ProjectConfig;
  created_at: string;
  updated_at: string;
  activity_status?: ActivityStatus;
}

/**
 * Build statistics from the last index operation
 */
export interface IndexBuildStats {
  mode: string;
  files_total: number;
  files_reused: number;
  files_embedded: number;
  files_deleted: number;
  chunks_total: number;
  chunks_reused: number;
  chunks_embedded: number;
  lines_scanned?: number;
  lines_indexed?: number;
  files_docs?: number;
  files_code?: number;
  lines_docs?: number;
  lines_code?: number;
}

/**
 * Index status from API
 */
export interface IndexStatus {
  exists: boolean;
  total_chunks: number;
  embedding_dim?: number;
  embedding_model?: string;
  last_build_at: string | null;
  last_error: ApiError | null;
  build?: IndexBuildStats;
}

/**
 * Full project status from API
 */
export interface ProjectStatus {
  building: boolean;
  stale: boolean;
  stale_since?: string | null;
  stale_count?: number;
  index: IndexStatus;
  trace: TraceStatus;
  watch: WatchStatus;
  sync?: SyncStatus;
  // Deep Analysis / Graph Engine extensions
  augmentation?: AugmentationStatus; // Stage 3
  epistemic?: EpistemicStatus;       // Stage 5
  modules?: ModuleStatus;            // Stage 6
  deepening?: DeepeningStatus;       // Stage 4+ loop
  knowledge?: KnowledgeEmbeddingStatus; // Stage 7
}

/**
 * Pipeline group run status (Phase 24 SM-6)
 */
export interface PipelineGroupRun {
  project_id: string;
  group: string;
  phase: 'idle' | 'queued' | 'running' | 'pausing' | 'paused' | 'cancelling' | 'cancelled' | 'completed' | 'failed';
  current_stage: string | null;
  current_stage_index: number;
  total_stages: number;
  started_at: number | null;
  finished_at: number | null;
  error: string | null;
  stage_results: Record<string, string>;
  /** Phase 145 v2 (M1): failure detail per stage (stage_results keeps "failed"). Absent on older daemons. */
  stage_errors?: Record<string, string>;
  /**
   * Phase 145 P2 review: S1's count of accepted transitions in this run (1 at
   * START). Never decreases within a run, so it orders two bodies of the run
   * that share an index (pause, resume). Absent on older daemons.
   */
  transition_seq?: number;
  /**
   * Phase 145 P1 review (second round): the run's place among every run the
   * daemon process started, and that process's id. Two runs of one group are
   * ordered by run_ordinal when both carry the same boot_id, not by the wall
   * clock (started_at). Absent on older daemons.
   */
  run_ordinal?: number;
  boot_id?: string;
  is_queued?: boolean;
}

/**
 * Phase 145 v2 (M1): the three live S1 group runs from /pipeline/status or SSE.
 * Picked from PipelineStatus so the two declarations cannot drift.
 */
export type PipelineGroupRuns = Pick<PipelineStatus, 'fast_sync' | 'deep_enrichment' | 'finalize'>;

/**
 * POST /pipeline/pause. Phase 145 P1 review: the route waits out the worker
 * flush, and a stage that finished during it can settle the run COMPLETED
 * (in a rebuild, with the next group parked PAUSED). `paused` is false then;
 * `phase` is the group's phase after the pause and `paused_group` the
 * project's paused group, if any. Older daemons send only `paused: true`.
 */
export interface PipelinePauseResult {
  paused: boolean;
  group: string;
  phase?: PipelineGroupRun['phase'] | null;
  paused_group?: string | null;
  /**
   * The three group runs read after the pause (P1 review, second round), as
   * /pipeline/status serves them: the dashboard applies them as a snapshot
   * ordered by transition_seq. Absent on older daemons.
   */
  groups?: PipelineGroupRuns;
}

/** POST /pipeline/resume. `groups` as in PipelinePauseResult, read after RESUME. */
export interface PipelineResumeResult {
  resumed: boolean;
  group: string;
  groups?: PipelineGroupRuns;
}

/**
 * Phase 145 v2 (M1): the newest journal run (store S10) of any status for a group
 * with no in-memory run, served only if it finished (completed, failed or
 * cancelled) and only while no group runs (A4). A newer paused, crashed, running
 * or resolved-crash ('discarded' / 'resumed') row makes it null, even when an
 * older finished run exists (A12). A run that finished at or before its group's
 * rebuild wipe is null, and a verdict not newer than its stage's solo-Regenerate
 * wipe is dropped (rebuild_wiped_at.json). For finalize, a stage's own latest
 * journal row (a solo Regenerate) replaces the stage's verdict when it finished
 * later (U1). Under a reset barrier stage_results keeps only "failed" verdicts
 * (A9). In a legacy cancelled run a "failed" verdict is served as "user_stopped"
 * (A2). status, error and finished_at describe the group's journal row as
 * recorded and may refer to a verdict the wipe or barrier filter dropped or a
 * newer solo run replaced, so UI code reads only stage_results.
 */
export interface PipelineLastRun {
  source: 'journal';
  run_id: string;
  status: 'completed' | 'failed' | 'cancelled';
  finished_at: number | null;
  stage_results: Record<string, string>;
  error: string | null;
}

/** Phase 145 v2 (M1): PipelineStatus.last_runs, every group key present, each null or a journal run. */
export interface PipelineLastRuns {
  fast_sync: PipelineLastRun | null;
  deep_enrichment: PipelineLastRun | null;
  finalize: PipelineLastRun | null;
}

/**
 * Full pipeline status (11-stage, two-group model)
 * Matches the backend `PipelineOrchestrator.status()` shape.
 *
 * Stage order:
 *   Fast Sync:       structural → inferred_edges → catalogue → validation → knowledge
 *   Deep Enrichment: enrichment → group_reasoning → clustering → atlas → deepening → deep_knowledge
 */
/**
 * Phase 66: Pi Agent gate status
 */
export interface AgentGateStatus {
  agent_active: boolean;
  active_task: string | null;
  held_for_s: number | null;
}

/**
 * Phase 66: Pi Agent status from pipeline status API
 */
export interface AgentStatus {
  enabled: boolean;
  auto_scan?: boolean;
  cooldown_seconds?: number;
  running_task: string | null;
  last_scan_at: string | null;
  last_scan_delta?: {
    new_findings: Array<{ title: string; severity: string }>;
    resolved_findings: Array<{ title: string; severity: string }>;
    unchanged_count: number;
    is_first_scan?: boolean;
  } | null;
  gate?: AgentGateStatus;
}

/**
 * Archeology snapshot status (Plan 2026-09-08, addendum D6/C2/C3).
 * File-derived from trace_archeology_manifest.json + the three data files.
 * Never folded into pipeline stage props — this is a separate build path,
 * not one of the 15 StageIds (addendum A3).
 */
export interface ArcheologyClusterStatus {
  cluster_id: string;
  name: string;
  state: string;
  tokens_in: number;
  tokens_out: number;
  transitions_found: number;
  workarounds_found: number;
}

export interface ArcheologyStatus {
  enabled: boolean;
  /** Manifest exists and records a finished run — the badge's "Frozen" state (B4). */
  snapshot_complete: boolean;
  cluster_count: number;
  clusters: ArcheologyClusterStatus[];
  protocol_count: number;
  reflexion: {
    convergences: number;
    divergences: number;
    absences: number;
    convergence_rate: number;
  } | null;
  manifest: Record<string, unknown> | null;
  /** Built against an earlier file tree (file_hashes changed since snapshot; C3). */
  stale: boolean;
}

/**
 * Pre-flight estimate for an archeology run — GET
 * /projects/{id}/archeology/preflight (plan O4).
 *
 * This is the consent surface's data. It never carries a vendor model name or
 * a price (A1): the endpoint's own display name and window, and a computed
 * estimate. `fits` is already false when locality is unsatisfied, so a caller
 * that only reads `fits` still refuses correctly.
 */
export interface ArcheologyPreflightCluster {
  cluster_id: string;
  name: string;
  file_count: number;
  prompt_tokens: number;
  output_tokens: number;
  /** 1 = fits in one call. 0 or >1 means the cluster must be split first. */
  parts_needed: number;
}

export interface ArcheologyPreflight {
  clusters: ArcheologyPreflightCluster[];
  largest_prompt_tokens: number;
  total_input_tokens: number;
  total_output_tokens: number;
  /** null = the endpoint's context window is unknown; the modal must ask. */
  window_tokens: number | null;
  fits: boolean;
  reason: string;
  resolution: number;
  /** Model-locality gate. `required` follows the project's admin policy. */
  locality: { required: boolean; satisfied: boolean; detail: string; tasks: string[] };
  endpoint: { id: string; display_name: string; context_window: number | null } | null;
}

/** Body of POST /projects/{id}/archeology/run, minus the acknowledgement flag. */
export interface ArcheologyAuthorizeArgs {
  origin: string;
  token_ceiling: number;
  resolution: number;
  window_tokens?: number;
}

/**
 * The archeology blueprint store — GET /projects/{id}/archeology/snapshot.
 * Narratives are omitted unless `include_narrative` is asked for, and the
 * manifest's model identity is never sent (A1).
 */
export type ArcheologyVerdict = 'verified' | 'plausible' | 'absent' | 'unchecked';

export interface ArcheologyEvidence {
  file: string;
  line?: number | null;
}

export interface ArcheologyClaim {
  claim_id: string;
  cluster_id: string;
  kind: string;
  statement: string;
  source?: string | null;
  target?: string | null;
  evidence?: ArcheologyEvidence[];
  verdict: ArcheologyVerdict | string;
}

export interface ArcheologyTransition {
  state: string;
  event: string;
  guard: string;
  action: string;
  next_state: string;
  evidence?: ArcheologyEvidence[];
}

export interface ArcheologyWorkaround {
  where: string;
  what: string;
  why: string;
  evidence?: ArcheologyEvidence[];
}

export interface ArcheologyProtocol {
  protocol_id: string;
  name: string;
  kind: string;
  ingress_cluster: string;
  egress_cluster: string;
  message_schema?: Record<string, unknown>;
  evidence?: ArcheologyEvidence[];
  verdict: ArcheologyVerdict | string;
}

export interface ArcheologyDossier {
  cluster_id: string;
  name: string;
  state: string;
  member_files: string[];
  summary?: string;
  state_machine: ArcheologyTransition[];
  workarounds: ArcheologyWorkaround[];
  claims: ArcheologyClaim[];
  /** Present only when the snapshot was fetched with include_narrative. */
  narrative?: string;
}

export interface ArcheologyAudit {
  convergences: number;
  plausible: number;
  absences: number;
  divergences: number;
  unchecked: number;
  convergence_rate: number;
  per_cluster: Record<string, Record<string, number>>;
  divergent_edges: Array<{ cluster_id: string; source: string; target: string; kind: string }>;
}

export interface ArcheologySnapshot {
  dossiers: ArcheologyDossier[];
  protocols: ArcheologyProtocol[];
  audit: ArcheologyAudit | null;
  manifest: Record<string, unknown>;
  stale: boolean;
}

export interface PipelineStatus {
  fast_sync: PipelineGroupRun | null;
  deep_enrichment: PipelineGroupRun | null;
  /**
   * The finalize group run, or an active / paused solo Regenerate (group = its
   * stage id). Phase 145 v2 (M1, U1): on a terminal group run, stage_results and
   * stage_errors carry the verdict of any solo Regenerate that finished later.
   */
  finalize: PipelineGroupRun | null;
  archeology?: ArcheologyStatus;
  stages: {
    structural: any;
    inferred_edges: any;
    catalogue: any;
    validation: any;
    knowledge: any;
    enrichment: any;
    group_reasoning: any;
    clustering: any;
    deepening: any;
    deep_knowledge: any;
    atlas: any;
    rules: RulesStatus;
    concepts: ConceptsStatus;
    audit: AuditPipelineStatus;
    antibodies: AntibodiesStatus;
  };
  any_running: boolean;
  /** Phase 25: crashed pipeline runs awaiting user action */
  crashed_runs?: CrashedPipelineRun[];
  /** Phase 45D: scheduler status — compute node loads and queues */
  scheduler?: SchedulerStatus | null;
  /** Phase 66: Pi agent status and gate state */
  agent?: AgentStatus | null;
  /** Phase 60B: Branch-aware backups */
  branch?: string | null;
  branch_snapshots?: any[];
  branch_state?: any | null;
  /** barrier status included in live poll response */
  barrier?: BarrierStatus;
  /**
   * Phase 145 v2 (M1): journal verdicts for groups with no in-memory run. All null
   * while any group runs (A4); under a reset barrier only failed verdicts are kept
   * (A9); runs older than the last rebuild wipe are null. Absent on older daemons.
   */
  last_runs?: PipelineLastRuns;
  /**
   * Phase 145 v2 (M1): stages whose verdict (live, else journal) is completed or
   * restored_from_backup and whose artifact is empty where empty is a defect
   * (DEC-2). Absent on older daemons.
   */
  zero_output_stages?: string[];
  /**
   * Phase 145 P2 tidy-up: this body does not show the current state. It is the
   * newest cached body, served because the build for the current state overran
   * the request's wait, and it was built before a group run moved; or (review)
   * a build the state moved under while it ran, or the "still building" stub,
   * which reflects no state. The dashboard drops it once it holds a group run,
   * a last run or a zero-output flag, and applies it while it holds none.
   * Absent on a fresh body and on older daemons.
   */
  snapshot_superseded?: boolean;
}

/**
 * Scheduler status for a single compute node (Phase 45D)
 */
export interface SchedulerNodeStatus {
  max_concurrent: number;
  current_load: number;
  active: Record<string, string>;  // project_id -> stage_id
  queued: Array<{
    project_id: string;
    stage: string;
    waiting_seconds: number;
  }>;
}

/**
 * Full pipeline scheduler status (Phase 45D)
 */
export interface SchedulerStatus {
  nodes: Record<string, SchedulerNodeStatus>;
}

/**
 * A crashed pipeline run detected on daemon startup (Phase 25).
 * The UI should display a banner offering Resume / Discard.
 */
export interface CrashedPipelineRun {
  run_id: string;
  project_id: string;
  group: string;
  status: string;
  stages: string[];
  current_stage: string | null;
  current_stage_index: number;
  started_at: number | null;
  last_heartbeat: number | null;
  error: string | null;
  stage_results: Record<string, string>;
  checkpoint_path: string | null;
  chain_deep: boolean;
}

/**
 * Scope Orchestrator status (Phase 24 SM-8: Knowledge Scope Pipeline)
 * Matches the backend `ScopeOrchestrator.status()` shape.
 */
export interface ScopeStatus {
  project_id?: string;
  state: 'idle' | 'debouncing' | 'building' | 'failed' | 'stale';
  pending_adds: number;
  pending_removes: number;
  pending_changes: number;
  total_pending: number;
  auto_rebuild: boolean;
  debounce_ms: number;
  error: string | null;
  last_rebuild_at: number | null;
  stale_since: number | null;
  is_stale: boolean;
}

/**
 * Unified Graph Engine Status (for the Engine Panel)
 */
export interface GraphEngineStatus {
  stages: {
    trace: TraceStatus & { stats: number };
    vector: IndexStatus & { building: boolean };
    catalogue: AugmentationStatus;
    validation: { enabled: boolean; inferred_edges: number; validated_edges: number };
    epistemic: EpistemicStatus;
    clustering: ModuleStatus;
    knowledge: KnowledgeEmbeddingStatus & { building: boolean; count?: number; last_build_at?: string; model?: string; exists?: boolean };
  };
  deepening: DeepeningStatus;
  global_running: boolean;
}

/**
 * Global UI configuration
 */
export interface GlobalConfig {
  repo_root?: string;
  core_roots?: string[];
  working_roots?: string[];
  include_globs?: string[];
  exclude_globs?: string[];
  max_file_bytes?: number;
  hard_limit_bytes?: number;
  use_gitignore?: boolean;
  trace?: { enabled: boolean };
  auto_rebuild?: { enabled: boolean; debounce_ms?: number };
  max_active_projects?: number | 'infinite';
  llm_config?: LLMConfig;
  deep_analysis?: DeepEnrichmentConfig;
  ui_preferences?: {
    mode?: 'light' | 'dark' | 'system';
    mode_v2?: number;
    theme?: string;
    bg_image?: string | null;
  };
  /** Phase 98: per-group collapse state for GraphEnrichmentPipeline.
   *  All three default to `true` (collapsed) when absent. */
  pipeline_ui?: {
    fast_collapsed?: boolean;
    deep_collapsed?: boolean;
    finalize_collapsed?: boolean;
  };
  module_layout?: import('./types/layout').DashboardLayout;
  developer_debug_mode?: boolean;
  developer_show_dev_panels?: boolean;
}

/**
 * Feature availability from /license endpoint
 */
export interface FeatureAvailability {
  auto_rebuild: boolean;
  auto_trace: boolean;
  trace_index: boolean;
  trace_search: boolean;
  mcp_tools: boolean;
  mcp_trace_expand: boolean;
  path_weights: boolean;
  /** @deprecated LOD compression is always-on */
  context_compression?: boolean;
  multi_repo_agent: boolean;
  team_config: boolean;
  audit_log: boolean;
  projects_max: number;
}

/**
 * License status from /license endpoint
 */
export interface LicenseStatus {
  license: {
    tier: string;
    valid: boolean;
    email?: string;
    expires_at?: string;
    seats: number;
    features: string[];
    activation_method?: string;
  };
  features: FeatureAvailability;
}

/**
 * Per-slot LLM connectivity status from /llm/slots/status
 */
export interface LLMSlotStatus {
  configured: boolean;
  enabled?: boolean;
  model?: string;
  endpoint_id?: string;
  endpoint_url?: string;
  provider?: string;
  source?: string;
  status: 'not_configured' | 'endpoint_missing' | 'unreachable' | 'connected' | 'connected_no_model' | 'local' | 'inheriting';
  model_available?: boolean;
  error?: string;
}

/**
 * Per-block connectivity status for mapped mode from /llm/slots/status
 */
export interface LLMBlockStatus {
  id: string;
  configured: boolean;
  status: 'not_configured' | 'endpoint_missing' | 'unreachable' | 'connected' | 'connected_no_model';
  model?: string;
  endpoint_id?: string;
  endpoint_url?: string;
  provider?: string;
  endpoint_name?: string;
  tasks: PrepTaskId[];
  model_available?: boolean;
  error?: string;
}

/**
 * A currently-running pipeline task with project context
 */
export interface RunningTask {
  task_id: PrepTaskId;
  project_id: string;
  project_name: string;
  group: string;
  stage: string;
  model_slot?: 'small' | 'large' | 'code' | 'coordinator'
    | 'frontier_archeology' | 'frontier_archeology_coordinator' | null;
  /** How many parallel LLM calls this stage makes (from scheduler budget) */
  concurrent_workers?: number;
  /** Which compute node this project is running on (e.g. "cloud:default_ollama") */
  compute_node?: string | null;
  /**
   * Phase 119 Swarm Authority: true only when the scheduler has an open
   * swarm window matching this task's project + stage AND at least 2
   * live workers are in flight.  Static "swarm-capable" stages no longer
   * unconditionally drive this flag.
   */
  is_swarm?: boolean;
  /**
   * Phase 119 Swarm Authority: per-role breakdown of in-flight calls
   * when this task is genuinely running a 3-phase swarm.  Null when
   * the swarm is not active or when the orchestrator does not actually
   * run a coordinator/synthesizer (e.g. audit's parallel-fan-out path).
   */
  swarm_phases?: SwarmPhasesBreakdown | null;
  /**
   * Phase 119+: which swarm role this row represents when the backend
   * splits a single swarm task into per-(slot, role) entries.  Carried
   * so the AI Gateway can render coordinator-on-its-own-slot calls
   * distinctly when the user disables ``inherit_from_large``.
   */
  swarm_role?: 'coordinator' | 'worker' | 'synthesizer' | null;
}

/** A single swarm role's live count + the model serving it. */
export interface SwarmPhaseBucket {
  active: number;
  model: string | null;
}

/** Per-role breakdown surfaced when a real swarm is active. */
export interface SwarmPhasesBreakdown {
  coordinator: SwarmPhaseBucket;
  workers: SwarmPhaseBucket;
  synthesizer: SwarmPhaseBucket;
}

/**
 * All LLM slot statuses from /llm/slots/status
 */
export interface LLMSlotsStatus {
  assignment_mode?: AssignmentMode;
  running_task_id?: PrepTaskId | null;
  running_tasks?: RunningTask[];
  embedding: LLMSlotStatus;
  small_model: LLMSlotStatus;
  large_model: LLMSlotStatus;
  code_model: LLMSlotStatus;
  coordinator_model?: LLMSlotStatus;
  frontier_archeology_model?: LLMSlotStatus;
  frontier_archeology_coordinator_model?: LLMSlotStatus;
  assignment_blocks?: LLMBlockStatus[];
}

/**
 * API error structure
 */
export interface ApiError {
  code: string;
  message: string;
  hint?: string;
  details?: Record<string, unknown>;
}

// ============================================================
// Phase 13 - Operational Visibility Types
// ============================================================

/**
 * Log entry from backend event stream
 */
export interface LogEntry {
  timestamp: number;
  level: string;
  logger: string;
  message: string;
  created: number;
}

/**
 * Task progress update from backend event stream
 */
export interface TaskProgress {
  task_id: string;
  message: string;
  current: number;
  total: number;
  percent: number;
  status: 'running' | 'completed' | 'failed';
}

// ============================================================
// Phase 43 - AutoAudit Types
// ============================================================

export type AuditSeverity = 'critical' | 'warning' | 'info' | 'suggestion';
export type AuditCategory = 'size' | 'architecture' | 'quality' | 'coverage' | 'naming' | 'testing';

export interface AuditConfig {
  auto_run_after_deep: boolean;
  auto_synthesize: boolean;
  large_file_threshold_bytes: number;
  large_file_warning_bytes: number;
  hub_z_threshold: number;
  similarity_threshold: number;
}

export type AuditPriority = 'P0' | 'P1' | 'P2' | 'P3' | 'P4';
export type AuditEffort = 'small' | 'medium' | 'large';

export interface AuditFinding {
  analyzer: string;
  severity: AuditSeverity;
  category: AuditCategory;
  title: string;
  description: string;
  file_paths: string[];
  evidence: Record<string, unknown>;
  suggested_action: string;
  finding_id: string;
  priority: AuditPriority;
  effort: AuditEffort;
}

export interface AuditStatus {
  running: boolean;
  error: string | null;
  has_results: boolean;
  finding_count?: number;
  severity_counts?: Record<AuditSeverity, number>;
  last_run?: {
    generated_at: string;
    graph_node_count: number;
    graph_edge_count: number;
    finding_count: number;
    document_count: number;
    analyzers_run: string[];
    documents: string[];
  };
}

export interface AuditReport {
  name: string;
  filename: string;
  size_bytes: number;
}

// ── Phase 52: Spaghetti Finder Types ─────────────────────────────────

export interface SpaghettiFileScore {
  file_path: string;
  score: number;
  severity: 'critical' | 'warning' | 'info';
  estimated_lines: number;
  fan_in: number;
  fan_out: number;
  symbol_count: number;
  tech_debt_count: number;
  tech_debt_items?: string[];
  epistemic_confidence?: number;
  in_circular?: boolean;
  language: string;
  role: string;
  module_name: string;
  summary?: string;
  signals?: Record<string, number>;
}

export interface SpaghettiResult {
  file_count: number;
  scored_count: number;
  severity_counts: Record<string, number>;
  duration_ms: number;
  tab: string;
  files: SpaghettiFileScore[];
}

export type SpaghettiTab = 'worst' | 'long' | 'coupling' | 'debt';

// ── EA-C1: Admin Policy Types ────────────────────────────────────────

export interface ProviderPolicy {
  allowed_providers: string[];
  blocked_providers: string[];
  allow_local_providers: boolean;
  allow_user_endpoints: boolean;
  allow_user_api_keys: boolean;
  locked_endpoints: Array<Record<string, any>>;
}

export interface ModelPolicy {
  allowed_models: string[];
  blocked_models: string[];
  require_approved_models: boolean;
  allow_any_local_model: boolean;
  slot_overrides?: Record<string, {
    allowed_models?: string[];
    blocked_models?: string[];
    require_approved_models?: boolean;
  }>;
}

export interface DataPolicy {
  never_send_globs: string[];
  redact_patterns: string[];
  block_unapproved_cloud: boolean;
  allowed_destinations: string[];
}

export interface SyncPolicy {
  require_s3_https: boolean;
  allowed_s3_endpoints: string[];
}

export interface NetworkPolicy {
  block_metadata_endpoints: boolean;
  allowed_ports: number[];
}

export interface BudgetPolicy {
  monthly_token_limit: number;
  monthly_cost_limit_usd: number;
  alert_threshold_percent: number;
}

export interface AdminPolicy {
  provider: ProviderPolicy;
  model: ModelPolicy;
  data: DataPolicy;
  sync: SyncPolicy;
  network: NetworkPolicy;
  budgets: BudgetPolicy;
  enforcement_mode: 'suggest' | 'enforce';
}

// ── Phase 57: Goalposts Types ────────────────────────────────────────

export type GoalpostCategory = 'architecture' | 'security' | 'feature' | 'tech_debt' | 'research';
export type GoalpostState = 'proposed' | 'approved' | 'dismissed' | 'refined';

export interface GoalpostTask {
  description: string;
  file_paths: string[];
  effort: 'small' | 'medium' | 'large';
}

export interface GoalpostProposal {
  id: string;
  title: string;
  rationale: string;
  category: GoalpostCategory;
  state: GoalpostState;
  tasks: GoalpostTask[];
  priority: string;
  created_at: string;
  decided_at: string;
}

export interface GoalpostQuestion {
  id: string;
  question: string;
  context: string;
  category: GoalpostCategory;
  answered: boolean;
  answer: string;
  created_at: string;
}

export interface GoalpostsResponse {
  generating: boolean;
  error: string | null;
  ready: boolean;
  has_atlas: boolean;
  has_audit: boolean;
  has_intent: boolean;
  missing: string[];
  product_intent: string;
  proposals: GoalpostProposal[];
  questions: GoalpostQuestion[];
  last_generated_at: string;
  model_used: string;
  generation_tokens: number;
  generation_duration_ms: number;
  version: number;
}

// ── Phase 59: Roadmap Types ──────────────────────────────────────

export type RoadmapTier = 'completed' | 'active' | 'planned' | 'proposed';
export type RoadmapNodeSource = 'manual' | 'ai_proposed' | 'todo_scan' | 'github';
export type RoadmapNodeState = 'proposed' | 'accepted' | 'active' | 'completed' | 'dismissed';

export interface RoadmapTask {
  description: string;
  file_paths: string[];
  effort: 'small' | 'medium' | 'large';
}

export interface RoadmapNode {
  id: string;
  title: string;
  description: string;
  tier: RoadmapTier;
  position: number;
  source: RoadmapNodeSource;
  source_ref: string | null;
  category: string;
  priority: string;
  tasks: RoadmapTask[];
  state: RoadmapNodeState;
  parent_id: string | null;
  fork_label: string | null;
  created_at: string;
  decided_at: string | null;
  completed_at: string | null;
  ethos_alignment: string;
  business_impact: string;
}

export interface RoadmapNorthStar {
  id: string;
  title: string;
  priority: string;
}

export interface RoadmapResponse {
  generating: boolean;
  scanning: boolean;
  error: string | null;
  north_star: RoadmapNorthStar | null;
  version: number;
  app_ethos: string;
  nodes: RoadmapNode[];
  questions: GoalpostQuestion[];
  last_generated_at: string;
  model_used: string;
  generation_tokens: number;
  generation_duration_ms: number;
  github_sync: GitHubSyncState | null;
  last_mined_at?: string;
  mining_stats?: Record<string, number> | null;
}

/** GitHub sync metadata (Phase 59D) */
export interface GitHubSyncState {
  last_synced_at: string;
  issues_imported: number;
  owner: string;
  repo: string;
  project_id: string;
  error: string;
}

/** GitHub connection status response */
export interface GitHubStatus {
  configured: boolean;
  owner: string;
  repo: string;
  has_project_id: boolean;
  syncing: boolean;
  error: string | null;
  last_sync: GitHubSyncState | null;
}

/** Velocity snapshot for a sprint window (Phase 59D-4) */
export interface VelocitySnapshot {
  window_start: string;
  window_end: string;
  window_label: string;
  duration_days: number;
  completed_count: number;
  completed_nodes: string[];
  added_count: number;
  p0_completed: number;
  p1_completed: number;
  categories: Record<string, number>;
}

/** Burndown data point (Phase 59D-4) */
export interface BurndownPoint {
  date: string;
  remaining: number;
  completed: number;
}

/** Velocity response from GET /roadmap/velocity */
export interface VelocityResponse {
  average_velocity: number;
  snapshots: VelocitySnapshot[];
  burndown: BurndownPoint[];
  total_completed: number;
  total_active: number;
  total_planned: number;
  total_proposed: number;
}

/** Sprint suggestion from POST /roadmap/suggest-sprint */
export interface SprintSuggestion {
  sprint_label: string;
  capacity: number;
  suggested_nodes: string[];
  rationale: string;
  confidence: number;
  node_details: Array<{
    id: string;
    title: string;
    priority: string;
    category: string;
    tier: string;
  }>;
}

/** Push to GitHub result */
export interface PushGitHubResult {
  pushed: number;
  errors: number;
  results: Array<{
    node_id: string;
    issue_number?: number;
    url?: string;
    html_url?: string;
    error?: string;
  }>;
}

/** Webhook event result */
export interface WebhookResult {
  action: string;
  node_id: string;
  old_tier: string;
  new_tier: string;
  created: boolean;
}

// ============================================================
// per-stage restore
// ============================================================

export type StageBackupKind = 'golden' | 'branch'

export interface StageBackup {
  /** "golden" sentinel, or the branch snapshot's on-disk dir name. */
  snapshot_id: string
  kind: StageBackupKind
  /** Source branch when kind === "branch", null for golden. */
  branch: string | null
  /** Epoch seconds when this snapshot was created. */
  created_at: number
  size_bytes: number
  file_count: number
  /** Reserved for future per-stage record counts; currently always null. */
  record_count: number | null
}

export interface StageBackupsResponse {
  stage_id: string
  backups: StageBackup[]
}

export interface StageRestoreResponse {
  restored: true
  stage_id: string
  snapshot_id: string
  files_restored: string[]
}

/** which stages a rebuild covers. */
export type RebuildScope = 'sync' | 'enrichment' | 'all';

export interface BarrierStatus {
  active: boolean;
  age_seconds?: number;
  reason?: string;
  written_at?: number;
  /** absent → treat as 'all' */
  scope?: RebuildScope;
}

/**
 * rebuild provenance per stage — from `/pipeline/status`.
 * Distinct from the Phase 49 `StageProvenance` (which comes from
 * `/projects/{id}/pipeline/provenance` and tracks model/quality metadata).
 * This type reflects which model produced a stage and whether it matches
 * the current config, used to decide if a stage needs rebuilding.
 */
export interface StageRebuildProvenance {
  state: 'match' | 'drift' | 'recovered_stub' | 'recovered_soft' | 'missing';
  manifest_model: { provider: string; model_name: string } | null;
  current_config_model: { provider: string; model_name: string } | null;
  chip_text: string | null;
  rebuild_scope: RebuildScope | null;
}

// the /pipeline/status response now includes barrier info
export interface PipelineStatusWithBarrier {
  barrier?: BarrierStatus;
}

// GET /projects/{id}/pipeline/health response types
export interface StageHealth {
  stage_id: string;
  manifest_exists: boolean;
  output_exists: boolean;
  provenance?: 'run' | 'selfheal_stub' | 'user_restore' | 'golden_restore' | null;
  backup_count: number;
}

export interface PipelineHealth {
  project_id: string;
  barrier: BarrierStatus;
  stages: StageHealth[];
  stuck_runs: number;
  warnings: string[];
}

// ============================================================
// Phase 120 — Named Scopes Types
// ============================================================

export interface ScopeRecord {
  id: string;
  display_name: string;
  paths: string[];
  weights?: Record<string, number>;
  assigned_to_role: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface ScopeSummary {
  id: string;
  display_name: string;
  path_count: number;
  assigned_to_role: string | null;
}

export interface ScopesListResponse {
  scopes: ScopeSummary[];
}

// ============================================================
// Folder picker & browser (POST /folders/pick, POST /folders/list)
// ============================================================

/** Result of opening the host OS's native folder/file dialog via the daemon. */
export interface NativeFolderPickResult {
  /** True when the daemon could open a native OS dialog on the local desktop. */
  supported: boolean;
  /** True when the user dismissed or cancelled the native OS dialog. */
  cancelled: boolean;
  /** Absolute path chosen by the user, or null when cancelled or unsupported. */
  path: string | null;
}

/** Options passed to the daemon's native OS folder/file dialog endpoint. */
export interface NativeFolderPickOptions {
  initialPath?: string;
  directory?: boolean;
  prompt?: string;
  signal?: AbortSignal;
}

/** A folder inside the folder being listed. */
export interface FolderEntry {
  name: string;
  /** Absolute path on the daemon's machine. */
  path: string;
  /** True when the folder holds a `.git` entry. */
  is_repo: boolean;
}

export interface FolderCrumb {
  name: string;
  path: string;
}

/** A starting point for browsing: the home folder, a drive or a mounted volume. */
export interface FolderPlace {
  label: string;
  path: string;
}

/**
 * The folders inside one folder on the daemon's machine. Folders only: a
 * listing never names a file. Paths arrive ready to use, so the UI never
 * splits or joins one and works the same against a Windows daemon.
 */
export interface FolderListing {
  path: string;
  /** null at the root of a disk. */
  parent: string | null;
  /** From the root down to `path`. */
  crumbs: FolderCrumb[];
  entries: FolderEntry[];
  /** True when the folder has more subfolders than the daemon lists. */
  truncated: boolean;
  places: FolderPlace[];
}
