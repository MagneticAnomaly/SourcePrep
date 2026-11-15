import { useCallback, useEffect, useRef, useState } from 'react'
import { useApiClient, type ArcheologySnapshot } from '@prep/ui'

/**
 * Loads the archeology snapshot for a project — the dossier/protocol/
 * reflexion payload rendered by SubsystemBlueprintsPanel.
 *
 * Refetches when the project changes and when `snapshotComplete` flips
 * true (a run finished while the dashboard was open). A 404 — no snapshot
 * yet — is a valid empty state, not an error.
 */
export function useArcheologySnapshot(
  projectId: string | null | undefined,
  snapshotComplete: boolean | undefined,
) {
  const api = useApiClient()
  const [snapshot, setSnapshot] = useState<ArcheologySnapshot | null>(null)
  const [loading, setLoading] = useState(false)
  const completeRef = useRef(snapshotComplete)
  completeRef.current = snapshotComplete

  const refresh = useCallback(async () => {
    if (!projectId || !completeRef.current) {
      setSnapshot(null)
      return
    }
    setLoading(true)
    try {
      setSnapshot(await api.getArcheologySnapshot(projectId))
    } catch {
      setSnapshot(null)
    } finally {
      setLoading(false)
    }
  }, [api, projectId])

  useEffect(() => {
    setSnapshot(null)
    void refresh()
  }, [refresh, snapshotComplete])

  return { snapshot, loading, refresh }
}
