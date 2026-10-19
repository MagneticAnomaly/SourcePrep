import { useCallback, useEffect } from 'react'
import { useApiClient } from '@prep/ui'
import type { SpaghettiFileScore } from '@prep/ui'
import { useProjectBoundState } from './useProjectBoundState'

export interface UseSpaghettiSystemReturn {
  spaghettiFiles: SpaghettiFileScore[]
  spaghettiFileCount: number
  spaghettiScoredCount: number
  spaghettiSeverityCounts: Record<string, number>
  spaghettiLoading: boolean
  handleSpaghettiRefresh: () => void
}

export function useSpaghettiSystem(
  selectedProjectId: string | null,
  options?: { signal?: AbortSignal; isHydrating?: boolean; visibleProjectId?: string | null }
): UseSpaghettiSystemReturn {
  const api = useApiClient()

  // Phase 145 P3: bound to the project they were fetched for, and hidden
  // while another project is selected (useProjectBoundState).
  const visible = options?.visibleProjectId
  const [files, setFiles] = useProjectBoundState<SpaghettiFileScore[]>(selectedProjectId, [], visible)
  const [fileCount, setFileCount] = useProjectBoundState(selectedProjectId, 0, visible)
  const [scoredCount, setScoredCount] = useProjectBoundState(selectedProjectId, 0, visible)
  const [severityCounts, setSeverityCounts] = useProjectBoundState<Record<string, number>>(selectedProjectId, {}, visible)
  const [loading, setLoading] = useProjectBoundState(selectedProjectId, false, visible)

  const fetchScores = useCallback((projectId: string, refresh = false, signal?: AbortSignal) => {
    setLoading(true)
    api.getSpaghettiScores(projectId, { limit: 100, refresh })
      .then((r) => {
        if (signal?.aborted) return
        setFiles(r.files || [])
        setFileCount(r.file_count || 0)
        setScoredCount(r.scored_count || 0)
        setSeverityCounts(r.severity_counts || {})
      })
      .catch(() => {
        if (signal?.aborted) return
        setFiles([])
        setFileCount(0)
        setScoredCount(0)
        setSeverityCounts({})
      })
      .finally(() => { if (!signal?.aborted) setLoading(false) })
    // The setters are bound to the current project: recreate with them.
  }, [api, setFiles, setFileCount, setScoredCount, setSeverityCounts, setLoading])

  // Hydrate on project change
  useEffect(() => {
    // Always clear previous project's data immediately to prevent cross-contamination
    setFiles([])
    setFileCount(0)
    setScoredCount(0)
    setSeverityCounts({})

    if (!selectedProjectId) return

    fetchScores(selectedProjectId, false, options?.signal)
  }, [selectedProjectId, fetchScores])

  const handleSpaghettiRefresh = useCallback(() => {
    if (!selectedProjectId) return
    fetchScores(selectedProjectId, true)
  }, [selectedProjectId, fetchScores])

  return {
    spaghettiFiles: files,
    spaghettiFileCount: fileCount,
    spaghettiScoredCount: scoredCount,
    spaghettiSeverityCounts: severityCounts,
    spaghettiLoading: loading,
    handleSpaghettiRefresh,
  }
}
