import { useReducer, useCallback, useEffect, useRef } from 'react'
import { useApiClient, type PipelineStatus, type PipelineGroupRuns, type KnowledgeEmbeddingStatus, type RebuildScope } from '@prep/ui'
import {
  enrichmentReducer,
  initialEnrichmentState,
  type EnrichmentAction,
} from '../state/enrichmentReducer'

// ── Dependencies ──────────────────────────────────────────────

type ToastVariant = 'error' | 'warning' | 'info' | 'success'

export interface UseEnrichmentDeps {
  onError: (msg: string, variant?: ToastVariant) => void
  /** Pipeline SSE events keyed by project_id */
  pipelineEvents?: Record<string, PipelineStatus & { project_id: string }>
  /** Called when deep enrichment pipeline completes (e.g. to refresh atlas) */
  onDeepCompleted?: () => void
  /** Called when fast sync pipeline completes (e.g. to refresh provenance) */
  onFastCompleted?: () => void
  /** Called when finalize pipeline completes (refreshes provenance for
   *  stages 11-15 — without this, audit/antibodies/concepts/rules show
   *  "No run data" in their provenance line until a manual reload
   *  because the only refetch triggers were fast/deep completion). */
  onFinalizeCompleted?: () => void
  /** AbortSignal from hydration controller — aborted on project switch */
  signal?: AbortSignal
  /** True while hydration is in progress — suppress polls */
  isHydrating?: boolean
  /** Phase 98: Whether the Graph Enrichment panel is visible in the layout.
   *  When false, progress polling is completely disabled (SSE still updates state). */
  enrichmentPanelVisible?: boolean
}

// ── Hook ──────────────────────────────────────────────────────

/**
 * True if the per-stage envelope from /pipeline/status carries a live
 * "this stage is running" signal (either the stage snapshot merged by the
 * router at pipeline.py:710, or the slot phase flattened at pipeline.py:700).
 *
 * Why this matters: the group-level `current_stage` can briefly be null between
 * stages (or during a transient null run_id window — observed up to 808s during
 * rebuild). If we key the UI running flags solely off `current_stage`, stages
 * show grey (`not_built` / `disabled`) while the backend is actively running
 * them. The per-stage signal is authoritative during those windows.
 */
function _isStageActive(stage: unknown): boolean {
  if (!stage || typeof stage !== 'object') return false
  const s = stage as { running?: unknown; slot_phase?: unknown }
  return s.running === true || s.slot_phase === 'running'
}

/** Phase 145 v2 (M1): the three S1 group runs from a status or SSE payload. */
function _groupRuns(ps: PipelineGroupRuns): PipelineGroupRuns {
  return {
    fast_sync: ps.fast_sync ?? null,
    deep_enrichment: ps.deep_enrichment ?? null,
    finalize: ps.finalize ?? null,
  }
}

/**
 * Pure helper that dispatches every slice derived from a PipelineStatus
 * response. Extracted so the on-mount hydration and the external
 * `rehydrate()` callback share one source of truth.
 *
 * Phase 145 M1 follow-up P2: as one PIPELINE_SNAPSHOT, which the reducer
 * drops whole if the body is older than the group runs it holds, or if the
 * daemon marked it superseded and the reducer holds a group run, a last run
 * or a zero-output flag.
 */
function _hydratePipelineStatus(
  ps: PipelineStatus,
  dispatch: React.Dispatch<EnrichmentAction>,
): void {
  const actions: EnrichmentAction[] = []
  // "Active" includes transient states (queued between stages, pausing,
  // recovering). During these phases the pipeline is still doing
  // something — dropping all running flags would cause the UI to
  // erroneously evaluate idle-state logic and show 0-item stages as
  // "complete".
  const ACTIVE_PHASES = new Set(['running', 'queued', 'pausing', 'recovering'])
  const fastActive = ACTIVE_PHASES.has(ps.fast_sync?.phase ?? '')
  const deepActive = ACTIVE_PHASES.has(ps.deep_enrichment?.phase ?? '')
  const finActive = ACTIVE_PHASES.has(ps.finalize?.phase ?? '')
  const stages = (ps.stages ?? {}) as Record<string, unknown>
  // Phase 118 F-NEW-6 (extension): gate the per-stage fallback on the
  // finalize GROUP being active. Without this, a stale per-stage
  // slot_phase='running' on (e.g.) audit survives the group's transition
  // to completed and the panel shows audit as still running indefinitely.
  const finalizeStageIds = ['atlas', 'rules', 'concepts', 'audit', 'antibodies']
  const activeFinalizeStage = finActive
    ? finalizeStageIds.find(id => _isStageActive(stages[id]))
    : undefined
  actions.push({
    type: 'FINALIZE_RUNNING',
    running: finActive,
    currentStage: finActive
      ? ps.finalize?.current_stage ?? activeFinalizeStage ?? undefined
      : undefined,
  })
  actions.push({
    type: 'SYNC_RUNNING',
    // Phase 118 F-NEW-6: gate per-stage `running` flags on the GROUP being
    // active. Without this gate, a stale per-stage `running:true` (because
    // the backend hasn't cleared the slot_phase yet, or an SSE event was
    // missed) outlives the run and the panel shows a permanent spinner
    // while the group is `completed`. This matches the API contract: a
    // stage cannot be `running` if its group has settled out of running/
    // queued/pausing/recovering.
    inferredEdgesRunning: fastActive && (_isStageActive(stages.inferred_edges) || ps.fast_sync?.current_stage === 'inferred_edges'),
    augmenting: fastActive && (_isStageActive(stages.catalogue) || ps.fast_sync?.current_stage === 'catalogue' || ps.fast_sync?.current_stage === 'augment'),
    validating: fastActive && (_isStageActive(stages.validation) || ps.fast_sync?.current_stage === 'validation'),
    epistemicRunning: deepActive && (_isStageActive(stages.enrichment) || ps.deep_enrichment?.current_stage === 'enrichment'),
    groupReasoningRunning: deepActive && (_isStageActive(stages.group_reasoning) || ps.deep_enrichment?.current_stage === 'group_reasoning'),
    clusterRunning: deepActive && (_isStageActive(stages.clustering) || ps.deep_enrichment?.current_stage === 'clustering'),
    atlasRunning: deepActive && (_isStageActive(stages.atlas) || ps.deep_enrichment?.current_stage === 'atlas'),
    deepeningRunning: deepActive && (_isStageActive(stages.deepening) || ps.deep_enrichment?.current_stage === 'deepening'),
    fastKnowledgeBuilding: fastActive && (_isStageActive(stages.knowledge) || ps.fast_sync?.current_stage === 'knowledge'),
    deepKnowledgeBuilding: deepActive && (_isStageActive(stages.deep_knowledge) || ps.deep_enrichment?.current_stage === 'deep_knowledge'),
    // Phase 145 I3: pass through current_stage when the group is active.
    // GraphEnrichmentPipeline used these as anchors for the rebuild
    // freeze-green decision (see freezeGreen.ts). Since Phase 145 v2 M1 it
    // anchors on pipelineGroups (PIPELINE_GROUPS below) and reads these
    // only when that prop is absent.
    fastCurrentStage: fastActive ? (ps.fast_sync?.current_stage ?? undefined) : undefined,
    deepCurrentStage: deepActive ? (ps.deep_enrichment?.current_stage ?? undefined) : undefined,
    // §9.3 #28/#29: full group phase strings (unconditional — needed
    // specifically when phase === 'completed' to coerce stale per-stage
    // state to 'complete'). Since Phase 145 v2 M1 the row resolver reads
    // them only when pipelineGroups is absent (i3SafeStageState before).
    fastSyncPhase: ps.fast_sync?.phase ?? undefined,
    deepEnrichmentPhase: ps.deep_enrichment?.phase ?? undefined,
    finalizePhase: ps.finalize?.phase ?? undefined,
  })
  // Phase 145 v2 (M1): raw group runs + durable fields for the row resolver.
  actions.push({ type: 'PIPELINE_GROUPS', payload: _groupRuns(ps) })
  actions.push({ type: 'PIPELINE_DURABLE', lastRuns: ps.last_runs, zeroOutputStages: ps.zero_output_stages ?? [] })
  if (ps.stages?.inferred_edges) {
    actions.push({ type: 'INFERRED_EDGES_STATUS', payload: ps.stages.inferred_edges })
  }
  if (ps.stages?.atlas) {
    actions.push({ type: 'ATLAS_STATUS', payload: ps.stages.atlas })
  }
  if (ps.stages?.group_reasoning) {
    actions.push({ type: 'GROUP_REASONING_STATUS', payload: ps.stages.group_reasoning })
  }
  if (ps.stages?.deepening) {
    actions.push({ type: 'DEEPENING_STATUS', payload: ps.stages.deepening })
  }
  if (ps.stages?.knowledge) {
    actions.push({ type: 'KNOWLEDGE_STATUS', payload: ps.stages.knowledge as KnowledgeEmbeddingStatus })
  }
  if (ps.stages?.deep_knowledge) {
    actions.push({ type: 'DEEP_KNOWLEDGE_STATUS', payload: ps.stages.deep_knowledge as KnowledgeEmbeddingStatus })
  }
  actions.push({
    type: 'FINALIZE_STATUSES',
    rules: ps.stages?.rules as any,
    concepts: ps.stages?.concepts as any,
    audit: ps.stages?.audit as any,
    antibodies: ps.stages?.antibodies as any,
  })
  // Plan 2026-09-08: archeology snapshot block lives at the top level of
  // the /pipeline/status response (not under `stages` — addendum A3/C2).
  if (ps.archeology) {
    actions.push({ type: 'ARCHEOLOGY_STATUS', payload: ps.archeology })
  }
  actions.push(_syncPausedAction(ps))
  dispatch({ type: 'PIPELINE_SNAPSHOT', groups: _groupRuns(ps), actions, superseded: ps.snapshot_superseded === true })
}

