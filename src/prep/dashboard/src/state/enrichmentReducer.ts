import type {
  InferredEdgesStatus,
  AugmentationStatus,
  EpistemicStatus,
  ModuleStatus,
  DeepeningStatus,
  KnowledgeEmbeddingStatus,
  AtlasStatus,
  RulesStatus,
  ConceptsStatus,
  AuditPipelineStatus,
  AntibodiesStatus,
  ArcheologyStatus,
  PipelineGroupRuns,
  PipelineLastRuns,
} from '@prep/ui'

// ── State ─────────────────────────────────────────────────────

export interface EnrichmentState {
  inferredEdgesStatus: InferredEdgesStatus
  inferredEdgesRunning: boolean
  augmentationStatus: AugmentationStatus
  augmenting: boolean
  validating: boolean
  epistemicStatus: EpistemicStatus
  epistemicRunning: boolean
  moduleStatus: ModuleStatus
  clusterRunning: boolean
  atlasStatus: AtlasStatus | null
  atlasRunning: boolean
  deepeningStatus: DeepeningStatus
  deepeningRunning: boolean
  knowledgeStatus: KnowledgeEmbeddingStatus
  /** Separate status for stage 10 (Deep Knowledge Embedding). Pre-Phase 102
   * both stages shared `knowledgeStatus` which caused progress/running
   * fields from fast-sync knowledge to bleed into the Deep Knowledge row. */
  deepKnowledgeStatus: KnowledgeEmbeddingStatus
  fastKnowledgeBuilding: boolean
  deepKnowledgeBuilding: boolean
  groupReasoningRunning: boolean
  groupReasoningStatus: { enabled: boolean; group_count: number; analyzed: number; running?: boolean; slot_phase?: string; progress_current?: number; progress_total?: number }
  /** Pipeline group is paused (phase === 'paused' | 'pausing' | legacy 'failed') */
  fastPaused: boolean
  deepPaused: boolean
  finalizePaused: boolean
  /** Explicit stage ID where the pipeline was paused (from backend current_stage) */
  fastPausedStage: string | undefined
  deepPausedStage: string | undefined
  finalizePausedStage: string | undefined
  // F-58: finalize running state (was completely missing — stages 11-15
  // showed "Not generated / Not seeded / Not run / Not derived" even while
  // the pipeline was actively processing them)
  finalizeRunning: boolean
  finalizeCurrentStage: string | undefined
  // Phase 145 I3: which stage each group is currently running, mirrored
  // from API /pipeline/status. Threaded through useDashboardPanels →
  // GraphEnrichmentPipeline so the rebuild freeze-green helper can
  // distinguish "previously-complete stages the rebuild has already
  // passed" from "downstream stages it hasn't reached yet" (stale leak).
  fastCurrentStage: string | undefined
  deepCurrentStage: string | undefined
  // §9.3 #28/#29: full group phase string (running | completed | failed |
  // cancelled | idle | queued | paused | pausing | recovering | cancelling)
  // mirrored from API /pipeline/status so the rebuild freeze-green helper
  // can coerce stale per-stage running/idle state to 'complete' once the
  // group has settled into the `completed` phase. Without this, current_stage
  // goes to undefined when the group completes but the per-stage compute
  // fns may still return a pre-completion stale value (Deep Reasoning
  // 100%-but-spinning was the live evidence).
  fastSyncPhase: string | undefined
  deepEnrichmentPhase: string | undefined
  finalizePhase: string | undefined
  // Phase 145 v2 (M1): raw S1 group runs (hydrate, poll and SSE), the
  // journal's last finished run per group (hydrate and poll only — SSE
  // carries no last_runs) and the backend zero-output list, which hydrate
  // and poll set; an SSE PIPELINE_GROUPS can only drop the entries whose
  // verdict, or the run carrying it, changed. The pipeline panel resolves
  // every row from these (packages/ui stageResolver.ts).
  pipelineGroups: PipelineGroupRuns
  pipelineLastRuns: PipelineLastRuns | undefined
  zeroOutputStages: string[]
  // Finalize stage statuses (Phase 96)
  rulesStatus?: RulesStatus
  conceptsStatus?: ConceptsStatus
  auditPipelineStatus?: AuditPipelineStatus
  antibodiesStatus?: AntibodiesStatus
  // Archeology snapshot status (Plan 2026-09-08) — top-level `archeology`
  // block from /pipeline/status, NOT a stage (addendum A3/C2).
  archeologyStatus?: ArcheologyStatus
}

