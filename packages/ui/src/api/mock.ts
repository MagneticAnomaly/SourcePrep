import type {
  ApiClient,
  ApplyVendorProposalsRequest,
  ApplyVendorProposalsResponse,
  HealthResponse,
  RebuildDiscardResult,
  RebuildRollbackPreview,
  RebuildRollbackResult,
  VendorScanResult,
} from './client';
import type { FolderListing, NativeFolderPickOptions, NativeFolderPickResult, PipelinePauseResult, PipelineResumeResult } from '../types';
import { ApiClientError } from './errors';

const MOCK_PROJECT = {
  id: 'proj_mock_001',
  name: 'Demo Project',
  path: '/mock/demo-project',
  mode: 'standalone' as const,
  created_at: '2026-01-15T10:00:00Z',
  updated_at: '2026-02-10T14:30:00Z',
};

const MOCK_STATUS = {
  building: false,
  stale: false,
  index: {
    exists: true,
    total_chunks: 1234,
    embedding_dim: 768,
    embedding_model: 'nomic-embed-text',
    last_build_at: '2026-02-10T12:00:00Z',
    last_error: null,
  },
  trace: {
    enabled: true,
    exists: true,
    building: false,
    node_count: 456,
    edge_count: 789,
    last_build_at: '2026-02-10T12:05:00Z',
    last_error: null,
  },
  watch: {
    enabled: false,
    state: 'disabled',
  },
};

/** A small pretend disk for the folder browser in Storybook: folder to subfolders. */
const MOCK_HOME = '/Users/dev';
const MOCK_FOLDERS: Record<string, string[]> = {
  '/': ['Applications', 'Users', 'Volumes'],
  '/Users': ['dev'],
  '/Users/dev': ['.config', 'code', 'Documents', 'Downloads'],
  '/Users/dev/code': ['demo-project', 'notes', 'website'],
  '/Users/dev/code/demo-project': ['.git', 'docs', 'src', 'tests'],
  '/Users/dev/code/website': ['.git', 'public', 'src'],
  '/Volumes': ['Fast Disk'],
  '/Volumes/Fast Disk': ['indexes', 'repos'],
};

function mockParent(path: string): string | null {
  if (path === '/') return null;
  return path.slice(0, path.lastIndexOf('/')) || '/';
}

export class MockApiClient implements ApiClient {
  public readonly baseUrl = 'mock://local';

  // mock barrier state lifecycle — starts active so Storybook demos
  // render BarrierIndicator by default; `clearResetBarrier` flips it off and
  // subsequent `getPipelineHealth` / status calls reflect the change.
  private _barrierActive = true;
  private _barrierWrittenAt: number | null = Date.now() / 1000 - 120;
  private _barrierReason: string | null = 'enrichment_reset';

  async getHealth(): Promise<HealthResponse> {
    return { status: 'ok', version: '0.1.0-mock' };
  }

  async pickFolder(_opts?: NativeFolderPickOptions): Promise<NativeFolderPickResult> {
    return { supported: false, cancelled: false, path: null };
  }

  async listFolders(path?: string, opts?: { showHidden?: boolean }): Promise<FolderListing> {
    const typed = (path ?? '').trim();
    const target = typed ? typed.replace(/\/+$/, '') || '/' : MOCK_HOME;
    const parent = mockParent(target);
    const name = target.slice(target.lastIndexOf('/') + 1);
    const known = target in MOCK_FOLDERS || (parent !== null && MOCK_FOLDERS[parent]?.includes(name));
    if (!known) {
      throw new ApiClientError(`'${target}' does not exist.`, { status: 404, code: 'PATH_NOT_FOUND' });
    }
    const join = (child: string) => (target === '/' ? `/${child}` : `${target}/${child}`);
    const crumbs = [{ name: '/', path: '/' }];
    for (const part of target.split('/').filter(Boolean)) {
      const last = crumbs[crumbs.length - 1].path;
      crumbs.push({ name: part, path: last === '/' ? `/${part}` : `${last}/${part}` });
    }
    return {
      path: target,
      parent,
      crumbs,
      entries: (MOCK_FOLDERS[target] ?? [])
        .filter((child) => opts?.showHidden || !child.startsWith('.'))
        .map((child) => ({
          name: child,
          path: join(child),
          is_repo: MOCK_FOLDERS[join(child)]?.includes('.git') ?? false,
        })),
      truncated: false,
      places: [
        { label: 'Home', path: MOCK_HOME },
        { label: 'Fast Disk', path: '/Volumes/Fast Disk' },
      ],
    };
  }

  async listProjects(): Promise<any> {
    return { projects: [MOCK_PROJECT], total: 1 };
  }

  async createProject(): Promise<any> {
    return { project: { ...MOCK_PROJECT, id: `proj_mock_${Date.now()}` } };
  }

  async getProject(): Promise<any> {
    return { project: MOCK_PROJECT };
  }

  async updateProject(): Promise<any> {
    return { project: MOCK_PROJECT };
  }

  async deleteProject(): Promise<any> {
    return { removed: true, purged: false };
  }

  async archiveProject(): Promise<any> {
    return { project: MOCK_PROJECT };
  }

  async unarchiveProject(): Promise<any> {
    return { project: MOCK_PROJECT };
  }

  async getProjectStatus(): Promise<any> {
    return MOCK_STATUS;
  }

  async syncNow(): Promise<any> {
    return {
      enabled: false,
      last_sync_at: null,
      last_sync_commit: '',
      remote_version: null,
      remote_timestamp: null,
      is_syncing: false,
      behind_minutes: null,
      error: null,
    };
  }

  async buildProject(): Promise<any> {
    return { started: true, building: true, build_id: 'build_mock_001' };
  }

  // ── Archeology (Plan 2026-09-08) ───────────────────────────

  async getArcheologyPreflight(): Promise<any> {
    return {
      clusters: [],
      largest_prompt_tokens: 0,
      total_input_tokens: 0,
      total_output_tokens: 0,
      window_tokens: null,
      fits: false,
      reason: 'Mock client: no tree measured.',
      resolution: 1,
      locality: { required: false, satisfied: true, detail: '', tasks: [] },
      endpoint: null,
    };
  }

  async runArcheology(): Promise<any> {
    return { started: false, clusters: 0, token_ceiling: 0, estimated_input_tokens: 0 };
  }

  async getArcheologySnapshot(): Promise<any> {
    return { dossiers: [], protocols: [], audit: null, manifest: {}, stale: false };
  }

  async discardArcheology(): Promise<any> {
    return { removed: [] };
  }

