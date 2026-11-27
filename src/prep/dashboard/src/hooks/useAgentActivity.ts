import { useState, useEffect, useCallback, useRef } from 'react'
import { useApiClient } from '@prep/ui'
import type { AgentActivityAlert, AgentActivityData, AgentRecentCall } from '@prep/ui'

interface RawRecentCall {
  timestamp: number
  client: string
  tool: string
  intent?: string | null
  result_chars?: number | null
  elapsed_ms?: number | null
  empty?: boolean
  error?: string | null
  query_preview?: string | null
}

interface RawAgentActivityPayload {
  project_id: string
  window_hours: number
  activity_status: 'active' | 'inactive' | 'locked'
  served_over_mcp: boolean
  last_call_at?: number | null
  last_client?: string | null
  last_tool?: string | null
  calls_24h: number
  empty_calls?: number
  empty_rate?: number | null
  error_calls?: number
  empty_search_streak?: number
  empty_search_alert?: boolean
  p50_ms?: number | null
  p90_ms?: number | null
  unattributed_calls_in_window?: number
  observations?: {
    total?: number
    fresh?: number
    stale?: number
  }
  recent_calls?: RawRecentCall[]
}

export interface UseAgentActivityOptions {
  activityStatus?: 'active' | 'inactive' | 'locked'
  fallbackObservations?: {
    total?: number
    fresh?: number
    stale?: number
  }
  /** Optional auth token for Tauri / Bearer-authenticated daemon requests. */
  authToken?: string
  /** Poll interval in milliseconds while document is visible (default: 30s). */
  pollIntervalMs?: number
}

function buildAlerts(
  served: boolean,
  activityStatus: 'active' | 'inactive' | 'locked',
  emptySearchStreak: number,
  emptySearchAlert: boolean,
): AgentActivityAlert[] {
  const alerts: AgentActivityAlert[] = []
  if (!served) {
    alerts.push({
      id: 'not_served',
      severity: 'warning',
      message:
        activityStatus === 'locked'
          ? 'Project is archived — agents cannot query it until unarchived.'
          : 'Serve over MCP is off — coding agents cannot query this project.',
    })
  }
  if (emptySearchAlert || emptySearchStreak >= 3) {
    alerts.push({
      id: 'empty_search_streak',
      severity: 'warning',
      message: `${emptySearchStreak} consecutive empty searches in 24h — check index scope or freshness.`,
    })
  }
  return alerts
}

export function buildFallbackAgentActivity(
  activityStatus: 'active' | 'inactive' | 'locked' = 'active',
  observations?: { total?: number; fresh?: number; stale?: number },
): AgentActivityData {
  const served = activityStatus === 'active'
  const total = observations?.total ?? 0
  const stale = observations?.stale ?? 0
  const fresh = observations?.fresh ?? Math.max(0, total - stale)
  return {
    served,
    activityStatus,
    lastCallAt: null,
    lastClientDisplay: null,
    calls24h: 0,
    emptyRate: null,
    consecutiveEmptySearches: 0,
    p50LatencyMs: null,
    p90LatencyMs: null,
    unattributedCalls: 0,
    observationsTotal: total,
    observationsFresh: fresh,
    observationsStale: stale,
    recentCalls: [],
    alerts: buildAlerts(served, activityStatus, 0, false),
  }
}

function mapPayloadToAgentActivity(raw: RawAgentActivityPayload): AgentActivityData {
  const status: 'active' | 'inactive' | 'locked' =
    raw.activity_status === 'inactive' || raw.activity_status === 'locked'
      ? raw.activity_status
      : 'active'
  const served = Boolean(raw.served_over_mcp)
  const streak = raw.empty_search_streak ?? 0
  const obsTotal = raw.observations?.total ?? 0
  const obsStale = raw.observations?.stale ?? 0
  const obsFresh = raw.observations?.fresh ?? Math.max(0, obsTotal - obsStale)

  const recentCalls: AgentRecentCall[] = (raw.recent_calls ?? []).map((call) => ({
    at: call.timestamp,
    tool: call.tool,
    intent: call.intent ?? null,
    empty: Boolean(call.empty),
    error: call.error ?? null,
    elapsed_ms: call.elapsed_ms ?? 0,
    result_chars: call.result_chars ?? 0,
    client: call.client,
    query_preview: call.query_preview ?? null,
  }))

  return {
    served,
    activityStatus: status,
    lastCallAt: raw.last_call_at ?? null,
    lastClientDisplay: raw.last_client ?? null,
    calls24h: raw.calls_24h ?? 0,
    emptyRate: raw.empty_rate ?? null,
    consecutiveEmptySearches: streak,
    p50LatencyMs: raw.p50_ms && raw.p50_ms > 0 ? raw.p50_ms : null,
    p90LatencyMs: raw.p90_ms && raw.p90_ms > 0 ? raw.p90_ms : null,
    unattributedCalls: raw.unattributed_calls_in_window ?? 0,
    observationsTotal: obsTotal,
    observationsFresh: obsFresh,
    observationsStale: obsStale,
    recentCalls,
    alerts: buildAlerts(served, status, streak, Boolean(raw.empty_search_alert)),
  }
}