export const initialEnrichmentState: EnrichmentState = {
  inferredEdgesStatus: { enabled: true, exists: false, edge_count: 0 },
  inferredEdgesRunning: false,
  augmentationStatus: {
    enabled: false, total_nodes: 0, augmented_nodes: 0,
    validated_nodes: 0, avg_confidence: 0, low_confidence_count: 0,
  },
  augmenting: false,
  validating: false,
  epistemicStatus: { enabled: false, enriched_nodes: 0, avg_confidence: 0, running: false },
  epistemicRunning: false,
  moduleStatus: { enabled: false, module_count: 0, total_files_clustered: 0, running: false },
  clusterRunning: false,
  atlasStatus: null,
  atlasRunning: false,
  deepeningStatus: { running: false, total_scored: 0, settled_count: 0, settled_ratio: 0, avg_score: 0 },
  deepeningRunning: false,
  knowledgeStatus: { enabled: false, running: false, chunks_embedded: 0, deep_chunks_embedded: 0, last_run_at: null },
  deepKnowledgeStatus: { enabled: false, running: false, chunks_embedded: 0, deep_chunks_embedded: 0, last_run_at: null },
  fastKnowledgeBuilding: false,
  deepKnowledgeBuilding: false,
  groupReasoningRunning: false,
  groupReasoningStatus: { enabled: false, group_count: 0, analyzed: 0 },
  fastPaused: false,
  deepPaused: false,
  finalizePaused: false,
  finalizeRunning: false,
  finalizeCurrentStage: undefined,
  fastCurrentStage: undefined,
  deepCurrentStage: undefined,
  fastSyncPhase: undefined,
  deepEnrichmentPhase: undefined,
  finalizePhase: undefined,
  pipelineGroups: { fast_sync: null, deep_enrichment: null, finalize: null },
  pipelineLastRuns: undefined,
  zeroOutputStages: [],
  fastPausedStage: undefined,
  deepPausedStage: undefined,
  finalizePausedStage: undefined,
}

// ── Actions ───────────────────────────────────────────────────

type StageName = 'augmentation' | 'epistemic' | 'modules' | 'deepening' | 'knowledge' | 'deep_enrichment'