  async search(): Promise<any> {
    return {
      results: [
        {
          chunk_id: 'chunk_mock_001',
          source_path: 'src/main.py',
          span: { start_line: 10, end_line: 25 },
          preview: 'def main():\n    """Main entry point for the application."""\n    ...',
          score: 0.92,
        },
        {
          chunk_id: 'chunk_mock_002',
          source_path: 'src/utils.py',
          span: { start_line: 45, end_line: 60 },
          preview: 'def process_data(input):\n    """Process input data and return results."""\n    ...',
          score: 0.85,
        },
      ],
    };
  }

  async assembleContext(): Promise<any> {
    return {
      context: '# Context for your query\n\n## src/main.py:10-25\n```python\ndef main():\n    """Main entry point."""\n    app = create_app()\n    app.run()\n```\n\n## src/utils.py:45-60\n```python\ndef process_data(input):\n    return transform(input)\n```',
      chunks: [],
      total_chars: 256,
      estimated_tokens: 64,
    };
  }

  async getTraceStatus(): Promise<any> {
    return MOCK_STATUS.trace;
  }

  async getProjectRoots(): Promise<any> {
    return { roots: ['/mock/demo-project'] };
  }

  async getProjectFileContent(_projectId: string, path: string): Promise<{ content: string; path: string; size: number }> {
    return { content: '// Mock content', path, size: 100 };
  }

  async detectStack(_projectId: string): Promise<{ recommended_globs: string[]; detected_presets: string[]; all_presets: Record<string, string[]> }> {
    await new Promise(resolve => setTimeout(resolve, 500));
    return {
      recommended_globs: ['**/*.ts', '**/*.tsx', '**/*.js', '**/*.json'],
      detected_presets: ['Web (JS/TS)'],
      all_presets: {
        "Web (JS/TS)": ["**/*.js", "**/*.jsx", "**/*.ts", "**/*.tsx", "**/*.html", "**/*.css", "**/*.json"],
        "Python": ["**/*.py", "**/*.ipynb"],
      }
    };
  }

  async startWatch(): Promise<any> {
    return { enabled: true, status: { enabled: true, state: 'idle', debounce_ms: 5000 } };
  }

  async stopWatch(): Promise<any> {
    return { enabled: false };
  }

  async getWatchStatus(): Promise<any> {
    return { enabled: false, state: 'disabled', debounce_ms: 5000, stale: false, pending: false };
  }

  async getLLMStatus(): Promise<any> {
    return {
      ollama: { url: 'http://localhost:11434', connected: true, models: ['nomic-embed-text'] },
    };
  }

  async testLLMConnectivity(): Promise<{ ollama: { connected: boolean } }> {
    return { ollama: { connected: true } };
  }

  async getProjectFiles(): Promise<any> {
    return {
      path: '/mock/demo-project',
      tree: [
        { name: 'src', type: 'folder', children: [{ name: 'main.py', type: 'file' }] },
        { name: 'README.md', type: 'file' },
      ],
    };
  }

  async getPathWeights(): Promise<any> {
    return { path_weights: { 'src/': 1.5, 'docs/': 0.5 } };
  }

  async updatePathWeights(): Promise<any> {
    return { path_weights: {} };
  }

  async searchTrace(): Promise<any> {
    return { nodes: [] };
  }

  async getTraceNode(): Promise<any> {
    return { node: { id: 'node_mock', kind: 'symbol', name: 'main' }, in_degree: 0, out_degree: 2 };
  }

  async getTraceNeighbors(): Promise<any> {
    return { nodes: [], edges: [] };
  }

  async buildTrace(): Promise<any> {
    return { started: true, building: true };
  }

  async getTraceCoverage(): Promise<any> {
    return {
      summary: { total_files: 10, traced_files: 8, untraced_files: 2, stale_files: 0, coverage_pct: 80 },
      untraced: [],
      stale: [],
      excluded: [],
    };
  }

  async getTraceCoverageSummary(): Promise<any> {
    return {
      summary: { total_files: 10, traced_files: 8, untraced_files: 2, stale_files: 0, coverage_pct: 80 },
      building: false,
    };
  }

  async updateTraceIgnore(): Promise<any> {
    return { success: true };
  }

  async getLicense(): Promise<any> {
    return {
      license: { tier: 'free', valid: true, email: null, expires_at: null, seats: 1, features: [] },
      features: { auto_rebuild: false, trace_index: true, mcp_tools: true },
    };
  }

  async activateLicense(_key: string): Promise<any> {
    return {
      license: { tier: 'pro', valid: true, email: 'user@example.com', expires_at: null, seats: 1, features: [] },
      features: { auto_rebuild: true, trace_index: true, mcp_tools: true },
    };
  }

  async deactivateLicense(): Promise<any> {
    return {
      license: { tier: 'free', valid: true, email: null, expires_at: null, seats: 1, features: [] },
      features: { auto_rebuild: false, trace_index: true, mcp_tools: true },
    };
  }

  async setDevTierOverride(tier: string | null): Promise<any> {
    const t = tier || 'free';
    return {
      license: { tier: t, valid: true, email: null, expires_at: null, seats: 1, features: [] },
      features: { auto_rebuild: t !== 'free', trace_index: true, mcp_tools: true },
    };
  }

  async getGlobalConfig(): Promise<any> {
    return { llm_config: { embedding: { source: 'huggingface' } } };
  }

  async updateGlobalConfig(): Promise<any> {
    return { success: true };
  }

  async updateGlobalConfigWithWarnings(): Promise<any> {
    return { data: { success: true }, warnings: [] };
  }

  async getEmbeddingStatus(): Promise<any> {
    return { available: true, model: 'nomic-embed-text-v1.5', dim: 768, downloaded: true };
  }

  async downloadEmbedding(): Promise<any> {
    return { success: true };
  }

  async getProjectActivity(): Promise<any> {
    return { days: [], totals: { embeddings: 0, trace: 0, builds: 0 } };
  }

  async getProjectCoverage(): Promise<any> {
    return { summary: { total_files: 10, indexed_files: 8, coverage_pct: 80 }, tree: [] };
  }

  async testLLMEndpoint(): Promise<any> {
    return { success: true, message: 'Connection successful' };
  }

  async fetchLLMModels(): Promise<any> {
    return { models: ['nomic-embed-text', 'llama3.2:3b', 'mistral:7b'] };
  }

  async testLLMModel(): Promise<any> {
    return { success: true, message: 'Model ready', model_status: 'ready' };
  }

  async getModelStatus(): Promise<any> {
    return { status: 'ready', loaded: true };
  }

  async getLLMSlotsStatus(): Promise<any> {
    return {
      assignment_mode: 'structured',
      running_task_id: null,
      embedding: { configured: false, status: 'not_configured' },
      small_model: { configured: false, status: 'not_configured' },
      large_model: { configured: false, status: 'not_configured' },
      code_model: { configured: false, status: 'not_configured' },
    };
  }