/**
 * Fetches read-only local MCP agent telemetry (`GET /projects/{id}/agent-activity`).
 *
 * Gracefully degrades to Serve status + observation counts if the live daemon
 * predates the endpoint (HTTP 404) or is temporarily unreachable, without
 * surfacing noisy error toasts.
 */
export function useAgentActivity(
  projectId: string | null,
  options: UseAgentActivityOptions = {},
): {
  agentActivity: AgentActivityData
  loading: boolean
  endpointAvailable: boolean
  refresh: () => void
} {
  const api = useApiClient()
  const {
    activityStatus = 'active',
    fallbackObservations,
    authToken,
    pollIntervalMs = 30_000,
  } = options

  const fallbackTotal = fallbackObservations?.total
  const fallbackFresh = fallbackObservations?.fresh
  const fallbackStale = fallbackObservations?.stale

  const [remoteData, setRemoteData] = useState<AgentActivityData | null>(null)
  const [loading, setLoading] = useState(false)
  const [endpointAvailable, setEndpointAvailable] = useState(true)
  const endpointMissingRef = useRef(false)
  const abortRef = useRef<AbortController | null>(null)

  const fetchActivity = useCallback(async () => {
    if (!projectId) {
      setRemoteData(null)
      return
    }
    if (endpointMissingRef.current) return

    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    setLoading(true)
    try {
      const url = new URL(
        `/projects/${encodeURIComponent(projectId)}/agent-activity?window_hours=24&recent_limit=10&include_query_previews=true`,
        api.baseUrl,
      )
      const headers: Record<string, string> = { Accept: 'application/json' }
      if (authToken) headers.Authorization = `Bearer ${authToken}`

      const res = await fetch(url.toString(), {
        headers,
        signal: controller.signal,
      })

      if (res.status === 404) {
        // Older live daemon without /agent-activity yet — fall back silently
        endpointMissingRef.current = true
        setEndpointAvailable(false)
        setRemoteData(null)
        return
      }

      if (!res.ok) {
        return
      }

      const json = await res.json()
      const payload: RawAgentActivityPayload | undefined = json?.data ?? json
      if (payload && typeof payload.calls_24h === 'number') {
        setEndpointAvailable(true)
        setRemoteData(mapPayloadToAgentActivity(payload))
      }
    } catch (err: unknown) {
      if ((err as { name?: string })?.name === 'AbortError') return
      // Transient failure — keep existing or fallback state silently
    } finally {
      if (abortRef.current === controller) {
        setLoading(false)
      }
    }
  }, [api.baseUrl, authToken, projectId])

  useEffect(() => {
    endpointMissingRef.current = false
    setEndpointAvailable(true)
    setRemoteData(null)
    if (!projectId) return

    void fetchActivity()

    const interval = window.setInterval(() => {
      if (!document.hidden && !endpointMissingRef.current) {
        void fetchActivity()
      }
    }, pollIntervalMs)

    const onVisibility = () => {
      if (!document.hidden && !endpointMissingRef.current) {
        void fetchActivity()
      }
    }
    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      window.clearInterval(interval)
      document.removeEventListener('visibilitychange', onVisibility)
      abortRef.current?.abort()
    }
  }, [projectId, fetchActivity, pollIntervalMs])

  const fallback = buildFallbackAgentActivity(activityStatus, {
    total: fallbackTotal,
    fresh: fallbackFresh,
    stale: fallbackStale,
  })

  // Keep Serve / archive status immediately responsive to header toggle clicks
  const agentActivity: AgentActivityData = remoteData
    ? {
        ...remoteData,
        activityStatus,
        served: activityStatus === 'active',
        alerts: buildAlerts(
          activityStatus === 'active',
          activityStatus,
          remoteData.consecutiveEmptySearches,
          remoteData.consecutiveEmptySearches >= 3,
        ),
      }
    : fallback

  const refresh = useCallback(() => {
    endpointMissingRef.current = false
    void fetchActivity()
  }, [fetchActivity])

  return { agentActivity, loading, endpointAvailable, refresh }
}