/**
 * The group runs a pause or resume POST answered with, as a snapshot: the
 * reducer drops it if it is older than the runs held, and applies the runs
 * and the paused flags they derive otherwise (P1 review, second round).
 */
function _groupRunsSnapshot(ps: PipelineGroupRuns): EnrichmentAction {
  const groups = _groupRuns(ps)
  return {
    type: 'PIPELINE_SNAPSHOT',
    groups,
    actions: [{ type: 'PIPELINE_GROUPS', payload: groups }, _syncPausedAction(groups)],
  }
}

/** A group run reads paused while PAUSED or PAUSING (worker flushing), or
 * for the build orchestrator's legacy FAILED "Paused by user". */
function _groupIsPaused(run: PipelineGroupRuns['finalize'] | undefined): boolean {
  return run?.phase === 'paused' || run?.phase === 'pausing'
    || (run?.phase === 'failed' && (run?.error || '').includes('Paused by user'))
}

/** The paused flags a status body or SSE event derives. */
function _syncPausedAction(ps: PipelineGroupRuns): EnrichmentAction {
  const fastIsPaused = _groupIsPaused(ps.fast_sync)
  const deepIsPaused = _groupIsPaused(ps.deep_enrichment)
  const finalizeIsPaused = _groupIsPaused(ps.finalize)
  return {
    type: 'SYNC_PAUSED',
    fastPaused: fastIsPaused,
    deepPaused: deepIsPaused,
    finalizePaused: finalizeIsPaused,
    fastPausedStage: fastIsPaused ? ps.fast_sync?.current_stage ?? undefined : undefined,
    deepPausedStage: deepIsPaused ? ps.deep_enrichment?.current_stage ?? undefined : undefined,
    finalizePausedStage: finalizeIsPaused ? ps.finalize?.current_stage ?? undefined : undefined,
  }
}


/**
 * Manages the 6 enrichment stages: augmentation, epistemic, module synthesis,
 * deepening, knowledge embedding. Owns state, SSE reactions, polling, and
 * self-hydrates on project change.
 */