  async switchAssignmentMode(): Promise<any> {
    return { success: true, old_mode: 'structured', new_mode: 'mapped', unloaded_models: [], kept_models: [] };
  }

  async getAugmentStatus(): Promise<any> {
    return {
      enabled: false,
      total_nodes: 0,
      augmented_nodes: 0,
      validated_nodes: 0,
      avg_confidence: 0,
      low_confidence_count: 0,
    };
  }

  async runAugmentation(): Promise<any> {
    return { started: true, task_id: 'mock_augment_1' };
  }

  async getDeepAnalysisStatus(): Promise<any> {
    return {
      queue_size: 0,
      avg_confidence: 0,
      running: false,
    };
  }

  async runDeepAnalysis(): Promise<any> {
    return { started: true, task_id: 'mock_deep_1' };
  }

  async cancelDeepAnalysis(): Promise<any> {
    return { cancelled: true };
  }

  async destroyIndex(): Promise<any> {
    return { deleted: [], errors: [] };
  }

  async destroyEnrichmentFull(): Promise<any> {
    return { deleted: [], errors: [] };
  }

  async destroyFinalizeFull(): Promise<any> {
    return { deleted: [], errors: [] };
  }

  async destroyCodeIndex(): Promise<any> {
    return { deleted: [], errors: [] };
  }

  async destroyAtlas(): Promise<any> {
    return { deleted: [], errors: [] };
  }

  async destroyGroupReasoning(): Promise<any> {
    return { deleted: [], errors: [] };
  }

  async destroyDeepEnrichment(): Promise<any> {
    return { deleted: [], errors: [] };
  }

  async validateLicense(): Promise<any> {
    return { validated: true, reason: 'Mock — no validation needed' };
  }

  async getSeatStatus(): Promise<any> {
    return { seats_used: 1, seats_total: 3, tier: 'pro', email: 'user@example.com', activations: [] };
  }

  async provisionSeat(email: string): Promise<any> {
    return { provisioned: true, email, message: `Seat invitation sent to ${email}`, status: 'invited' };
  }

  async getBatchEstimate(): Promise<any> {
    return {
      slots: {},
      file_count: 0,
      estimated_calls: {},
    };
  }

  async getSecurityHealth(): Promise<any> {
    return {
      score: 14, total: 16, status: 'warnings',
      checks: [
        { name: 'Network Security', status: 'pass', issues: [], details: {} },
        { name: 'Daemon Authentication', status: 'warn', issues: ['No auth token set (localhost only)'], details: {} },
        { name: 'CORS Configuration', status: 'pass', issues: [], details: {} },
        { name: 'License Verification', status: 'pass', issues: [], details: {} },
        { name: 'Dev Mode Detection', status: 'warn', issues: ['PREP_DEV_MODE=1 active'], details: {} },
        { name: 'DLP Compliance', status: 'pass', issues: [], details: {} },
        { name: 'Content Sanitization', status: 'pass', issues: [], details: {} },
        { name: 'S3 Endpoint Security', status: 'pass', issues: [], details: {} },
        { name: 'Index Integrity', status: 'pass', issues: [], details: {} },
        { name: 'API Key Hygiene', status: 'pass', issues: [], details: {} },
        { name: 'MCP Rate Limiting', status: 'pass', issues: [], details: {} },
        { name: 'Secrets & Credentials', status: 'pass', issues: [], details: {} },
        { name: 'Config Drift', status: 'pass', issues: [], details: {} },
        { name: 'Secret Detection Coverage', status: 'pass', issues: [], details: { builtin_patterns: 11 } },
        { name: 'Data Exposure Summary', status: 'pass', issues: [], details: {} },
        { name: 'Unicode Injection Scan', status: 'pass', issues: [], details: {} },
      ],
    };
  }

  async getSecurityEvents(): Promise<any[]> {
    return [];
  }

  async exportSecurityReport(): Promise<any> {
    return { generated_at: Date.now() / 1000, health: {}, recent_events: [], event_count: 0 };
  }

  async exportAuditLog(): Promise<any> {
    return { format: 'json', events: [], count: 0 };
  }

  async getAdminPolicy(): Promise<any> {
    return {
      provider: { allowed_providers: [], blocked_providers: [], allow_local_providers: true, allow_user_endpoints: true, allow_user_api_keys: true, locked_endpoints: [] },
      model: { allowed_models: [], blocked_models: [], require_approved_models: false, allow_any_local_model: true, slot_overrides: {} },
      data: { never_send_globs: [], redact_patterns: [], block_unapproved_cloud: false, allowed_destinations: [] },
      sync: { require_s3_https: true, allowed_s3_endpoints: [] },
      network: { block_metadata_endpoints: true, allowed_ports: [] },
      budgets: { monthly_token_limit: 0, monthly_cost_limit_usd: 0, alert_threshold_percent: 0.8 },
      enforcement_mode: 'suggest',
    };
  }

  async getEpistemicStatus(): Promise<any> {
    return { enabled: false, enriched_nodes: 0, avg_confidence: 0, running: false };
  }

  async runEpistemic(): Promise<any> {
    return { started: true, task_id: 'mock_epistemic_1' };
  }

  async getModuleStatus(): Promise<any> {
    return { enabled: false, module_count: 0, total_files_clustered: 0, running: false };
  }

  async runModuleSynthesis(): Promise<any> {
    return { started: true, task_id: 'mock_cluster_1' };
  }

  async getDeepeningStatus(): Promise<any> {
    return { running: false, total_scored: 0, settled_count: 0, settled_ratio: 0, avg_score: 0 };
  }

  async runDeepening(): Promise<any> {
    return { started: true, task_id: 'mock_deepening_1' };
  }

  // ── Knowledge Embedding ─────────────────────────────────────

  async getKnowledgeStatus(): Promise<any> {
    return {
      enabled: false,
      running: false,
      chunks_embedded: 0,
      last_run_at: null,
    };
  }

  async runKnowledgeBuild(): Promise<any> {
    return { started: true, building: true };
  }

  // ── Pipeline Orchestrator ──────────────────────────────────

  async runPipelineFast(
    _projectId: string,
    opts: { force_from_start?: boolean } = {},
  ): Promise<{ started: boolean; group: string; force_from_start?: boolean }> {
    return { started: true, group: 'fast', force_from_start: !!opts.force_from_start };
  }

  async runPipelineDeep(
    _projectId: string,
    opts: { force_from_start?: boolean } = {},
  ): Promise<{ started: boolean; group: string; force_from_start?: boolean }> {
    return { started: true, group: 'deep', force_from_start: !!opts.force_from_start };
  }

  async runPipelineFinalize(_projectId: string, _opts: { force?: boolean } = {}): Promise<{ started: boolean; group: string }> {
    return { started: true, group: 'finalize' };
  }

  async runPipelineAll(): Promise<any> {
    return { started: true, group: 'all' };
  }