export type EnrichmentAction =
  // Individual status updates (from API fetches / polling)
  | { type: 'INFERRED_EDGES_STATUS'; payload: InferredEdgesStatus }
  | { type: 'AUGMENTATION_STATUS'; payload: AugmentationStatus }
  | { type: 'EPISTEMIC_STATUS'; payload: EpistemicStatus }
  | { type: 'MODULE_STATUS'; payload: ModuleStatus }
  | { type: 'DEEPENING_STATUS'; payload: DeepeningStatus }
  | { type: 'KNOWLEDGE_STATUS'; payload: KnowledgeEmbeddingStatus }
  | { type: 'DEEP_KNOWLEDGE_STATUS'; payload: KnowledgeEmbeddingStatus }
  | { type: 'ATLAS_STATUS'; payload: AtlasStatus }
  | { type: 'GROUP_REASONING_STATUS'; payload: { enabled: boolean; group_count: number; analyzed: number; slot_phase?: string; progress_current?: number; progress_total?: number } }
  // Sync all running flags at once (from SSE or initial hydration). Phase
  // 145 I3 added fastCurrentStage/deepCurrentStage so the rebuild freeze-
  // green helper has a per-group anchor for "downstream of current".
  | { type: 'SYNC_RUNNING'; inferredEdgesRunning: boolean; augmenting: boolean; validating: boolean; epistemicRunning: boolean; groupReasoningRunning: boolean; clusterRunning: boolean; atlasRunning: boolean; deepeningRunning: boolean; fastKnowledgeBuilding: boolean; deepKnowledgeBuilding: boolean; fastCurrentStage?: string; deepCurrentStage?: string; fastSyncPhase?: string; deepEnrichmentPhase?: string; finalizePhase?: string }
  // Sync paused flags (from pipeline phase: paused | pausing | legacy failed)
  | { type: 'SYNC_PAUSED'; fastPaused: boolean; deepPaused: boolean; finalizePaused: boolean; fastPausedStage?: string; deepPausedStage?: string; finalizePausedStage?: string }
  // Phase 145 P1 review (second round): one group's paused flag, for a pause
  // or resume POST answered by a daemon that sends no group runs. Leaves the
  // other groups' flags alone (SYNC_PAUSED rewrites all three).
  | { type: 'SET_GROUP_PAUSED'; group: 'fast_sync' | 'deep_enrichment' | 'finalize'; paused: boolean; stage?: string }
  // Phase 145 v2 (M1): raw S1 group runs (hydrate, poll and SSE); drops any
  // zero-output flag whose verdict it replaces
  | { type: 'PIPELINE_GROUPS'; payload: PipelineGroupRuns }
  // Phase 145 v2 (M1): journal last runs + zero-output list (hydrate and poll
  // only — a separate action so an SSE event cannot wipe them)
  | { type: 'PIPELINE_DURABLE'; lastRuns: PipelineLastRuns | undefined; zeroOutputStages: string[] }
  // Phase 145 M1 follow-up P2: everything one /pipeline/status body or SSE
  // event derives, applied in order unless a group run in it is older than
  // the one held (isStaleGroupRun), or the daemon marked the body superseded
  // and pipeline data is held (holdsPipelineData), in which case none of it is
  | { type: 'PIPELINE_SNAPSHOT'; groups: PipelineGroupRuns; actions: EnrichmentAction[]; superseded?: boolean }
  // Manual stage start (optimistic UI feedback)
  | { type: 'STAGE_STARTED'; stage: StageName }
  // Manual stage failure (revert optimistic flag)
  | { type: 'STAGE_FAILED'; stage: StageName }
  // Group completions — atomically clear all running flags in group
  | { type: 'FAST_COMPLETED' }
  | { type: 'FAST_FAILED' }
  | { type: 'DEEP_COMPLETED' }
  | { type: 'DEEP_FAILED' }
  | { type: 'FINALIZE_COMPLETED' }
  | { type: 'FINALIZE_FAILED' }
  // F-58: finalize running state
  | { type: 'FINALIZE_RUNNING'; running: boolean; currentStage?: string }
  // Finalize stage statuses (Phase 96)
  | { type: 'FINALIZE_STATUSES'; rules?: RulesStatus; concepts?: ConceptsStatus; audit?: AuditPipelineStatus; antibodies?: AntibodiesStatus }
  // Archeology snapshot status (Plan 2026-09-08 D6) — hydrated from the
  // top-level `archeology` block of /pipeline/status polling.
  | { type: 'ARCHEOLOGY_STATUS'; payload: ArcheologyStatus }
  // Merge slot_progress (with baseline) from pipeline status polling
  | { type: 'AUGMENTATION_PROGRESS'; payload: { progress_current: number; progress_total: number; progress_baseline: number } }
  | { type: 'EPISTEMIC_PROGRESS'; payload: { progress_current: number; progress_total: number; progress_baseline: number } }
  // Full reset (destroy graph/index)
  | { type: 'DESTROYED' }

// ── Reducer ───────────────────────────────────────────────────

/**
 * Phase 145 M1 (Task 5 review): the run and verdict a stage's zero-output
 * flag is paired with. Stage ids are unique across groups, so the first slot
 * whose run holds a verdict for the stage is the one (a solo finalize-stage
 * run included: its `group` is the stage id).
 */
function verdictKey(groups: PipelineGroupRuns, stageId: string): string | undefined {
  for (const run of [groups.fast_sync, groups.deep_enrichment, groups.finalize]) {
    const verdict = run?.stage_results?.[stageId]
    if (run && verdict !== undefined) return `${run.group}|${run.started_at}|${verdict}`
  }
  return undefined
}