export function useEnrichment(selectedProjectId: string | null, deps: UseEnrichmentDeps) {
  const api = useApiClient()
  const [state, dispatch] = useReducer(enrichmentReducer, initialEnrichmentState)

  const onErrorRef = useRef(deps.onError)
  onErrorRef.current = deps.onError
  const onDeepCompletedRef = useRef(deps.onDeepCompleted)
  onDeepCompletedRef.current = deps.onDeepCompleted
  const onFastCompletedRef = useRef(deps.onFastCompleted)
  onFastCompletedRef.current = deps.onFastCompleted
  const onFinalizeCompletedRef = useRef(deps.onFinalizeCompleted)
  onFinalizeCompletedRef.current = deps.onFinalizeCompleted

  // F-77: Track the latest selected project synchronously so in-flight
  // fetches can detect a project switch between `await` and `dispatch`.
  // Without this guard, a slow /pipeline/status response for project A
  // dispatches onto project B's reducer state and the UI shows A's live
  // progress bar (e.g. SourcePrep's 26k catalogue count) on B's panel.
  const latestProjectIdRef = useRef<string | null>(selectedProjectId)
  latestProjectIdRef.current = selectedProjectId

  // ── Fetch functions ─────────────────────────────────────────

  const fetchAugmentationStatus = useCallback(async () => {
    if (!selectedProjectId) return
    const pid = selectedProjectId
    try {
      const status = await api.getAugmentStatus(pid)
      if (latestProjectIdRef.current !== pid) return
      dispatch({ type: 'AUGMENTATION_STATUS', payload: status })
    } catch { /* silent */ }
  }, [api, selectedProjectId])

  const fetchEpistemicStatus = useCallback(async () => {
    if (!selectedProjectId) return
    const pid = selectedProjectId
    try {
      const status = await api.getEpistemicStatus(pid)
      if (latestProjectIdRef.current !== pid) return
      dispatch({ type: 'EPISTEMIC_STATUS', payload: status })
    } catch { /* silent */ }
  }, [api, selectedProjectId])

  const fetchModuleStatus = useCallback(async () => {
    if (!selectedProjectId) return
    const pid = selectedProjectId
    try {
      const status = await api.getModuleStatus(pid)
      if (latestProjectIdRef.current !== pid) return
      dispatch({ type: 'MODULE_STATUS', payload: status })
    } catch { /* silent */ }
  }, [api, selectedProjectId])

  const fetchDeepeningStatus = useCallback(async () => {
    if (!selectedProjectId) return
    const pid = selectedProjectId
    try {
      const status = await api.getDeepeningStatus(pid)
      if (latestProjectIdRef.current !== pid) return
      dispatch({ type: 'DEEPENING_STATUS', payload: status })
    } catch { /* silent */ }
  }, [api, selectedProjectId])

  const fetchKnowledgeStatus = useCallback(async () => {
    if (!selectedProjectId) return
    const pid = selectedProjectId
    try {
      const status = await api.getKnowledgeStatus(pid)
      if (latestProjectIdRef.current !== pid) return
      dispatch({ type: 'KNOWLEDGE_STATUS', payload: status })
    } catch { /* silent */ }
  }, [api, selectedProjectId])

  // Refresh stages that have no dedicated API endpoint (inferred_edges, atlas)
  // by fetching the full pipeline status and extracting stage data.
  const refreshStageDataFromPipeline = useCallback(async () => {
    if (!selectedProjectId) return
    const pid = selectedProjectId
    try {
      const ps = await api.getPipelineStatus(pid)
      // F-77: Guard against project switch during the in-flight fetch.
      if (latestProjectIdRef.current !== pid) return
      // Phase 145 M1 follow-up P2: everything below lands as one
      // PIPELINE_SNAPSHOT, dropped whole if this body is older than the
      // group runs held (the completion refresh served a cached body), or
      // marked superseded while a group run, last run or zero-output flag is.
      const actions: EnrichmentAction[] = []

      // F-86b: Re-dispatch SYNC_RUNNING from polling too, not just SSE.
      // The SSE pipeline_status event only fires on phase transitions
      // (start/end). Mid-stage polling can see updated current_stage
      // faster than SSE. Keeping the running flags in sync via both
      // paths ensures "later stage started → earlier stage shows green"
      // works regardless of SSE lag.
      const ACTIVE = new Set(['running', 'queued', 'pausing', 'recovering'])
      const fastActivePoll = ACTIVE.has(ps.fast_sync?.phase ?? '')
      const deepActivePoll = ACTIVE.has(ps.deep_enrichment?.phase ?? '')
      const finActivePoll = ACTIVE.has(ps.finalize?.phase ?? '')
      const fastStage = ps.fast_sync?.current_stage ?? undefined
      const deepStage = ps.deep_enrichment?.current_stage ?? undefined
      const pollStages = (ps.stages ?? {}) as Record<string, unknown>
      // Per-stage authoritative signal — rescues stages when SSE is delayed
      // or the group-level current_stage is null between stage transitions.
      // Phase 118 F-NEW-6: gate per-stage `running` on group active.
      actions.push({
        type: 'SYNC_RUNNING',
        inferredEdgesRunning: fastActivePoll && (_isStageActive(pollStages.inferred_edges) || fastStage === 'inferred_edges'),
        augmenting: fastActivePoll && (_isStageActive(pollStages.catalogue) || fastStage === 'augment' || fastStage === 'catalogue'),
        validating: fastActivePoll && (_isStageActive(pollStages.validation) || fastStage === 'validation'),
        epistemicRunning: deepActivePoll && (_isStageActive(pollStages.enrichment) || deepStage === 'enrichment'),
        groupReasoningRunning: deepActivePoll && (_isStageActive(pollStages.group_reasoning) || deepStage === 'group_reasoning'),
        clusterRunning: deepActivePoll && (_isStageActive(pollStages.clustering) || deepStage === 'clustering'),
        atlasRunning: deepActivePoll && (_isStageActive(pollStages.atlas) || deepStage === 'atlas'),
        deepeningRunning: deepActivePoll && (_isStageActive(pollStages.deepening) || deepStage === 'deepening'),
        fastKnowledgeBuilding: fastActivePoll && (_isStageActive(pollStages.knowledge) || fastStage === 'knowledge'),
        deepKnowledgeBuilding: deepActivePoll && (_isStageActive(pollStages.deep_knowledge) || deepStage === 'deep_knowledge'),
        // Phase 145 I3 anchors.
        fastCurrentStage: fastActivePoll ? fastStage : undefined,
        deepCurrentStage: deepActivePoll ? deepStage : undefined,
        // §9.3 #28/#29: unconditional phase strings.
        fastSyncPhase: ps.fast_sync?.phase ?? undefined,
        deepEnrichmentPhase: ps.deep_enrichment?.phase ?? undefined,
        finalizePhase: ps.finalize?.phase ?? undefined,
      })
      // Phase 145 v2 (M1): raw group runs + durable fields for the row resolver.
      // PIPELINE_GROUPS must come first (as in the hydrate): it drops each
      // zero-output flag whose verdict differs from the stored groups', so
      // after PIPELINE_DURABLE it would test this poll's fresh list against
      // the previous poll's verdicts and drop flags computed from this one's
      // (enrichmentReducer.pipelineGroups.test.ts, "the poll re-adds").
      actions.push({ type: 'PIPELINE_GROUPS', payload: _groupRuns(ps) })
      actions.push({ type: 'PIPELINE_DURABLE', lastRuns: ps.last_runs, zeroOutputStages: ps.zero_output_stages ?? [] })

      // Finalize group running — poll path previously didn't dispatch this.
      // Phase 118 F-NEW-6: gate per-stage fallback on group active.
      const finalizeIds = ['atlas', 'rules', 'concepts', 'audit', 'antibodies']
      const activeFin = finActivePoll
        ? finalizeIds.find(id => _isStageActive(pollStages[id]))
        : undefined
      actions.push({
        type: 'FINALIZE_RUNNING',
        running: finActivePoll,
        currentStage: finActivePoll
          ? ps.finalize?.current_stage ?? activeFin ?? undefined
          : undefined,
      })

      if (ps.stages?.inferred_edges) {
        actions.push({ type: 'INFERRED_EDGES_STATUS', payload: ps.stages.inferred_edges })
      }
      if (ps.stages?.atlas) {
        actions.push({ type: 'ATLAS_STATUS', payload: ps.stages.atlas })
      }
      if (ps.stages?.group_reasoning) {
        actions.push({ type: 'GROUP_REASONING_STATUS', payload: ps.stages.group_reasoning })
      }
      if (ps.stages?.deepening) {
        actions.push({ type: 'DEEPENING_STATUS', payload: ps.stages.deepening })
      }
      if (ps.stages?.knowledge) {
        actions.push({ type: 'KNOWLEDGE_STATUS', payload: ps.stages.knowledge as KnowledgeEmbeddingStatus })
      }
      if (ps.stages?.deep_knowledge) {
        actions.push({ type: 'DEEP_KNOWLEDGE_STATUS', payload: ps.stages.deep_knowledge as KnowledgeEmbeddingStatus })
      }
      // Merge catalogue slot_progress (with baseline) into augmentation status
      const cat = ps.stages?.catalogue as Record<string, any> | undefined
      if (cat && (cat.progress_current != null || cat.progress_baseline != null)) {
        actions.push({ type: 'AUGMENTATION_PROGRESS', payload: {
          progress_current: cat.progress_current ?? 0,
          progress_total: cat.progress_total ?? 0,
          progress_baseline: cat.progress_baseline ?? 0,
        }})
      }
      // Merge enrichment slot_progress (with baseline) into epistemic status
      const enr = ps.stages?.enrichment as Record<string, any> | undefined
      if (enr && (enr.progress_current != null || enr.progress_baseline != null)) {
        actions.push({ type: 'EPISTEMIC_PROGRESS', payload: {
          progress_current: enr.progress_current ?? 0,
          progress_total: enr.progress_total ?? 0,
          progress_baseline: enr.progress_baseline ?? 0,
        }})
      }
      // Phase 96: hydrate finalize stage statuses
      actions.push({
        type: 'FINALIZE_STATUSES',
        rules: ps.stages?.rules as any,
        concepts: ps.stages?.concepts as any,
        audit: ps.stages?.audit as any,
        antibodies: ps.stages?.antibodies as any,
      })
      // Phase 145 P1 review: the paused flags too, so a poll corrects one
      // that the SSE stream or an optimistic pause left behind.
      actions.push(_syncPausedAction(ps))
      dispatch({ type: 'PIPELINE_SNAPSHOT', groups: _groupRuns(ps), actions, superseded: ps.snapshot_superseded === true })
    } catch { /* silent */ }
  }, [api, selectedProjectId])

  // ── Run handlers ────────────────────────────────────────────

  const handleRunAugmentation = useCallback(async () => {
    if (!selectedProjectId) return
    dispatch({ type: 'STAGE_STARTED', stage: 'augmentation' })
    try {
      await api.runAugmentation(selectedProjectId)
    } catch (e) {
      dispatch({ type: 'STAGE_FAILED', stage: 'augmentation' })
      onErrorRef.current(e instanceof Error ? e.message : 'Fast Catalogue stage encountered an issue.', 'warning')
    }
  }, [api, selectedProjectId])

  const handleRunEpistemic = useCallback(async () => {
    if (!selectedProjectId) return
    dispatch({ type: 'STAGE_STARTED', stage: 'epistemic' })
    try {
      await api.runEpistemic(selectedProjectId)
    } catch (e) {
      dispatch({ type: 'STAGE_FAILED', stage: 'epistemic' })
      onErrorRef.current(e instanceof Error ? e.message : 'Relationship Validation stage encountered an issue.', 'warning')
    }
  }, [api, selectedProjectId])

  const handleRunModuleSynthesis = useCallback(async () => {
    if (!selectedProjectId) return
    dispatch({ type: 'STAGE_STARTED', stage: 'modules' })
    try {
      await api.runModuleSynthesis(selectedProjectId)
    } catch (e) {
      dispatch({ type: 'STAGE_FAILED', stage: 'modules' })
      onErrorRef.current(e instanceof Error ? e.message : 'Module Synthesis stage encountered an issue.', 'warning')
    }
  }, [api, selectedProjectId])

  const handleRunDeepening = useCallback(async () => {
    if (!selectedProjectId) return
    dispatch({ type: 'STAGE_STARTED', stage: 'deepening' })
    try {
      await api.runDeepening(selectedProjectId)
    } catch (e) {
      dispatch({ type: 'STAGE_FAILED', stage: 'deepening' })
      onErrorRef.current(e instanceof Error ? e.message : 'Deep Reasoning stage encountered an issue.', 'warning')
    }
  }, [api, selectedProjectId])

  const handleRunKnowledgeBuild = useCallback(async () => {
    if (!selectedProjectId) return
    dispatch({ type: 'STAGE_STARTED', stage: 'knowledge' })
    try {
      await api.runKnowledgeBuild(selectedProjectId)
    } catch (e) {
      dispatch({ type: 'STAGE_FAILED', stage: 'knowledge' })
      onErrorRef.current(e instanceof Error ? e.message : 'Knowledge Embedding stage encountered an issue.', 'warning')
    }
  }, [api, selectedProjectId])

  const handleRunDeepEnrichment = useCallback(async () => {
    if (!selectedProjectId) return
    dispatch({ type: 'STAGE_STARTED', stage: 'deep_enrichment' })
    try {
      await api.runPipelineDeep(selectedProjectId)
    } catch (e) {
      dispatch({ type: 'STAGE_FAILED', stage: 'deep_enrichment' })
      onErrorRef.current(e instanceof Error ? e.message : 'Deep Enrichment pipeline encountered an issue. Check AI Gateway for model availability.', 'warning')
    }
  }, [api, selectedProjectId])

  const handleRunFinalize = useCallback(async () => {
    if (!selectedProjectId) return
    try {
      // Phase 105b: force=true so a manual Run actually re-runs all 5
      // finalize stages even when the project's outputs are already
      // current. Without this the click silently no-ops with 409
      // PIPELINE_UP_TO_DATE on any previously-finalized project.
      await api.runPipelineFinalize(selectedProjectId, { force: true })
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Finalize pipeline encountered an issue.', 'warning')
    }
  }, [api, selectedProjectId])

  const handlePausePipeline = useCallback(async (group: 'fast_sync' | 'deep_enrichment' | 'finalize') => {
    if (!selectedProjectId) return
    const pid = selectedProjectId
    try {
      const res = await api.pausePipeline(pid, group)
      if (latestProjectIdRef.current !== pid) return
      // Phase 145 P1 review: the route waits out the worker flush (up to
      // 30 s), and a stage that finished during it can settle the run
      // COMPLETED (in a rebuild, with the next group parked). Second round:
      // the route answers with the group runs read after the settle, applied
      // as a snapshot, so the reducer orders it against polls and SSE frames
      // by transition_seq, and the paused flags come from the runs, not from
      // the state captured at click time.
      if (res?.groups) {
        dispatch(_groupRunsSnapshot(res.groups))
        return
      }
      // A daemon that sends no group runs: the named groups only.
      if (res?.paused === false) {
        dispatch({ type: 'SET_GROUP_PAUSED', group, paused: false })
        if (res.paused_group === 'fast_sync' || res.paused_group === 'deep_enrichment' || res.paused_group === 'finalize') {
          dispatch({ type: 'SET_GROUP_PAUSED', group: res.paused_group, paused: true })
        }
        return
      }
      // We don't know the exact stage client-side at pause time; the SSE
      // event or the next poll fills it in.
      dispatch({ type: 'SET_GROUP_PAUSED', group, paused: true })
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t pause pipeline.', 'warning')
    }
  }, [api, selectedProjectId])

  const handleResumePipeline = useCallback(async (group: 'fast_sync' | 'deep_enrichment' | 'finalize') => {
    if (!selectedProjectId) return
    const pid = selectedProjectId
    try {
      const res = await api.resumePipeline(pid, group)
      if (latestProjectIdRef.current !== pid) return
      // P1 review, second round: a bare optimistic flag carried no ordering,
      // so a poll body read before the resume (PAUSED, same transition_seq
      // as the held body) set the paused flag back over the running run and
      // a click answered 409 NOT_PAUSED. The group runs read after RESUME
      // have a later transition_seq, so that body is dropped as stale.
      if (res?.groups) {
        dispatch(_groupRunsSnapshot(res.groups))
        return
      }
      dispatch({ type: 'SET_GROUP_PAUSED', group, paused: false })
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Couldn\u2019t resume pipeline.', 'warning')
    }
  }, [api, selectedProjectId])

  const handleSwapModel = useCallback(async (group?: 'fast_sync' | 'deep_enrichment') => {
    if (!selectedProjectId) return
    // Determine which group(s) to swap based on what's running
    const groups: ('fast_sync' | 'deep_enrichment')[] = group
      ? [group]
      : [
        ...(state.augmenting || state.inferredEdgesRunning || state.fastKnowledgeBuilding ? ['fast_sync' as const] : []),
        ...(state.epistemicRunning || state.groupReasoningRunning || state.clusterRunning || state.atlasRunning || state.deepeningRunning || state.deepKnowledgeBuilding ? ['deep_enrichment' as const] : []),
      ]
    for (const g of groups) {
      try {
        await api.swapPipelineModel(selectedProjectId, g)
      } catch {
        // Swap fails silently if group isn't running — that's fine
      }
    }
  }, [api, selectedProjectId, state])

  // ── Phase 117: scoped rebuild + stop ────────────────────────

  // Phase 117: Re-throw so RebuildDropdown can surface inline failure;
  // no STAGE_FAILED dispatch because rebuild scope spans multiple stages.
  const triggerRebuild = useCallback(async (scope: RebuildScope) => {
    if (!selectedProjectId) return
    try {
      if (scope === 'sync') {
        await api.runPipelineFast(selectedProjectId, { force_from_start: true })
      } else if (scope === 'enrichment') {
        await api.runPipelineDeep(selectedProjectId, { force_from_start: true })
      } else {
        await api.rebuildPipeline(selectedProjectId)
      }
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : `Rebuild ${scope} failed.`, 'error')
      throw e
    }
  }, [api, selectedProjectId])

  const stopRebuild = useCallback(async () => {
    if (!selectedProjectId) return
    try {
      await api.rebuildPipelineStop(selectedProjectId)
    } catch (e) {
      onErrorRef.current(e instanceof Error ? e.message : 'Stop rebuild failed.', 'error')
      throw e
    }
  }, [api, selectedProjectId])

  // ── Reset (called by destroy handlers in useTraceSystem) ────

  const resetAll = useCallback(() => {
    dispatch({ type: 'DESTROYED' })
  }, [])

  // ── Hydration: fetch all statuses + pipeline flags on project change ──
  //
  // Extracted as a callable so reset handlers can trigger a full
  // re-hydration after a mutation — otherwise per-stage status slices
  // (augmentation/validation/knowledge labels) stay stale until the
  // user hard-refreshes, because the polling tick only fires when
  // something is running.

  const rehydrate = useCallback((projectId: string, signal?: { aborted: boolean }) => {
    // F-77 / Phase 145 v2 (M1): the reset handlers call this without a
    // signal, so also drop a response that lands after a project switch —
    // otherwise it repaints the old project's verdicts onto the new rows.
    const stale = () => signal?.aborted || latestProjectIdRef.current !== projectId
    // Fetch all enrichment statuses in parallel
    Promise.allSettled([
      api.getAugmentStatus(projectId),
      api.getEpistemicStatus(projectId),
      api.getModuleStatus(projectId),
    ]).then(([aug, epi, mod]) => {
      if (stale()) return
      if (aug.status === 'fulfilled') dispatch({ type: 'AUGMENTATION_STATUS', payload: aug.value })
      if (epi.status === 'fulfilled') dispatch({ type: 'EPISTEMIC_STATUS', payload: epi.value })
      if (mod.status === 'fulfilled') dispatch({ type: 'MODULE_STATUS', payload: mod.value })
    })

    // Hydrate running flags + stage data from pipeline status
    api.getPipelineStatus(projectId).then((ps: PipelineStatus) => {
      if (stale()) return
      _hydratePipelineStatus(ps, dispatch)
    }).catch(() => { /* silent — SSE will provide updates */ })
  }, [api])

  useEffect(() => {
    // Reset all enrichment state immediately to prevent cross-project contamination
    dispatch({ type: 'DESTROYED' })

    if (!selectedProjectId) return
    const signal = deps.signal
    let unmounted = false

    // Fetch all enrichment statuses in parallel
    Promise.allSettled([
      api.getAugmentStatus(selectedProjectId),
      api.getEpistemicStatus(selectedProjectId),
      api.getModuleStatus(selectedProjectId),
    ]).then(([aug, epi, mod]) => {
      if (signal?.aborted || unmounted) return
      if (aug.status === 'fulfilled') dispatch({ type: 'AUGMENTATION_STATUS', payload: aug.value })
      if (epi.status === 'fulfilled') dispatch({ type: 'EPISTEMIC_STATUS', payload: epi.value })
      if (mod.status === 'fulfilled') dispatch({ type: 'MODULE_STATUS', payload: mod.value })
    })

    // Hydrate running flags + stage data from pipeline status
    api.getPipelineStatus(selectedProjectId).then((ps: PipelineStatus) => {
      if (signal?.aborted || unmounted) return
      _hydratePipelineStatus(ps, dispatch)
    }).catch(() => { /* silent — SSE will provide updates */ })

    return () => { unmounted = true }
  }, [api, selectedProjectId])

  // ── Phase 118 U9: refresh status on tab visibility regain ──
  // When the user opens the dashboard during a pipeline run, then
  // switches tabs (or backgrounds the window), polling pauses on
  // document.hidden. When the pipeline completes off-screen, the
  // completion-transition handlers don't fire because there's no
  // pipelineEvent received. Result: when the user comes back, the
  // panel still shows stale "running" or "destroyed" state. Force a
  // full re-hydrate when the tab becomes visible again.
  useEffect(() => {
    if (!selectedProjectId) return
    const pid = selectedProjectId
    // F-77 / Phase 145 v2 (M1): a focus that lands as the user switches
    // projects must not repaint this project's verdicts onto the next one.
    const stale = () => latestProjectIdRef.current !== pid
    const onVisibilityChange = () => {
      if (document.hidden) return
      void api.getPipelineStatus(pid).then((ps: PipelineStatus) => {
        if (stale()) return
        _hydratePipelineStatus(ps, dispatch)
      }).catch(() => { /* silent */ })
      void api.getAugmentStatus(pid).then((status) => {
        if (stale()) return
        dispatch({ type: 'AUGMENTATION_STATUS', payload: status })
      }).catch(() => { /* silent */ })
      void api.getEpistemicStatus(pid).then((status) => {
        if (stale()) return
        dispatch({ type: 'EPISTEMIC_STATUS', payload: status })
      }).catch(() => { /* silent */ })
      void api.getModuleStatus(pid).then((status) => {
        if (stale()) return
        dispatch({ type: 'MODULE_STATUS', payload: status })
      }).catch(() => { /* silent */ })
    }
    document.addEventListener('visibilitychange', onVisibilityChange)
    window.addEventListener('focus', onVisibilityChange)
    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange)
      window.removeEventListener('focus', onVisibilityChange)
    }
  }, [api, selectedProjectId])

  // ── SSE: enrichment-related pipeline updates ────────────────

  const pipelineEvent = selectedProjectId ? deps.pipelineEvents?.[selectedProjectId] : undefined
  const prevPipelineRef = useRef<typeof pipelineEvent>(undefined)

  useEffect(() => {
    if (!pipelineEvent || !selectedProjectId) return
    const prev = prevPipelineRef.current
    prevPipelineRef.current = pipelineEvent

    const fast = pipelineEvent.fast_sync
    const deep = pipelineEvent.deep_enrichment
    // Broad "active" for SYNC_RUNNING — keeps UI flags alive during
    // transient states so compute*State functions don't erroneously
    // evaluate idle-state logic (showing 0-item stages as "complete").
    const ACTIVE_PHASES = new Set(['running', 'queued', 'pausing', 'recovering'])
    const fastActive = ACTIVE_PHASES.has(fast?.phase ?? '')
    const deepActive = ACTIVE_PHASES.has(deep?.phase ?? '')

    // Phase 145 M1 follow-up P2: the event's state lands as one
    // PIPELINE_SNAPSHOT, dropped whole if a poll already brought a newer view
    // of a run in it. The transition checks below compare SSE events only.
    const actions: EnrichmentAction[] = []

    // Sync running flags from current pipeline state.
    // SSE envelope from orchestrator.status() carries per-stage slot phase
    // (BuildSlot.to_dict().phase) — prefer that authoritative signal when the
    // group-level current_stage lags or is null between transitions.
    const sseStages = (pipelineEvent.stages ?? {}) as Record<string, unknown>
    // Phase 118 F-NEW-6: gate per-stage `running` on group active.
    actions.push({
      type: 'SYNC_RUNNING',
      inferredEdgesRunning: fastActive && (_isStageActive(sseStages.inferred_edges) || fast?.current_stage === 'inferred_edges'),
      augmenting: fastActive && (_isStageActive(sseStages.catalogue) || fast?.current_stage === 'augment' || fast?.current_stage === 'catalogue'),
      validating: fastActive && (_isStageActive(sseStages.validation) || fast?.current_stage === 'validation'),
      epistemicRunning: deepActive && (_isStageActive(sseStages.enrichment) || deep?.current_stage === 'enrichment'),
      groupReasoningRunning: deepActive && (_isStageActive(sseStages.group_reasoning) || deep?.current_stage === 'group_reasoning'),
      clusterRunning: deepActive && (_isStageActive(sseStages.clustering) || deep?.current_stage === 'clustering'),
      atlasRunning: deepActive && (_isStageActive(sseStages.atlas) || deep?.current_stage === 'atlas'),
      deepeningRunning: deepActive && (_isStageActive(sseStages.deepening) || deep?.current_stage === 'deepening'),
      fastKnowledgeBuilding: fastActive && (_isStageActive(sseStages.knowledge) || fast?.current_stage === 'knowledge'),
      deepKnowledgeBuilding: deepActive && (_isStageActive(sseStages.deep_knowledge) || deep?.current_stage === 'deep_knowledge'),
      // Phase 145 I3 anchors.
      fastCurrentStage: fastActive ? (fast?.current_stage ?? undefined) : undefined,
      deepCurrentStage: deepActive ? (deep?.current_stage ?? undefined) : undefined,
      // §9.3 #28/#29: unconditional phase strings (SSE source).
      fastSyncPhase: fast?.phase ?? undefined,
      deepEnrichmentPhase: deep?.phase ?? undefined,
      finalizePhase: pipelineEvent.finalize?.phase ?? undefined,
    })
    // Phase 145 v2 (M1): live group runs only — SSE carries no last_runs.
    actions.push({ type: 'PIPELINE_GROUPS', payload: _groupRuns(pipelineEvent) })

    // Sync paused flags — check 'paused' (state machine), 'pausing'
    // (intermediate — worker flushing), and legacy 'failed' + error
    // (build_orchestrator layer emits FAILED with "Paused by user").
    const finSSE = pipelineEvent.finalize
    actions.push(_syncPausedAction(pipelineEvent))

    // F-58: detect finalize running state and current stage so the
    // GraphEnrichmentPipeline can show a spinner + "Running..." on the
    // active finalize stage instead of static "Not generated / Not seeded".
    //
    // Widen the phase check to include queued/pausing/recovering (matching
    // the hydrate path's ACTIVE_PHASES — SSE was narrower and left stages
    // grey while the group was queued). Also accept a per-stage slot_phase
    // signal as a fallback when the group hasn't flipped to phase:"running"
    // yet (observed during rebuild: finalize stage worker already live but
    // the group run object briefly reports phase:"queued").
    const finalizePhaseActive = ACTIVE_PHASES.has(finSSE?.phase ?? '')
    // Phase 118 F-NEW-6: gate per-stage fallback on group active.
    const finalizeIds = ['atlas', 'rules', 'concepts', 'audit', 'antibodies']
    const activeFinStage = finalizePhaseActive
      ? finalizeIds.find(id => _isStageActive(sseStages[id]))
      : undefined
    actions.push({
      type: 'FINALIZE_RUNNING',
      running: finalizePhaseActive,
      currentStage: finalizePhaseActive
        ? finSSE?.current_stage ?? activeFinStage ?? undefined
        : undefined,
    })

    dispatch({ type: 'PIPELINE_SNAPSHOT', groups: _groupRuns(pipelineEvent), actions })

    // ── Detect transitions for status refresh ──

    const prevFastPhase = prev?.fast_sync?.phase
    const prevDeepPhase = prev?.deep_enrichment?.phase
    const prevDeepStage = prev?.deep_enrichment?.current_stage
    const currentDeepStage = deep?.current_stage

    // ── Per-stage transition refreshes (deep enrichment) ──
    // When pipeline moves past a stage, refresh that stage's status.
    // Stage order: enrichment → group_reasoning → clustering → atlas → deepening → deep_knowledge
    if (deepActive && prevDeepStage && currentDeepStage !== prevDeepStage) {
      // enrichment → group_reasoning: flush epistemic status
      if (prevDeepStage === 'enrichment') void fetchEpistemicStatus()
      // group_reasoning → clustering: refresh group reasoning via pipeline status
      if (prevDeepStage === 'group_reasoning') void refreshStageDataFromPipeline()
      // clustering → atlas: flush module status
      if (prevDeepStage === 'clustering') void fetchModuleStatus()
      // atlas → deepening: refresh atlas via pipeline status
      if (prevDeepStage === 'atlas') void refreshStageDataFromPipeline()
      // deepening → deep_knowledge: flush deepening status
      if (prevDeepStage === 'deepening') void fetchDeepeningStatus()
    }

    // ── Per-stage transition refreshes (fast sync) ──
    const prevFastStage = prev?.fast_sync?.current_stage
    const currentFastStage = fast?.current_stage
    if (fastActive && prevFastStage && currentFastStage !== prevFastStage) {
      // inferred_edges → catalogue: refresh inferred edges from pipeline status
      if (prevFastStage === 'inferred_edges') void refreshStageDataFromPipeline()
      // catalogue → validation: flush augmentation status
      if (prevFastStage === 'catalogue') void fetchAugmentationStatus()
    }

    // Fast sync completed → refresh fast-stage statuses
    // State machine allows queued→completed and queued→failed transitions,
    // so check for those in addition to running→completed/failed.
    const prevFastWasActive = prevFastPhase === 'running' || prevFastPhase === 'queued' || prevFastPhase === 'pausing'
    if (fast?.phase === 'completed' && prevFastWasActive) {
      dispatch({ type: 'FAST_COMPLETED' })
      void fetchAugmentationStatus()
      void fetchKnowledgeStatus()
      void refreshStageDataFromPipeline() // picks up final inferred_edges
      onFastCompletedRef.current?.()
    }
    if (fast?.phase === 'failed' && prevFastWasActive) {
      dispatch({ type: 'FAST_FAILED' })
    }

    // F-84: Rebuild cancellation — when phase transitions from paused
    // (or running/pausing) directly to cancelled, the backend has
    // reverted to pre-rebuild data. Fully refresh so stages flip from
    // paused styling back to green based on the restored data.
    const prevAnyActive =
      prevFastPhase === 'running' || prevFastPhase === 'pausing' || prevFastPhase === 'paused' ||
      prevDeepPhase === 'running' || prevDeepPhase === 'pausing' || prevDeepPhase === 'paused'
    const cancelledNow =
      fast?.phase === 'cancelled' || deep?.phase === 'cancelled' ||
      (fast?.phase === undefined && prevFastPhase === 'paused') ||
      (deep?.phase === undefined && prevDeepPhase === 'paused')
    if (prevAnyActive && cancelledNow) {
      dispatch({ type: 'FAST_FAILED' })   // clears fast running+paused flags
      dispatch({ type: 'DEEP_FAILED' })   // clears deep running+paused flags
      void fetchAugmentationStatus()
      void fetchEpistemicStatus()
      void fetchModuleStatus()
      void fetchDeepeningStatus()
      void fetchKnowledgeStatus()
      void refreshStageDataFromPipeline()
    }

    // Deep enrichment completed → refresh deep-stage statuses
    const prevDeepWasActive = prevDeepPhase === 'running' || prevDeepPhase === 'queued' || prevDeepPhase === 'pausing'
    if (deep?.phase === 'completed' && prevDeepWasActive) {
      dispatch({ type: 'DEEP_COMPLETED' })
      void fetchEpistemicStatus()
      void fetchModuleStatus()
      void fetchDeepeningStatus()
      void fetchKnowledgeStatus()
      void refreshStageDataFromPipeline() // picks up final atlas + group_reasoning status
      onDeepCompletedRef.current?.()
    }
    if (deep?.phase === 'failed' && prevDeepWasActive) {
      dispatch({ type: 'DEEP_FAILED' })
    }

    // F-58: finalize completed → refresh finalize stage statuses
    const prevFinPhase = prev?.finalize?.phase
    const prevFinWasActive = prevFinPhase === 'running' || prevFinPhase === 'queued' || prevFinPhase === 'pausing'
    if (finSSE?.phase === 'completed' && prevFinWasActive) {
      dispatch({ type: 'FINALIZE_COMPLETED' })
      void refreshStageDataFromPipeline()
      onFinalizeCompletedRef.current?.()
    }
    if (finSSE?.phase === 'failed' && prevFinWasActive) {
      dispatch({ type: 'FINALIZE_FAILED' })
    }

    // Phase 145 v2 (M1, review): a slot whose active run leaves status()
    // arrives as null, which none of the checks above react to. A solo
    // finalize Regenerate does that whenever no finalize group run is in
    // memory (after a restart). SSE carries no last_runs, so without a
    // refresh the rows kept the last poll's: all null if a tick landed
    // mid-run (cold state), or the pre-run journal verdict if the run beat
    // the first tick, for up to an idle poll interval. 'cancelling' counts:
    // a cancel passes through it.
    const leftActive = (['fast_sync', 'deep_enrichment', 'finalize'] as const).some((g) => {
      const before = prev?.[g]?.phase ?? ''
      return (ACTIVE_PHASES.has(before) || before === 'cancelling') && !pipelineEvent[g]
    })
    if (leftActive) void refreshStageDataFromPipeline()
  }, [pipelineEvent, selectedProjectId,
    fetchAugmentationStatus, fetchKnowledgeStatus,
    fetchEpistemicStatus, fetchModuleStatus, fetchDeepeningStatus,
    refreshStageDataFromPipeline])

  // ── Polling: progress bar updates while stages are running ──
  //
  // Phase 98: Panel-aware adaptive polling.
  //   Panel OPEN  + running → 1s  (progress bars need fast updates)
  //   Panel OPEN  + idle    → 10s (check for new runs)
  //   Panel CLOSED           → OFF (SSE still updates state)
  //   Tab hidden             → OFF

  // F-80: Keep running-flag state and fetchers in refs so the polling
  // effect only re-registers when the project or panel-visibility changes.
  // Previously the effect depended on every individual state.*Running
  // boolean and every useCallback fetcher — so the interval was torn
  // down and recreated on nearly every SYNC_RUNNING / progress dispatch.
  // Under rapid SSE updates the new setInterval never got to fire before
  // the next dispatch cleared it, causing the UI to freeze mid-run until
  // a full page refresh. Now the interval runs the full lifetime of the
  // panel, and `tick` reads live state through stable refs.
  const runningStateRef = useRef({
    inferredEdgesRunning: state.inferredEdgesRunning,
    augmenting: state.augmenting,
    epistemicRunning: state.epistemicRunning,
    groupReasoningRunning: state.groupReasoningRunning,
    clusterRunning: state.clusterRunning,
    atlasRunning: state.atlasRunning,
    deepeningRunning: state.deepeningRunning,
    fastKnowledgeBuilding: state.fastKnowledgeBuilding,
    deepKnowledgeBuilding: state.deepKnowledgeBuilding,
    finalizeRunning: state.finalizeRunning,
  })
  runningStateRef.current = {
    inferredEdgesRunning: state.inferredEdgesRunning,
    augmenting: state.augmenting,
    epistemicRunning: state.epistemicRunning,
    groupReasoningRunning: state.groupReasoningRunning,
    clusterRunning: state.clusterRunning,
    atlasRunning: state.atlasRunning,
    deepeningRunning: state.deepeningRunning,
    fastKnowledgeBuilding: state.fastKnowledgeBuilding,
    deepKnowledgeBuilding: state.deepKnowledgeBuilding,
    finalizeRunning: state.finalizeRunning,
  }
  const tickCount = useRef(0)
  const fetchersRef = useRef({
    fetchAugmentationStatus,
    fetchEpistemicStatus,
    fetchModuleStatus,
    fetchDeepeningStatus,
    fetchKnowledgeStatus,
    refreshStageDataFromPipeline,
  })
  fetchersRef.current = {
    fetchAugmentationStatus,
    fetchEpistemicStatus,
    fetchModuleStatus,
    fetchDeepeningStatus,
    fetchKnowledgeStatus,
    refreshStageDataFromPipeline,
  }

  useEffect(() => {
    if (!selectedProjectId) return
    if (deps.isHydrating) return

    const panelVisible = deps.enrichmentPanelVisible !== false // default true for backward compat
    if (!panelVisible) return // Panel closed → no polling

    // Fixed 1s cadence — tick itself skips work when nothing is running
    // (the individual fetchers already no-op when their stage isn't active).
    // A stable 1s interval is simpler than an adaptive one and, critically,
    // avoids tearing down setInterval on every state flip.
    const POLL_MS = 1000

    let inFlight = false
    const tick = async () => {
      if (document.hidden || inFlight) return
      inFlight = true
      try {
        const rs = runningStateRef.current
        const fx = fetchersRef.current
        const anyRunning =
          rs.inferredEdgesRunning || rs.augmenting || rs.epistemicRunning ||
          rs.groupReasoningRunning || rs.clusterRunning || rs.atlasRunning ||
          rs.deepeningRunning || rs.fastKnowledgeBuilding || rs.deepKnowledgeBuilding ||
          rs.finalizeRunning

        const calls: Promise<unknown>[] = []
        if (anyRunning) {
          // refreshStageDataFromPipeline is what updates the group-level
          // `current_stage` and the SYNC_RUNNING flags. Without it the
          // local `clusterRunning` / `deepKnowledgeBuilding` etc. flags
          // stay stale, the panel can't see the orchestrator advance
          // past whichever stage was running when SSE last fired, and
          // the user sees 2+ stages of lag (queue/AI gateway show
          // deep_knowledge running, panel still shows clustering at 0%).
          // Always refresh while any stage is running.
          calls.push(fx.refreshStageDataFromPipeline())
          if (rs.augmenting) calls.push(fx.fetchAugmentationStatus())
          if (rs.epistemicRunning || rs.clusterRunning || rs.deepeningRunning) calls.push(fx.fetchEpistemicStatus())
          if (rs.clusterRunning) calls.push(fx.fetchModuleStatus())
          if (rs.deepeningRunning) calls.push(fx.fetchDeepeningStatus())
          if (rs.fastKnowledgeBuilding || rs.deepKnowledgeBuilding) calls.push(fx.fetchKnowledgeStatus())
        } else {
          // Idle — coarse refresh every ~10 ticks (10s) to catch new runs
          if ((tickCount.current++ % 10) === 0) {
            calls.push(fx.refreshStageDataFromPipeline())
          }
        }
        if (calls.length) await Promise.allSettled(calls)
      } finally {
        inFlight = false
      }
    }
    const interval = setInterval(tick, POLL_MS)

    return () => clearInterval(interval)
  }, [selectedProjectId, deps.enrichmentPanelVisible, deps.isHydrating])



  // ── Return ──────────────────────────────────────────────────

  return {
    // State (spread for flat access — same names as before)
    ...state,
    // Actions
    handleRunAugmentation,
    handleRunEpistemic,
    handleRunModuleSynthesis,
    handleRunDeepening,
    handleRunKnowledgeBuild,
    handleRunDeepEnrichment,
    handleRunFinalize,
    handlePausePipeline,
    handleResumePipeline,
    handleSwapModel,
    // Phase 117: scoped rebuild + stop
    triggerRebuild,
    stopRebuild,
    // Fetch (for external callers that need manual refresh)
    fetchAugmentationStatus,
    fetchEpistemicStatus,
    fetchModuleStatus,
    fetchDeepeningStatus,
    fetchKnowledgeStatus,
    // Phase 114: external callers (stage restore) need to repaint stage status
    // without waiting for the next polling tick.
    refreshStageDataFromPipeline,
    // Reset
    resetAll,
    // Force a fresh hydration from the server — call this after any
    // mutation (reset, run-trigger, etc.) that the polling tick might
    // not pick up because nothing is actively running.
    rehydrate,
  }
}