  async rebuildPipeline(): Promise<any> {
    return { started: true, group: 'all', mode: 'rebuild' };
  }

  async rebuildPipelineStop(
    _projectId: string,
  ): Promise<{ stopped: boolean; was_active: boolean; cancelled: boolean }> {
    return { stopped: true, was_active: false, cancelled: false };
  }

  async rebuildRollbackPreview(_projectId: string): Promise<RebuildRollbackPreview> {
    return {
      attempt_id: 'mock-attempt', files: ['trace_manifest.json'], conflicts: [],
      missing_evidence: [], missing_checkpoint: false, rerun_stages: [],
      to_restore: ['trace_manifest.json'], in_flight: [],
    };
  }

  async confirmRebuildRollback(_projectId: string, _attemptId: string): Promise<{
    stopped: boolean;
    rollback: RebuildRollbackResult;
  }> {
    return {
      stopped: true,
      rollback: {
        restored: ['trace_manifest.json'], preserved_conflicts: [], missing_evidence: [],
        restore_failures: [], rerun_stages: [], barrier_cleared: true, complete: true,
      },
    };
  }

  async discardRebuildAttempt(_projectId: string, _attemptId: string): Promise<RebuildDiscardResult> {
    return { stopped: true, discarded: true, barrier_cleared: true, rerun_stages: [] };
  }

  async getLastRebuildDuration(
    _projectId: string,
  ): Promise<{ sync: number | null; enrichment: number | null; all: number | null }> {
    return { sync: null, enrichment: null, all: null };
  }

  async getPipelineStatus(): Promise<any> {
    return { running: false, group: null, stage: null, progress: null };
  }

  async cancelPipeline(): Promise<any> {
    return { cancelled: true, group: 'all' };
  }

  async pausePipeline(_projectId: string, _group: string): Promise<PipelinePauseResult> {
    return { paused: true, group: _group };
  }

  async resumePipeline(_projectId: string, _group: string): Promise<PipelineResumeResult> {
    return { resumed: true, group: _group };
  }

  async swapPipelineModel(_projectId: string, _group: string): Promise<{ swapped: boolean; paused_at_stage: string; resumed: boolean }> {
    return { swapped: true, paused_at_stage: 'enrichment', resumed: true };
  }

  async getPipelineBudget(): Promise<any> {
    return { tokens_used: 0, max_tokens: 0, window_minutes: 5, remaining: -1, window_resets_in: 0 };
  }

  // ── Pipeline Crash Protection (Phase 25) ───────────────────────

  async getCrashedRuns(_projectId?: string): Promise<{ crashed_runs: any[]; count: number }> {
    return { crashed_runs: [], count: 0 };
  }

  async resumeCrashedRun(runId: string): Promise<{ resumed: boolean; run_id: string }> {
    return { resumed: true, run_id: runId };
  }

  async discardCrashedRun(runId: string): Promise<{ discarded: boolean; run_id: string }> {
    return { discarded: true, run_id: runId };
  }

  // ── Pipeline Provenance (Phase 49) ─────────────────────────────

  async getPipelineProvenance(_projectId: string): Promise<import('../types').PipelineProvenance> {
    return {
      current_data: {
        'trace_nodes.jsonl': { stage_id: 'structural', generated_at: new Date(Date.now() - 86400000 * 3).toISOString(), age_days: 3, elapsed_seconds: 0.4, prep_version: '0.9.0' },
        'trace_augmented.jsonl': { stage_id: 'catalogue', model: 'qwen3:14b', provider: 'ollama', generated_at: new Date(Date.now() - 86400000 * 3).toISOString(), age_days: 3, elapsed_seconds: 151, prep_version: '0.9.0', quality: { avg_confidence: 0.87, success_rate: 0.992, total_items: 247 } },
        'trace_epistemic.jsonl': { stage_id: 'enrichment', model: 'qwen3.5-27b', provider: 'ollama', generated_at: new Date(Date.now() - 86400000 * 3).toISOString(), age_days: 3, elapsed_seconds: 248, prep_version: '0.9.0', quality: { avg_confidence: 0.91, success_rate: 1.0, total_items: 247 } },
        'trace_modules.jsonl': { stage_id: 'clustering', model: 'qwen3.5-27b', provider: 'ollama', generated_at: new Date(Date.now() - 86400000 * 3).toISOString(), age_days: 3, elapsed_seconds: 45, prep_version: '0.9.0' },
      },
      oldest_data_age_days: 3,
      staleness_warning: false,
    };
  }

  // ── Codebase Atlas (Phase 29) ──────────────────────────────────

  async getAtlas(_projectId: string, role?: string): Promise<import('../types').AtlasStatus> {
    const now = new Date().toISOString();
    const base: import('../types').AtlasStatus = {
      exists: true,
      content: 'Python/TypeScript monorepo. Core engine (src/prep/core/) handles indexing, embedding, and search. API layer (src/prep/api/) exposes FastAPI endpoints. Dashboard (packages/ui/) is a React + Tremor app. MCP server (src/prep/mcp_server.py) bridges AI tools. Enrichment pipeline: trace → augment → validate → enrich → cluster → atlas → deepen → knowledge.',
      mode: 'structural',
      model: 'structural',
      generated_at: now,
      file_count: 547,
      module_count: 8,
      char_count: 312,
      stale: false,
      segmented: true,
      segments: [
        { segment_id: 'seg_src_prep', segment_name: 'src/prep', dir_path: 'src/prep', file_count: 323, char_count: 2100, mode: 'structural', generated_at: now, stale: false },
        { segment_id: 'seg_packages_ui', segment_name: 'packages/ui', dir_path: 'packages/ui', file_count: 291, char_count: 1800, mode: 'structural', generated_at: now, stale: false },
        { segment_id: 'seg_websites', segment_name: 'websites', dir_path: 'websites', file_count: 73, char_count: 800, mode: 'structural', generated_at: now, stale: false },
      ],
    };
    if (role) {
      const storage = this._mockRoleOverrides.get(_projectId) || new Map();
      const override = storage.get(role) || null;
      const defaultMaxChars = role === 'ceo' ? 1500 : role === 'architect' ? 2500 : 4000;
      const maxChars = override?.max_chars ?? defaultMaxChars;
      return {
        ...base,
        role,
        role_atlas: `[${role} View]\n\nMock role-filtered projection (${maxChars} char budget). Real backend selects files scored against the role vector.`,
        role_atlas_chars: 120,
        applied_role: {
          role_id: role,
          display_name: role.charAt(0).toUpperCase() + role.slice(1),
          layer_weights: { presentation: 0.5, business_logic: 0.9, data: 0.7, infrastructure: 0.4, configuration: 0.4, testing: 0.5, documentation: 0.3, build: 0.3, unknown: 0.2 },
          domain_affinity: ['architecture', 'pipeline'],
          centrality_weight: 0.4,
          detail_level: 0.8,
          max_chars: maxChars,
        },
        override: override,
      };
    }
    return base;
  }

