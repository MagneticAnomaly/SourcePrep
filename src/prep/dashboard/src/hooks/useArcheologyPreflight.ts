import { useCallback, useRef, useState } from 'react'
import { useApiClient, type ArcheologyAuthorizeArgs, type ArcheologyPreflight } from '@prep/ui'

interface UseArcheologyPreflightOptions {
  onError?: (msg: string, variant?: 'error' | 'warning' | 'info' | 'success') => void
}

/**
 * State for the archeology consent surface: the pre-flight estimate, and the
 * authorization that spends it.
 *
 * `projectId` is the OPERATIONS panel's project, never the selected one. The
 * launcher lives in that panel, and the panel deliberately follows its own
 * project so a locked or unselected row can still reach its controls. The
 * identifier `selectedProjectId` must not appear anywhere in this file.
 */
export function useArcheologyPreflight(
  projectId: string | null,
  { onError }: UseArcheologyPreflightOptions = {},
) {
  const api = useApiClient()
  const onErrorRef = useRef(onError)
  onErrorRef.current = onError

  // Discards a response whose request has since been superseded, so a slow
  // first fetch cannot overwrite a fast second one — the same reason the
  // estimate is never cached.
  const requestRef = useRef(0)
  // The project the CURRENT estimate was measured for. Authorize posts against
  // this, not against `projectId`: the panel's × can close the panel (and null
  // `opsProjectId`) while the modal is still up, and consent given for one
  // project must never launch a run on another.
  const measuredRef = useRef<string | null>(null)

  const [preflightOpen, setPreflightOpen] = useState(false)
  const [preflight, setPreflight] = useState<ArcheologyPreflight | null>(null)
  const [preflightLoading, setPreflightLoading] = useState(false)

  const closePreflight = useCallback(() => {
    requestRef.current += 1
    measuredRef.current = null
    setPreflightOpen(false)
    setPreflightLoading(false)
    setPreflight(null)
  }, [])

  /**
   * Opens the modal and refetches. The estimate is never reused: it can be
   * refused three separate ways (`fits`, `locality.satisfied`, `gate.allowed`),
   * all of which move, and api/client.ts:516-517 says the same at the source.
   * A failed measure closes the modal rather than leaving it spinning — there
   * is nothing to consent to without an estimate.
   */
  const openPreflight = useCallback(async (overrideProjectId?: string) => {
    const target = overrideProjectId ?? projectId
    if (!target) return
    const token = ++requestRef.current
    measuredRef.current = target
    setPreflight(null)
    setPreflightOpen(true)
    setPreflightLoading(true)
    try {
      const data = await api.getArcheologyPreflight(target)
      if (requestRef.current !== token) return
      setPreflight(data)
      setPreflightLoading(false)
    } catch (e) {
      if (requestRef.current !== token) return
      measuredRef.current = null
      onErrorRef.current?.(
        e instanceof Error ? e.message : 'Couldn\u2019t measure the tree.',
        'warning',
      )
      setPreflightLoading(false)
      setPreflightOpen(false)
    }
  }, [api, projectId])

  /**
   * Posts the consent block. A refusal leaves the modal open: the user typed an
   * origin and ticked an acknowledgement, and making them do it again because
   * the server said no is punishing them for the server's answer.
   */
  const authorizePreflight = useCallback(async (args: ArcheologyAuthorizeArgs) => {
    const target = measuredRef.current
    if (!target) return
    try {
      await api.runArcheology(target, args)
      requestRef.current += 1
      measuredRef.current = null
      setPreflightOpen(false)
      setPreflight(null)
    } catch (e) {
      onErrorRef.current?.(
        e instanceof Error ? e.message : 'Couldn\u2019t start the run.',
        'error',
      )
    }
  }, [api])

  return {
    preflightOpen,
    preflight,
    preflightLoading,
    openPreflight,
    closePreflight,
    authorizePreflight,
  }
}
