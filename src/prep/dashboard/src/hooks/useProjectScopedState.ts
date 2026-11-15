import { useCallback, useRef, useState } from 'react'

/**
 * State fetched for one project, readable only while that project is selected.
 *
 * Phase 145 M1 follow-up P3: App.tsx reset its per-project payloads from an
 * effect keyed on hydration.hydratedProjectId, which trails the selection by
 * the 250 ms hydration debounce, while the panels render the raw selection.
 * For that window they showed the outgoing project's atlas (SourcePrep's
 * "751 segments · 2191 files" on PowerMateReborn, SCORECARD_uat_m1_2026-10-18
 * screenshot 009). Here the value carries the project it was set for and
 * reads null for any other selection, from the switch render on, with no
 * effect to wait for. A late response for the previous project stays hidden.
 *
 * The setter takes the project the value belongs to, not the current one:
 * pass the id the fetch was made for. A value for any project other than
 * the selected one is dropped, so a late response for the previous project
 * cannot evict the current project's value either (P3 review: the
 * completion and trace-action refetches of atlas and provenance carry no
 * abort signal).
 */
export function useProjectScopedState<T>(
  projectId: string | null,
): [T | null, (forProjectId: string | null, value: T | null) => void] {
  const [entry, setEntry] = useState<{ projectId: string | null; value: T | null }>({
    projectId: null,
    value: null,
  })
  // The selection as of the latest render, read by the stable setter.
  const selected = useRef(projectId)
  selected.current = projectId
  const set = useCallback((forProjectId: string | null, value: T | null) => {
    if (forProjectId !== selected.current) return
    setEntry({ projectId: forProjectId, value })
  }, [])
  return [entry.projectId === projectId ? entry.value : null, set]
}