  async runPipelineStage(
    _projectId: string,
    stageId: string,
    _opts: { force?: boolean } = {},
  ): Promise<{ started: boolean; group: string }> {
    return { started: true, group: stageId };
  }

  // ── Built-in Roles ─────────────────────────────────

  async listBuiltinRoles() {
    const roles: import('../types').RoleVectorPayload[] = [
      { role_id: 'architect', display_name: 'Software Architect', layer_weights: { business_logic: 0.9, infrastructure: 0.7 }, domain_affinity: ['architecture'], centrality_weight: 0.85, detail_level: 0.6, max_chars: 3000 },
      { role_id: 'ceo', display_name: 'CEO', layer_weights: { business_logic: 0.7, documentation: 0.8 }, domain_affinity: ['strategy'], centrality_weight: 0.9, detail_level: 0.2, max_chars: 1500 },
      { role_id: 'cto', display_name: 'CTO', layer_weights: { business_logic: 0.8, infrastructure: 0.7 }, domain_affinity: ['architecture'], centrality_weight: 0.85, detail_level: 0.4, max_chars: 2500 },
      { role_id: 'engineering', display_name: 'Software Engineer', layer_weights: { business_logic: 0.9, data: 0.7 }, domain_affinity: ['pipeline'], centrality_weight: 0.4, detail_level: 0.8, max_chars: 4000 },
      { role_id: 'security', display_name: 'Security', layer_weights: { business_logic: 0.7, infrastructure: 0.6 }, domain_affinity: ['security'], centrality_weight: 0.6, detail_level: 0.7, max_chars: 3500 },
    ];
    return { roles, count: roles.length };
  }

  // ── Role Overrides ─────────────────────────────────

  // Keyed by projectId → role → override; lives on the instance so tests
  // or Storybook can mutate between renders.
  private _mockRoleOverrides: Map<string, Map<string, import('../types').RoleOverride>> = new Map();

  async listRoleOverrides(projectId: string) {
    const perRole = this._mockRoleOverrides.get(projectId);
    const overrides = perRole ? Array.from(perRole.values()) : [];
    return { overrides, count: overrides.length };
  }

  async getRoleOverride(projectId: string, roleId: string) {
    const override = this._mockRoleOverrides.get(projectId)?.get(roleId) || null;
    return { override };
  }

  async putRoleOverride(projectId: string, roleId: string, body: { max_chars?: number | null }) {
    const perRole = this._mockRoleOverrides.get(projectId) || new Map();
    const existing = perRole.get(roleId) || {
      role_id: roleId,
      pinned_concept_ids: [],
      updated_at: Date.now() / 1000,
    };
    const next: import('../types').RoleOverride = {
      ...existing,
      max_chars: body.max_chars ?? existing.max_chars,
      updated_at: Date.now() / 1000,
    };
    perRole.set(roleId, next);
    this._mockRoleOverrides.set(projectId, perRole);
    return { override: next };
  }

  async deleteRoleOverride(projectId: string, roleId: string) {
    const perRole = this._mockRoleOverrides.get(projectId);
    const deleted = perRole?.delete(roleId) ?? false;
    return { deleted };
  }

  async pinConceptToRole(projectId: string, roleId: string, conceptId: string) {
    const perRole = this._mockRoleOverrides.get(projectId) || new Map();
    const existing = perRole.get(roleId) || {
      role_id: roleId,
      pinned_concept_ids: [],
      updated_at: Date.now() / 1000,
    };
    if (!existing.pinned_concept_ids.includes(conceptId)) {
      existing.pinned_concept_ids = [...existing.pinned_concept_ids, conceptId];
    }
    existing.updated_at = Date.now() / 1000;
    perRole.set(roleId, existing);
    this._mockRoleOverrides.set(projectId, perRole);
    return { pinned_concept_ids: existing.pinned_concept_ids };
  }

  async unpinConceptFromRole(projectId: string, roleId: string, conceptId: string) {
    const perRole = this._mockRoleOverrides.get(projectId);
    const existing = perRole?.get(roleId);
    if (!existing) return { pinned_concept_ids: [] };
    existing.pinned_concept_ids = existing.pinned_concept_ids.filter(id => id !== conceptId);
    return { pinned_concept_ids: existing.pinned_concept_ids };
  }

  async getRolesPinningConcept(projectId: string, conceptId: string) {
    const perRole = this._mockRoleOverrides.get(projectId);
    if (!perRole) return { role_ids: [], count: 0 };
    const roles: string[] = [];
    for (const [roleId, override] of perRole) {
      if (override.pinned_concept_ids.includes(conceptId)) {
        roles.push(roleId);
      }
    }
    roles.sort();
    return { role_ids: roles, count: roles.length };
  }

  // ── Settings Store ────────────────────────────────────────

  async getSettings(): Promise<Record<string, any>> {
    return {};
  }

  async getSetting(_key: string): Promise<{ key: string; value: any }> {
    return { key: _key, value: null };
  }

  async setSetting(_key: string, _value: any): Promise<{ key: string; value: any }> {
    return { key: _key, value: _value };
  }

  async deleteSetting(_key: string): Promise<{ key: string; deleted: boolean }> {
    return { key: _key, deleted: true };
  }

  async getPipelineConfig(): Promise<any> {
    return { llm_concurrency: 1, fast_sync: { auto: true }, deep_enrichment: { mode: 'manual' }, budgets: {} };
  }

  async updatePipelineConfig(): Promise<any> {
    return { success: true };
  }

  async getProjectSettings(): Promise<Record<string, any>> {
    return {};
  }

  async setProjectSetting(_projectId: string, _key: string, _value: any): Promise<{ key: string; value: any }> {
    return { key: _key, value: _value };
  }

  // ── Advanced Config ──────────────────────────────────────

  async getAdvancedConfig(): Promise<import('../types').AdvancedConfig> {
    return {
      checkpoint_interval: 500,
      min_edge_confidence: 0.5,
      chunk_max_chars: 2000,
      chunk_overlap_chars: 200,
      md_chunk_max_chars: 1800,
      md_chunk_min_chars: 350,
    };
  }

  async updateAdvancedConfig(config: Partial<import('../types').AdvancedConfig>): Promise<import('../types').AdvancedConfig> {
    return { checkpoint_interval: 500, min_edge_confidence: 0.5, chunk_max_chars: 2000, chunk_overlap_chars: 200, md_chunk_max_chars: 1800, md_chunk_min_chars: 350, ...config };
  }

  // ── Compute Nodes (Phase 45D) ────────────────────────────