/** S1 TERMINAL_STATES. Only RESET leaves them, and RESET clears started_at. */
const TERMINAL_PHASES: ReadonlySet<string> = new Set(['completed', 'failed', 'cancelled'])

type GroupRun = PipelineGroupRuns['finalize']

/**
 * Phase 145 M1 follow-up P2: true when `incoming` is an older view of the
 * run `held` describes. Within one run (same group and started_at; a new run
 * is a new state machine with a new started_at, even after a restart),
 * terminal states are absorbing, and neither current_stage_index nor
 * transition_seq (S1's accepted transitions, served since the P2 review)
 * ever decreases. So a non-terminal phase after a terminal one, a lower
 * index or a lower transition_seq can only come from a snapshot taken
 * earlier: a cached /pipeline/status body (SCORECARD_uat_m1_2026-10-18
 * D1/D5), the 2 s timeout fallback, or an SSE event a poll overtook. The
 * transition_seq covers a run that changes phase at one index: a paused
 * body in flight before a resume, or a running one before the pause.
 *
 * Across runs, only a run of the same group is ordered: the daemon holds one
 * run per (project, group) and every start makes a new one. A daemon that
 * serves run_ordinal and boot_id orders them by the ordinal, within one
 * daemon process only: across a restart nothing is ordered. An older daemon's
 * runs are ordered by started_at, which assumes its wall clock never steps
 * back between runs; when it did, every body of the newer run read as stale
 * and nothing undid it (P1 review, second round). The finalize slot
 * legitimately goes back to an older group run after a solo Regenerate ends
 * (A6): the solo run's group is its stage id, so that is not ordered.
 */
export function isStaleGroupRun(held: GroupRun | undefined, incoming: GroupRun | undefined): boolean {
  if (!held || !incoming || held.group !== incoming.group) return false
  if (held.started_at == null || incoming.started_at == null) return false
  if (incoming.started_at !== held.started_at) return isOlderRun(held, incoming)
  if (TERMINAL_PHASES.has(incoming.phase)) return false
  if (TERMINAL_PHASES.has(held.phase) || incoming.current_stage_index < held.current_stage_index) {
    return true
  }
  return held.transition_seq != null && incoming.transition_seq != null
    && incoming.transition_seq < held.transition_seq
}

/** True when `incoming` is a run of `held`'s group that started before it. */
function isOlderRun(held: NonNullable<GroupRun>, incoming: NonNullable<GroupRun>): boolean {
  if (held.boot_id != null || incoming.boot_id != null) {
    return held.boot_id === incoming.boot_id
      && held.run_ordinal != null && incoming.run_ordinal != null
      && incoming.run_ordinal < held.run_ordinal
  }
  return (incoming.started_at ?? 0) < (held.started_at ?? 0)
}

function holdsAnyRun(groups: PipelineGroupRuns): boolean {
  return groups.fast_sync != null || groups.deep_enrichment != null || groups.finalize != null
}

/**
 * Phase 145 review: true when a status body would overwrite something held:
 * a group run, a journal last run or a zero-output flag. An idle dashboard
 * after a restart holds the last two only.
 */
function holdsPipelineData(state: EnrichmentState): boolean {
  const last = state.pipelineLastRuns
  return holdsAnyRun(state.pipelineGroups)
    || (last != null && (last.fast_sync != null || last.deep_enrichment != null || last.finalize != null))
    || state.zeroOutputStages.length > 0
}

function isStaleSnapshot(held: PipelineGroupRuns, incoming: PipelineGroupRuns): boolean {
  return isStaleGroupRun(held.fast_sync, incoming.fast_sync)
    || isStaleGroupRun(held.deep_enrichment, incoming.deep_enrichment)
    || isStaleGroupRun(held.finalize, incoming.finalize)
}

