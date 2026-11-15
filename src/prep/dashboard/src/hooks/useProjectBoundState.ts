import { useCallback, useRef, useState, type Dispatch, type SetStateAction } from 'react'

/**
 * useState for data that belongs to one project.
 *
 * Phase 145 M1 follow-up P3 (other panels): the per-project hooks cleared
 * their state in an effect, which runs after the render that changes the
 * project, and wrote from polls, refetches and regenerate completions with no
 * project check. Those fed for the debounced hydration.hydratedProjectId
 * also kept the old data while the selection had already moved (250 ms).
 * Each path showed the previous project's data on the next project's panels.
 *
 * - The setter is bound to `projectId` as of the render that created it, so
 *   a write from an older project's closure (a late response) is dropped.
 *   Callbacks that write must be recreated when the project changes: list
 *   the project id, or the setter, in their deps.
 * - The value reads as `initial` unless it was written for the bound
 *   project and that project is the visible one (`visibleProjectId`, the raw
 *   selection; defaults to `projectId`). That covers the render that changes
 *   project and, for a hook fed the debounced id, the debounce window.
 * - The third element puts the value back to `initial`, and unlike the
 *   setter it still applies once the project has moved on, as long as the
 *   value is still that project's. It is for an in-flight flag cleared in a
 *   run's finally: with the setter that clear was dropped when the run ended
 *   on another project, nothing else reset the flag, and it read as set
 *   again on returning. It never writes another project's value, and
 *   `initial` is what any other project reads anyway.
 *
 * A masked read returns the first `initial` passed, so its identity is stable.
 */
export function useProjectBoundState<T>(
  projectId: string | null,
  initial: T,
  visibleProjectId: string | null | undefined = projectId,
): [T, Dispatch<SetStateAction<T>>, () => void] {
  const initialRef = useRef(initial)
  const [entry, setEntry] = useState<{ projectId: string | null; value: T }>(() => ({
    projectId,
    value: initial,
  }))
  const latestProjectIdRef = useRef(projectId)
  latestProjectIdRef.current = projectId

  const set = useCallback<Dispatch<SetStateAction<T>>>((action) => {
    if (latestProjectIdRef.current !== projectId) return
    setEntry((prev) => {
      const base = prev.projectId === projectId ? prev.value : initialRef.current
      const value = typeof action === 'function' ? (action as (p: T) => T)(base) : action
      return { projectId, value }
    })
  }, [projectId])

  const reset = useCallback(() => {
    setEntry((prev) => (prev.projectId === projectId ? { projectId, value: initialRef.current } : prev))
  }, [projectId])

  const visible = entry.projectId === projectId && projectId === visibleProjectId
  return [visible ? entry.value : initialRef.current, set, reset]
}