  async getComputeNodes(): Promise<{ nodes: import('../types').ComputeNode[]; count: number }> {
    const nodes = [{ id: 'node_mock1', name: 'Local Machine', type: 'local' as const, max_concurrent: 1, endpoint_ids: [] }];
    return { nodes, count: nodes.length };
  }

  async createComputeNode(node: Omit<import('../types').ComputeNode, 'id'>): Promise<import('../types').ComputeNode> {
    return { id: `node_${Date.now()}`, ...node };
  }

  async updateComputeNode(_nodeId: string, updates: Partial<import('../types').ComputeNode>): Promise<import('../types').ComputeNode> {
    return { id: _nodeId, name: 'Updated', type: 'local', max_concurrent: 1, endpoint_ids: [], ...updates };
  }

  async deleteComputeNode(nodeId: string): Promise<{ deleted: string }> {
    return { deleted: nodeId };
  }

  async getComputeNodeStatus(nodeId: string): Promise<import('../types').SchedulerNodeStatus & { node_id: string; name: string }> {
    return { node_id: nodeId, name: 'Local Machine', max_concurrent: 1, current_load: 0, active: {}, queued: [] };
  }

  async getSchedulerStatus(): Promise<import('../types').SchedulerStatus> {
    return { nodes: { '__local__': { max_concurrent: 1, current_load: 0, active: {}, queued: [] } } };
  }

  // ── Scope Orchestrator ────────────────────────────────────

  async getScopeStatus(): Promise<any> {
    return { state: 'idle', files: [], pending: 0 };
  }

  async addScopeFiles(): Promise<any> {
    return { added: 0 };
  }

  async removeScopeFiles(): Promise<any> {
    return { removed: 0 };
  }

  async triggerScopeRebuild(): Promise<any> {
    return { started: true };
  }

  // ── Unified Graph Engine ──────────────────────────────────

  async getGraphEngineStatus(): Promise<any> {
    return {
      stages: {
        trace: { ...MOCK_STATUS.trace, stats: 456 },
        vector: { ...MOCK_STATUS.index, building: false },
        catalogue: {
          enabled: false,
          total_nodes: 0,
          augmented_nodes: 0,
          validated_nodes: 0,
          avg_confidence: 0,
          low_confidence_count: 0,
        },
        validation: {
          enabled: true,
          inferred_edges: 120,
          validated_edges: 100,
        },
        epistemic: {
          enabled: false,
          enriched_nodes: 0,
          avg_confidence: 0,
          running: false,
        },
        clustering: {
          enabled: false,
          module_count: 0,
          total_files_clustered: 0,
          running: false,
        },
        knowledge: {
          enabled: false,
          running: false,
          chunks_embedded: 0,
          last_run_at: null,
          building: false,
        },
      },
      deepening: {
        running: false,
        total_scored: 0,
        settled_count: 0,
        settled_ratio: 0,
        avg_score: 0,
      },
      global_running: false,
    };
  }
  async getIncludedPaths(_projectId: string): Promise<{ included_paths: string[] }> {
    return { included_paths: [] };
  }

  async updateIncludedPaths(_projectId: string, includedPaths: string[]): Promise<{ included_paths: string[] }> {
    return { included_paths: includedPaths };
  }

  // AutoAudit (triggerAudit removed)
  async getAuditStatus(_projectId: string): Promise<import('../types').AuditStatus> {
    return { running: false, error: null, has_results: false };
  }
  async getAuditFindings(_projectId: string, _opts?: { severity?: string; category?: string; limit?: number }): Promise<{ finding_count: number; total_finding_count: number; severity_counts: Record<string, number>; findings: import('../types').AuditFinding[] }> {
    return { finding_count: 0, total_finding_count: 0, severity_counts: {}, findings: [] };
  }
  async getAuditReports(_projectId: string): Promise<{ reports: import('../types').AuditReport[] }> {
    return { reports: [] };
  }
  async getAuditReport(_projectId: string, _reportName: string): Promise<{ name: string; content: string; size_bytes: number }> {
    return { name: _reportName, content: '# No report generated yet', size_bytes: 0 };
  }

  async getSpaghettiScores(_projectId: string, _opts?: { tab?: string; limit?: number; refresh?: boolean }): Promise<import('../types').SpaghettiResult> {
    return { file_count: 0, scored_count: 0, severity_counts: {}, duration_ms: 0, tab: _opts?.tab ?? 'worst', files: [] };
  }

  async getTokenUsage(_projectId: string, _since?: number): Promise<{ usage: Record<string, import('../types').TaskTokenUsage> }> {
    return { usage: {} };
  }

  // Goalposts (Phase 57)
  async getGoalposts(_projectId: string): Promise<import('../types').GoalpostsResponse> {
    return { product_intent: '', proposals: [], questions: [] } as any;
  }
  async triggerGoalpostsGenerate(_projectId: string): Promise<{ status: string; message: string }> {
    return { status: 'ok', message: 'Mock' };
  }
  async updateGoalpostsIntent(_projectId: string, intent: string): Promise<{ product_intent: string }> {
    return { product_intent: intent };
  }
  async updateGoalpostProposal(_projectId: string, proposalId: string, state: 'approved' | 'dismissed'): Promise<{ id: string; state: string }> {
    return { id: proposalId, state };
  }
  async answerGoalpostQuestion(_projectId: string, questionId: string, _answer: string): Promise<{ id: string; answered: boolean }> {
    return { id: questionId, answered: true };
  }

  // Roadmap (Phase 59)
  async getRoadmap(_projectId: string): Promise<import('../types').RoadmapResponse> {
    return {
      generating: false, scanning: false, error: null, north_star: null,
      version: 1, app_ethos: '', nodes: [], questions: [],
      last_generated_at: '', model_used: '', generation_tokens: 0, generation_duration_ms: 0,
      github_sync: null,
    };
  }
  async createRoadmapNode(_projectId: string, _node: any): Promise<{ id: string; tier: string; position: number }> {
    return { id: `RM-mock${Date.now()}`, tier: 'planned', position: 0 };
  }
  async updateRoadmapNode(_projectId: string, nodeId: string, _updates: any): Promise<{ id: string; tier: string; state: string }> {
    return { id: nodeId, tier: 'active', state: 'accepted' };
  }
  async deleteRoadmapNode(_projectId: string, nodeId: string): Promise<{ deleted: string }> {
    return { deleted: nodeId };
  }
  async generateRoadmapProposals(_projectId: string): Promise<{ status: string; message: string }> {
    return { status: 'started', message: 'Mock generation started' };
  }
  async updateRoadmapEthos(_projectId: string, ethos: string): Promise<{ app_ethos: string }> {
    return { app_ethos: ethos };
  }
  async reorderRoadmapNodes(_projectId: string, tier: string, nodeIds: string[]): Promise<{ tier: string; count: number }> {
    return { tier, count: nodeIds.length };
  }
  async scanRoadmapTodos(_projectId: string): Promise<{ status: string; message: string }> {
    return { status: 'started', message: 'Mock TODO scan started' };
  }
  async answerRoadmapQuestion(_projectId: string, questionId: string, _answer: string): Promise<{ id: string; answered: boolean }> {
    return { id: questionId, answered: true };
  }