export function enrichmentReducer(state: EnrichmentState, action: EnrichmentAction): EnrichmentState {
  switch (action.type) {
    case 'PIPELINE_SNAPSHOT':
      // P2 tidy-up: a body the daemon marked superseded does not show the
      // current state: a fallback built before a run transition, a build the
      // state moved under (review) or the "still building" stub, every slot
      // null (review). The run-order guard cannot see that a body with an
      // empty slot predates the run held there, so it is dropped once a group
      // run, a last run or a zero-output flag is held (the stub wiped the last
      // two); while nothing is held it is the best there is.
      if (action.superseded && holdsPipelineData(state)) return state
      if (isStaleSnapshot(state.pipelineGroups, action.groups)) return state
      return action.actions.reduce(enrichmentReducer, state)

    // ── Status updates ──
    case 'INFERRED_EDGES_STATUS':
      return { ...state, inferredEdgesStatus: action.payload }
    case 'AUGMENTATION_STATUS':
      return { ...state, augmentationStatus: {
        ...action.payload,
        // Preserve pipeline slot progress that AUGMENTATION_PROGRESS set
        progress_current: action.payload.progress_current ?? state.augmentationStatus.progress_current,
        progress_total: action.payload.progress_total ?? state.augmentationStatus.progress_total,
        progress_baseline: action.payload.progress_baseline ?? state.augmentationStatus.progress_baseline,
      }}
    case 'EPISTEMIC_STATUS':
      return { ...state, epistemicStatus: {
        ...action.payload,
        progress_current: action.payload.progress_current ?? state.epistemicStatus.progress_current,
        progress_total: action.payload.progress_total ?? state.epistemicStatus.progress_total,
        progress_baseline: action.payload.progress_baseline ?? state.epistemicStatus.progress_baseline,
      }}
    case 'MODULE_STATUS':
      return { ...state, moduleStatus: action.payload }
    case 'DEEPENING_STATUS':
      return { ...state, deepeningStatus: action.payload }
    case 'KNOWLEDGE_STATUS':
      return { ...state, knowledgeStatus: action.payload }
    case 'DEEP_KNOWLEDGE_STATUS':
      return { ...state, deepKnowledgeStatus: action.payload }
    case 'ATLAS_STATUS':
      return { ...state, atlasStatus: action.payload }
    case 'GROUP_REASONING_STATUS':
      return { ...state, groupReasoningStatus: action.payload }
    case 'AUGMENTATION_PROGRESS':
      return { ...state, augmentationStatus: { ...state.augmentationStatus, ...action.payload } }
    case 'EPISTEMIC_PROGRESS':
      return { ...state, epistemicStatus: { ...state.epistemicStatus, ...action.payload } }

    // ── Running flag sync (SSE / hydration) ──
    case 'SYNC_RUNNING':
      return {
        ...state,
        inferredEdgesRunning: action.inferredEdgesRunning,
        augmenting: action.augmenting,
        validating: action.validating,
        epistemicRunning: action.epistemicRunning,
        groupReasoningRunning: action.groupReasoningRunning,
        clusterRunning: action.clusterRunning,
        atlasRunning: action.atlasRunning,
        deepeningRunning: action.deepeningRunning,
        fastKnowledgeBuilding: action.fastKnowledgeBuilding,
        deepKnowledgeBuilding: action.deepKnowledgeBuilding,
        fastCurrentStage: action.fastCurrentStage,
        deepCurrentStage: action.deepCurrentStage,
        fastSyncPhase: action.fastSyncPhase,
        deepEnrichmentPhase: action.deepEnrichmentPhase,
        finalizePhase: action.finalizePhase,
      }

    case 'PIPELINE_GROUPS': {
      // Phase 145 M1 (Task 5 review): the backend pairs zero_output_stages
      // with the verdicts of the same /pipeline/status snapshot (A5), but SSE
      // replaces the verdicts between polls, and keeps doing so while a
      // hidden tab stops polling. A stage whose verdict, or the run carrying
      // it, has changed since loses its flag until the next poll brings a
      // fresh list. Otherwise a re-run that now has output keeps the
      // previous run's warning.
      const zero = state.zeroOutputStages.filter(
        (sid) => verdictKey(state.pipelineGroups, sid) === verdictKey(action.payload, sid),
      )
      return {
        ...state,
        pipelineGroups: action.payload,
        zeroOutputStages: zero.length === state.zeroOutputStages.length ? state.zeroOutputStages : zero,
      }
    }

    case 'PIPELINE_DURABLE':
      return { ...state, pipelineLastRuns: action.lastRuns, zeroOutputStages: action.zeroOutputStages }

    case 'SYNC_PAUSED':
      return {
        ...state,
        fastPaused: action.fastPaused,
        deepPaused: action.deepPaused,
        finalizePaused: action.finalizePaused,
        fastPausedStage: action.fastPausedStage,
        deepPausedStage: action.deepPausedStage,
        finalizePausedStage: action.finalizePausedStage,
      }

    case 'SET_GROUP_PAUSED': {
      const stage = action.paused ? action.stage : undefined
      switch (action.group) {
        case 'fast_sync': return { ...state, fastPaused: action.paused, fastPausedStage: stage }
        case 'deep_enrichment': return { ...state, deepPaused: action.paused, deepPausedStage: stage }
        case 'finalize': return { ...state, finalizePaused: action.paused, finalizePausedStage: stage }
        default: return state
      }
    }

    // ── Optimistic stage start ──
    case 'STAGE_STARTED':
      switch (action.stage) {
        case 'augmentation': return { ...state, augmenting: true }
        case 'epistemic': return { ...state, epistemicRunning: true }
        case 'modules': return { ...state, clusterRunning: true }
        case 'deepening': return { ...state, deepeningRunning: true }
        case 'knowledge': return { ...state, fastKnowledgeBuilding: true }
        case 'deep_enrichment': return { ...state, epistemicRunning: true }
        default: return state
      }

    // ── Revert on failure ──
    case 'STAGE_FAILED':
      switch (action.stage) {
        case 'augmentation': return { ...state, augmenting: false }
        case 'epistemic': return { ...state, epistemicRunning: false }
        case 'modules': return { ...state, clusterRunning: false }
        case 'deepening': return { ...state, deepeningRunning: false }
        case 'knowledge': return { ...state, fastKnowledgeBuilding: false }
        case 'deep_enrichment': return { ...state, epistemicRunning: false }
        default: return state
      }

    // ── Group completions (atomic multi-flag clear) ──
    case 'FAST_COMPLETED':
    case 'FAST_FAILED':
      return {
        ...state,
        inferredEdgesRunning: false, augmenting: false, validating: false, fastKnowledgeBuilding: false, fastPaused: false, fastPausedStage: undefined,
        // Phase 145 I3: clear current_stage too so downstream-anchor lookups
        // don't return a stale stage id once the group has settled.
        fastCurrentStage: undefined,
        // Clear pipeline slot progress so it doesn't bleed into next run
        augmentationStatus: { ...state.augmentationStatus, progress_current: undefined, progress_total: undefined, progress_baseline: undefined },
      }

    case 'DEEP_COMPLETED':
    case 'DEEP_FAILED':
      return {
        ...state,
        epistemicRunning: false, groupReasoningRunning: false, clusterRunning: false, atlasRunning: false, deepeningRunning: false, deepKnowledgeBuilding: false, deepPaused: false, deepPausedStage: undefined,
        deepCurrentStage: undefined,
        epistemicStatus: { ...state.epistemicStatus, progress_current: undefined, progress_total: undefined, progress_baseline: undefined },
      }

    case 'FINALIZE_RUNNING':
      return {
        ...state,
        finalizeRunning: action.running,
        finalizeCurrentStage: action.running ? action.currentStage : undefined,
      }

    case 'FINALIZE_COMPLETED':
    case 'FINALIZE_FAILED':
      return {
        ...state,
        finalizePaused: false, finalizePausedStage: undefined,
        finalizeRunning: false, finalizeCurrentStage: undefined,
      }

    // ── Full reset ──
    case 'FINALIZE_STATUSES':
      return {
        ...state,
        rulesStatus: action.rules ?? state.rulesStatus,
        conceptsStatus: action.concepts ?? state.conceptsStatus,
        auditPipelineStatus: action.audit ?? state.auditPipelineStatus,
        antibodiesStatus: action.antibodies ?? state.antibodiesStatus,
      }

    case 'ARCHEOLOGY_STATUS':
      return { ...state, archeologyStatus: action.payload }

    case 'DESTROYED':
      return { ...initialEnrichmentState }

    default:
      return state
  }
}
