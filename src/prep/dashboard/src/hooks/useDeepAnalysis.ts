import { useState, useCallback, useEffect, useRef, type SetStateAction } from 'react'
import {
  useApiClient,
  type DeepAnalysisSchedule,
  type DeepAnalysisRunStatus,
  type TokenBudgetData,
} from '@prep/ui'
import { useProjectBoundState } from './useProjectBoundState'

interface UseDeepAnalysisOptions {
  onError?: (msg: string, variant?: 'error' | 'warning' | 'info' | 'success') => void
  /** F-56: per-project config so the schedule is scoped to the selected project. */
  projectConfig?: any
  /** The project projectConfig holds the server config of (useProjectManager's
   *  configLoadedFor); null while the selection's config loads. Until it
   *  names the selected project, that project's schedule is neither read
   *  nor editable. Required: a caller that passed projectConfig without it
   *  never read or edited one. */
  configLoadedFor: string | null
  setProjectConfig?: (config: any) => void
}

/** Manages deep analysis schedule, run/cancel actions, status polling, and auto-save to backend. */
export function useDeepAnalysis(selectedProjectId: string | null, { onError, projectConfig, configLoadedFor, setProjectConfig }: UseDeepAnalysisOptions = { configLoadedFor: null }) {
  const api = useApiClient()
  const onErrorRef = useRef(onError)
  onErrorRef.current = onError
  const setProjectConfigRef = useRef(setProjectConfig)
  setProjectConfigRef.current = setProjectConfig
  const selectedProjectIdRef = useRef(selectedProjectId)
  selectedProjectIdRef.current = selectedProjectId
  const configLoadedForRef = useRef(configLoadedFor)
  configLoadedForRef.current = configLoadedFor

  // ── State ───────────────────────────────────────────────────
  const DEFAULT_SCHEDULE: DeepAnalysisSchedule = {
    mode: 'manual',
    threshold_percent: 20,
    frequency: 'weekly',
    day_of_week: 0,
    hour: 2,
    budget_enabled: false,
    budget_max_tokens: 50_000,
    budget_max_minutes: 30,
    budget_max_items: 100,
    priority: 'lowest_confidence',
  }
  // The hook's own loads and resets go through setScheduleState; the
  // exported setDeepAnalysisSchedule is the user's edit, which alone is
  // saved (autosave below).
  const [deepAnalysisSchedule, setScheduleState] = useState<DeepAnalysisSchedule>(DEFAULT_SCHEDULE)
  const pendingEditRef = useRef<{ projectId: string | null } | null>(null)
  // While the selected project's config loads, the schedule on screen is a
  // placeholder, and the edit is saved whole: it wrote the defaults (or the
  // global, i.e. the last-edited project's schedule) plus the edit over the
  // project's own.
  const setDeepAnalysisSchedule = useCallback((next: SetStateAction<DeepAnalysisSchedule>) => {
    const pid = selectedProjectIdRef.current
    if (pid !== null && configLoadedForRef.current !== pid) return
    pendingEditRef.current = { projectId: pid }
    setScheduleState(next)
  }, [])
  // Phase 145 P3: run status, budget and token usage are bound to the
  // project they were fetched for (useProjectBoundState): no render after a
  // switch shows the previous project's, and its late responses and run
  // poll are dropped. The schedule is per-project config (F-56 below).
  const [deepAnalysisStatus, setDeepAnalysisStatus] = useProjectBoundState<DeepAnalysisRunStatus>(selectedProjectId, {})
  const [deepAnalysisRunning, setDeepAnalysisRunning] = useProjectBoundState(selectedProjectId, false)
  const [budgetUsage, setBudgetUsage] = useProjectBoundState<TokenBudgetData | null>(selectedProjectId, null)
  const [tokenUsageData, setTokenUsageData] = useProjectBoundState<Record<string, { prompt_tokens: number; completion_tokens: number; total_tokens: number; cached_tokens?: number; reasoning_tokens?: number; cost_usd?: number }> | null>(selectedProjectId, null)

  // ── Reset per-project state on project switch ───────────────
  // Declared before the load below so it runs first: run after it, it reset
  // the schedule the load had just set whenever the project's config was
  // already in hand (on mount, and on the switch render).
  useEffect(() => {
    setDeepAnalysisStatus({})
    setDeepAnalysisRunning(false)
    setBudgetUsage(null)
    setTokenUsageData(null)
    setScheduleState(DEFAULT_SCHEDULE)
  }, [selectedProjectId])

  // ── Load saved settings (per-project, fall back to global) ───
  //
  // F-56: deep_analysis_schedule is now scoped per-project, same pattern
  // as the project config in useTraceSystem.ts. The previous load only
  // ran on mount and read from the GLOBAL pipeline_config, so switching
  // projects carried over the previous project's schedule. The auto-save
  // effect below also wrote only to the global setting, so changing
  // schedule on project A also changed it on project B.
  //
  // New behavior:
  //   - Read from project.config.deep_analysis_schedule first
  //   - Fall back to global ui_config.deep_analysis + pipeline_config.deep_enrichment.mode
  //     for migration of projects that have never had a per-project schedule
  //   - Persist to project.config.deep_analysis_schedule on every change
  //     (the global write below in the auto-save effect is kept as a default
  //     for new projects + so the daemon-side auto-trigger logic in
  //     api/routers/settings.py:308/332 still has a sane fallback).
  //
  // The project's own schedule is read only from a config loaded for the
  // selected project. On the switch render App's projectConfig is still the
  // previous project's (useProjectManager resets it in an effect), so the
  // load took the previous project's schedule for the next one: the schedule
  // panels showed it while the next config loaded, and an edit saved it there.
  // Nor is the global default loaded in that window: every edit writes it, so
  // it is the last-edited project's schedule. It stands in only for a
  // project whose loaded config has no schedule (or with none selected).
  useEffect(() => {
    if (selectedProjectId !== null && configLoadedFor !== selectedProjectId) return
    const projSched = selectedProjectId !== null ? (projectConfig as any)?.deep_analysis_schedule : undefined
    if (projSched && typeof projSched === 'object') {
      // F-56 cycle guard: only update when values actually differ. A fresh
      // object ref from projectConfig (our own autosave writes the edited
      // schedule back into it) must not produce a fresh schedule ref.
      const merged = { ...DEFAULT_SCHEDULE, ...projSched }
      setScheduleState((prev) =>
        JSON.stringify(prev) === JSON.stringify(merged) ? prev : merged,
      )
      return
    }
    // No per-project schedule yet — load global default once
    let cancelled = false
    Promise.all([
      api.getGlobalConfig().catch(() => null),
      api.getSetting('pipeline_config').catch(() => null),
    ]).then(([cfg, pcResult]: [any, any]) => {
      if (cancelled) return
      const saved = cfg?.deep_analysis
      if (saved && typeof saved === 'object') {
        setScheduleState((prev) => {
          const merged = { ...prev, ...saved }
          return JSON.stringify(prev) === JSON.stringify(merged) ? prev : merged
        })
      }
      const pcMode = (pcResult?.value?.deep_enrichment || {}).mode
      if (pcMode === 'manual' || pcMode === 'auto' || pcMode === 'scheduled') {
        setScheduleState((prev) => prev.mode !== pcMode ? { ...prev, mode: pcMode } : prev)
      }
    }).catch(() => { /* silent — use defaults */ })
    return () => { cancelled = true }
  }, [api, selectedProjectId, projectConfig, configLoadedFor])

  // ── Handlers ────────────────────────────────────────────────

  const fetchDeepAnalysisStatus = useCallback(async () => {
    if (!selectedProjectId) return
    try {
      const status = await api.getDeepAnalysisStatus(selectedProjectId)
      setDeepAnalysisStatus(status)
    } catch {
      // Silent — status not critical
    }
    // Also fetch budget usage
    try {
      const usage = await api.getPipelineBudget(selectedProjectId)
      setBudgetUsage(usage)
    } catch {
      // Silent — budget endpoint may not exist yet
    }
    // Fetch physical token telemetry
    try {
      const res = await api.getTokenUsage(selectedProjectId)
      if (res && res.usage) {
        setTokenUsageData(res.usage)
      }
    } catch {
      // Silent
    }
  }, [api, selectedProjectId])

  const handleRunDeepAnalysis = useCallback(async () => {
    if (!selectedProjectId) return
    setDeepAnalysisRunning(true)
    try {
      await api.runDeepAnalysis(selectedProjectId)
      // Poll for progress updates (every 2s for responsive UI)
      let daInFlight = false
      const poll = setInterval(async () => {
        if (document.hidden || daInFlight) return
        daInFlight = true
        try {
          const status = await api.getDeepAnalysisStatus(selectedProjectId)
          setDeepAnalysisStatus(status)
          if (!status.running) {
            clearInterval(poll)
            setDeepAnalysisRunning(false)
          }
        } catch {
          clearInterval(poll)
          setDeepAnalysisRunning(false)
        } finally {
          daInFlight = false
        }
      }, 2000)
    } catch (e) {
      setDeepAnalysisRunning(false)
      onErrorRef.current?.(e instanceof Error ? e.message : 'Deep analysis failed')
    }
  }, [api, selectedProjectId])

  const handleCancelDeepAnalysis = useCallback(async () => {
    if (!selectedProjectId) return
    try {
      await api.cancelDeepAnalysis(selectedProjectId)
    } catch (e) {
      onErrorRef.current?.(e instanceof Error ? e.message : 'Failed to cancel deep analysis')
    }
  }, [api, selectedProjectId])

  // ── Auto-save schedule to backend ───────────────────────────
  //
  // Phase 145 P3 tidy-up: only a user edit is saved, and to the project it
  // was made on. This effect used to fire on every change of the schedule,
  // the hook's own loads and resets included: mounting a project re-saved
  // its schedule, a switch wrote the defaults to the next project while its
  // config loaded, and each save set configDirty, which armed App's
  // whole-config autosave with whatever config was loaded (useProjectManager's
  // DEFAULT_CONFIG during a slow switch: globs, trace and auto_rebuild
  // overwritten). The schedule is not a field handleSaveConfig sends, so the
  // diff-only write below is the whole save.
  const persistSchedule = useCallback((pid: string | null, schedule: DeepAnalysisSchedule) => {
    // F-56: persist schedule to the project's config first; the global
    // ui_config + pipeline_config below are what every project shared.
    if (pid) {
      if (pid === selectedProjectIdRef.current) {
        setProjectConfigRef.current?.((prev: any) => ({ ...prev, deep_analysis_schedule: schedule }))
      }
      // Diff-only update — sending the full snapshot leaked stale `active`
      // across project switches and re-promoted deactivated projects.
      api.updateProject(pid, { config: { deep_analysis_schedule: schedule as unknown as Record<string, unknown> } }).catch(() => { /* silent */ })
    }
    // Save full schedule to global config (ui_config) — kept as a default
    // for new projects.
    api.updateGlobalConfig({ deep_analysis: schedule }).catch(() => {})
    // Sync to pipeline_config so the daemon-side auto-trigger paths
    // (api/routers/settings.py:308/332) still see a sane default for
    // any project that lacks its own deep_analysis_schedule.
    api.updatePipelineConfig({
      deep_enrichment_mode: schedule.mode,
      schedule_frequency: schedule.frequency,
      schedule_day_of_week: schedule.day_of_week,
      schedule_hour: schedule.hour,
      schedule_threshold_enabled: schedule.schedule_threshold_enabled,
      schedule_time_enabled: schedule.schedule_time_enabled,
      threshold_percent: schedule.threshold_percent,
      budget_enabled: schedule.budget_enabled,
      budget_max_tokens: schedule.budget_max_tokens,
      budget_max_minutes: schedule.budget_max_minutes,
      budget_max_items: schedule.budget_max_items,
      priority: schedule.priority,
    }).catch(() => {})
  }, [api])

  useEffect(() => {
    const edit = pendingEditRef.current
    if (!edit) return
    const schedule = deepAnalysisSchedule
    const save = () => {
      if (pendingEditRef.current === edit) pendingEditRef.current = null
      persistSchedule(edit.projectId, schedule)
    }
    const timeout = setTimeout(save, 500)
    return () => {
      clearTimeout(timeout)
      // A project switch inside the debounce: save the edit to its own
      // project now, before the switch's reset replaces the schedule.
      if (pendingEditRef.current === edit && selectedProjectIdRef.current !== edit.projectId) save()
    }
  }, [deepAnalysisSchedule, selectedProjectId, persistSchedule])

  return {
    deepAnalysisSchedule,
    setDeepAnalysisSchedule,
    deepAnalysisStatus,
    setDeepAnalysisStatus,
    deepAnalysisRunning,
    budgetUsage,
    tokenUsageData,
    fetchDeepAnalysisStatus,
    handleRunDeepAnalysis,
    handleCancelDeepAnalysis,
  }
}