  // ── Roadmap GitHub + Mining (Phase 59D) ────────────────────────

  async syncGitHub(_projectId: string): Promise<{ status: string; message: string }> {
    return { status: 'started', message: 'Mock GitHub sync started' };
  }

  async getGitHubStatus(_projectId: string): Promise<import('../types').GitHubStatus> {
    return {
      configured: false,
      owner: '',
      repo: '',
      has_project_id: false,
      syncing: false,
      error: null,
      last_sync: null,
    };
  }

  async mineRoadmap(_projectId: string): Promise<{ status: string; message: string }> {
    return { status: 'started', message: 'Mock roadmap mining started' };
  }

  // ── Roadmap Push + Sprint (Phase 59D-2/3/4) ───────────────────

  async pushToGitHub(_projectId: string, nodeIds: string[]): Promise<import('../types').PushGitHubResult> {
    return {
      pushed: nodeIds.length,
      errors: 0,
      results: nodeIds.map(id => ({ node_id: id, issue_number: Math.floor(Math.random() * 100) + 1, url: '', html_url: '' })),
    };
  }

  async getVelocity(_projectId: string): Promise<import('../types').VelocityResponse> {
    return {
      average_velocity: 3.5,
      snapshots: [],
      burndown: [],
      total_completed: 0,
      total_active: 0,
      total_planned: 0,
      total_proposed: 0,
    };
  }

  async suggestSprint(_projectId: string): Promise<import('../types').SprintSuggestion> {
    return {
      sprint_label: 'Sprint 1',
      capacity: 3,
      suggested_nodes: [],
      rationale: 'Mock sprint suggestion — no velocity data available.',
      confidence: 0.0,
      node_details: [],
    };
  }

  async executeNode(_projectId: string, nodeId: string): Promise<{ node_id: string; guidance: string; tokens_used: number; model: string }> {
    return {
      node_id: nodeId,
      guidance: '## Implementation Strategy\n\nThis is a mock response. Connect a real LLM in Settings to get actual implementation guidance.',
      tokens_used: 0,
      model: 'mock',
    };
  }

  // ── Opportunities (Phase 63) ─────────────────────────────────

  async getOpportunities(_projectId: string, _opts?: any): Promise<{ item_count: number; items: any[] }> {
    return { item_count: 0, items: [] };
  }

  async refreshOpportunities(_projectId: string): Promise<{ item_count: number; summary: any; items: any[] }> {
    return { item_count: 0, summary: { total: 0, dismissed: 0, critical: 0, warning: 0, info: 0, last_refresh: null, by_priority: {}, by_category: {}, by_source: {} }, items: [] };
  }

  async getOpportunitiesSummary(_projectId: string): Promise<any> {
    return { total: 0, dismissed: 0, critical: 0, warning: 0, info: 0, last_refresh: null, by_priority: {}, by_category: {}, by_source: {} };
  }

  async dismissOpportunity(_projectId: string, itemId: string): Promise<{ dismissed: string }> {
    return { dismissed: itemId };
  }

  async restoreOpportunity(_projectId: string, itemId: string): Promise<{ restored: string }> {
    return { restored: itemId };
  }

  async exportOpportunities(_projectId: string, _format: string, _opts?: any): Promise<string> {
    return '[]';
  }

  // Agent Operations (Phase 67)
  async getAgentsStatus(_projectId: string) {
    return { hr: { role_count: 0, roles: [] }, researcher: { run_count: 0, latest_run: null }, custodian: { archive_count: 0 } };
  }
  async getHRReadiness(_projectId: string) {
    return { score: 0, ready_for_list: false, ready_for_auto: false, dimensions: {}, missing: ['Run the pipeline first'] };
  }
  async getHRRoster(_projectId: string) {
    return { roles: [] };
  }
  async generateHRRoles(_projectId: string, _mode: string, _roleNames: string[]) {
    return { roles_generated: 0, slugs: [] };
  }
  async auditHRRoles(_projectId: string) {
    return { role_fitness: [], coverage_gaps: [] };
  }
  async runResearcher(_projectId: string, _maxTopics: number) {
    return { plans: [], count: 0 };
  }
  async getResearchHistory(_projectId: string) {
    return { runs: [] };
  }
  async runCustodian(_projectId: string, _dryRun: boolean, _maxFiles: number) {
    return { dry_run: true, branch_name: '', candidate_count: 0, candidates: [] };
  }
  async getCustodianManifest(_projectId: string) {
    return { entries: [] };
  }

  // Architecture Diagram (Phase 71) stubs
  async getArchitectureGraph(_projectId: string, _layerPath?: string, _showOrphans?: boolean) {
    return { exists: false, modules: [], files: [], edges: [], external_refs: [], stats: { total_modules: 0, total_files: 0, total_edges: 0, generated_at: '' } } as any;
  }
  async getArchitectureSummary(_projectId: string) {
    return { exists: false, module_count: 0, file_count: 0, edge_count: 0, note_count: 0, last_edited: null } as any;
  }
  async getArchitectureState(_projectId: string) {
    return { layouts: {}, module_overrides: {} } as any;
  }
  async saveArchitectureState(_projectId: string, _state: any) {
    return { saved: true };
  }
  async listArchitectureNotes(_projectId: string) {
    return [] as any;
  }
  async createArchitectureNote(_projectId: string, _note: any) {
    return { id: 'mock', node_id: '', content: '', note_type: 'comment', author: 'user', color: 'yellow', created_at: '', updated_at: '' } as any;
  }
  async updateArchitectureNote(_projectId: string, _noteId: string, _updates: any) {
    return { id: 'mock', node_id: '', content: '', note_type: 'comment', author: 'user', color: 'yellow', created_at: '', updated_at: '' } as any;
  }
  async deleteArchitectureNote(_projectId: string, _noteId: string) {
    return { deleted: true };
  }

  // Architecture Governance (Phase 71B) — stubs
  async listACRs(_projectId: string) { return []; }
  async createACR(_projectId: string, _acr: any) { return {} as any; }
  async approveACR(_projectId: string, _acrId: string) { return {} as any; }
  async rejectACR(_projectId: string, _acrId: string) { return {} as any; }
  async listIssueLinks(_projectId: string) { return []; }
  async linkIssue(_projectId: string, _nodeId: string, _body: any) { return { linked: true }; }
  async unlinkIssue(_projectId: string, _nodeId: string, _issueId: string) { return { unlinked: true }; }
  async generateBriefing(_projectId: string, _nodeId: string, _scope?: string) { return { briefing: '' }; }

  // Per-stage restore
  async listStageBackups(_projectId: string, stageId: string, _signal?: AbortSignal) {
    return {
      stage_id: stageId,
      backups: [
        {
          snapshot_id: 'golden',
          kind: 'golden' as const,
          branch: null,
          created_at: Date.now() / 1000 - 3600,
          size_bytes: 4321,
          file_count: 1,
          record_count: null,
        },
        {
          snapshot_id: 'main_2026-04-15T12-00-00',
          kind: 'branch' as const,
          branch: 'main',
          created_at: Date.now() / 1000 - 86400,
          size_bytes: 8765,
          file_count: 2,
          record_count: null,
        },
      ],
    };
  }

  async restoreStageFromSnapshot(_projectId: string, stageId: string, snapshotId: string) {
    return {
      restored: true as const,
      stage_id: stageId,
      snapshot_id: snapshotId,
      files_restored: ['atlas_manifest.json'],
    };
  }

  async getPipelineHealth(projectId: string) {
    return {
      project_id: projectId,
      barrier: this._barrierActive
        ? {
            active: true as const,
            age_seconds: this._barrierWrittenAt
              ? Math.max(0, Math.floor(Date.now() / 1000 - this._barrierWrittenAt))
              : 0,
            reason: this._barrierReason ?? undefined,
            written_at: this._barrierWrittenAt ?? undefined,
          }
        : { active: false as const },
      stages: [],
      stuck_runs: 0,
      warnings: this._barrierActive ? ['Barrier active — enrichment blocked'] : [],
    };
  }

  async clearResetBarrier(_projectId: string) {
    const previous = this._barrierReason;
    this._barrierActive = false;
    this._barrierWrittenAt = null;
    this._barrierReason = null;
    return { cleared: true, previous_reason: previous };
  }

  // ── Named Scopes (Phase 120) ──────────────────────────────────

  private _scopes = new Map<string, import('../types').ScopeRecord>();

  async listScopes(projectId: string): Promise<import('../types').ScopesListResponse> {
    const prefix = `${projectId}:`;
    const summaries: import('../types').ScopeSummary[] = [
      {
        id: 'global',
        display_name: 'Global',
        path_count: 0,
        assigned_to_role: null,
      },
      ...Array.from(this._scopes.entries())
        .filter(([k]) => k.startsWith(prefix))
        .map(([, rec]) => ({
          id: rec.id,
          display_name: rec.display_name,
          path_count: rec.paths.length,
          assigned_to_role: rec.assigned_to_role,
        })),
    ];
    return { scopes: summaries };
  }

  async getScope(projectId: string, scopeId: string): Promise<import('../types').ScopeRecord> {
    if (scopeId === 'global') {
      return {
        id: 'global',
        display_name: 'Global',
        paths: [],
        weights: {},
        assigned_to_role: null,
        created_at: '',
        updated_at: '',
      };
    }
    const rec = this._scopes.get(`${projectId}:${scopeId}`);
    if (!rec) throw new Error(`Scope '${scopeId}' not found`);
    return rec;
  }

  async createScope(
    projectId: string,
    body: { display_name: string; paths?: string[]; assigned_to_role?: string | null },
  ): Promise<import('../types').ScopeRecord> {
    const id = body.display_name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '');
    const now = new Date().toISOString();
    const rec: import('../types').ScopeRecord = {
      id,
      display_name: body.display_name,
      paths: body.paths ?? [],
      weights: {},
      assigned_to_role: body.assigned_to_role ?? null,
      created_at: now,
      updated_at: now,
    };
    this._scopes.set(`${projectId}:${id}`, rec);
    return rec;
  }

  async updateScope(
    projectId: string,
    scopeId: string,
    body: { display_name?: string; assigned_to_role?: string | null },
  ): Promise<import('../types').ScopeRecord> {
    const key = `${projectId}:${scopeId}`;
    const rec = this._scopes.get(key);
    if (!rec) throw new Error(`Scope '${scopeId}' not found`);
    const updated: import('../types').ScopeRecord = {
      ...rec,
      display_name: body.display_name ?? rec.display_name,
      assigned_to_role: body.assigned_to_role !== undefined ? body.assigned_to_role : rec.assigned_to_role,
      updated_at: new Date().toISOString(),
    };
    this._scopes.set(key, updated);
    return updated;
  }

  async deleteScope(projectId: string, scopeId: string): Promise<void> {
    this._scopes.delete(`${projectId}:${scopeId}`);
  }

  async addPathsToScope(
    projectId: string,
    scopeId: string,
    paths: string[],
  ): Promise<import('../types').ScopeRecord> {
    if (scopeId === 'global') {
      return this.getScope(projectId, 'global');
    }
    const key = `${projectId}:${scopeId}`;
    const rec = this._scopes.get(key);
    if (!rec) throw new Error(`Scope '${scopeId}' not found`);
    const updated: import('../types').ScopeRecord = {
      ...rec,
      paths: Array.from(new Set([...rec.paths, ...paths])).sort(),
      updated_at: new Date().toISOString(),
    };
    this._scopes.set(key, updated);
    return updated;
  }

  async removePathsFromScope(
    projectId: string,
    scopeId: string,
    paths: string[],
  ): Promise<import('../types').ScopeRecord> {
    if (scopeId === 'global') {
      return this.getScope(projectId, 'global');
    }
    const key = `${projectId}:${scopeId}`;
    const rec = this._scopes.get(key);
    if (!rec) throw new Error(`Scope '${scopeId}' not found`);
    const pathSet = new Set(paths);
    const updated: import('../types').ScopeRecord = {
      ...rec,
      paths: rec.paths.filter(p => !pathSet.has(p)),
      updated_at: new Date().toISOString(),
    };
    this._scopes.set(key, updated);
    return updated;
  }

  // ── Vendor scan ────────────────────────────────────────────

  async getVendorScan(_projectId: string): Promise<VendorScanResult> {
    return { auto_excluded: [], proposed: [], gitignore_gaps: [], scanned_at: 0, status: 'pending', error: null };
  }

  async rescanVendor(_projectId: string): Promise<VendorScanResult> {
    return { auto_excluded: [], proposed: [], gitignore_gaps: [], scanned_at: Date.now() / 1000, status: 'complete', error: null };
  }

  async applyVendorProposals(
    _projectId: string,
    _req: ApplyVendorProposalsRequest,
  ): Promise<ApplyVendorProposalsResponse> {
    return { config: {}, dismissed_proposals: _req.dismiss };
  }
}

export const createMockApiClient = (): ApiClient => new MockApiClient();
