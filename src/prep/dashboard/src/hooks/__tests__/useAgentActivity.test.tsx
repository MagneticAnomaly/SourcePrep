import { describe, it, expect, vi, afterEach } from 'vitest'
import { renderHook, waitFor, cleanup } from '@testing-library/react'
import { createElement, type ReactNode } from 'react'
import { ApiClientProvider, PrepApiClient } from '@prep/ui'
import { useAgentActivity } from '../useAgentActivity'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

function makeWrapper() {
  const client = new PrepApiClient({ baseUrl: 'http://127.0.0.1:5274' })
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(ApiClientProvider, { client, children })
  }
}

describe('useAgentActivity', () => {
  it('maps GET /projects/{id}/agent-activity payload into AgentActivityData', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        ok: true,
        data: {
          project_id: 'proj-1',
          window_hours: 24,
          activity_status: 'active',
          served_over_mcp: true,
          last_call_at: 1795700000,
          last_client: 'Claude Code',
          last_tool: 'prep_search',
          calls_24h: 14,
          empty_rate: 0.25,
          empty_search_streak: 3,
          empty_search_alert: true,
          p50_ms: 120.5,
          p90_ms: 340.0,
          unattributed_calls_in_window: 2,
          observations: { total: 8, fresh: 6, stale: 2 },
          recent_calls: [
            {
              timestamp: 1795700000,
              client: 'Claude Code',
              tool: 'prep_search',
              intent: 'lookup',
              result_chars: 1800,
              elapsed_ms: 95,
              empty: false,
              error: null,
              query_preview: 'find auth [REDACTED-SECRET]',
            },
          ],
        },
      }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const { result } = renderHook(
      () => useAgentActivity('proj-1', { activityStatus: 'active', pollIntervalMs: 600_000 }),
      { wrapper: makeWrapper() },
    )

    await waitFor(() => {
      expect(result.current.agentActivity.calls24h).toBe(14)
    })

    expect(result.current.endpointAvailable).toBe(true)
    expect(result.current.agentActivity.lastClientDisplay).toBe('Claude Code')
    expect(result.current.agentActivity.p50LatencyMs).toBe(120.5)
    expect(result.current.agentActivity.unattributedCalls).toBe(2)
    expect(result.current.agentActivity.observationsTotal).toBe(8)
    expect(result.current.agentActivity.observationsStale).toBe(2)
    expect(result.current.agentActivity.recentCalls[0]).toMatchObject({
      at: 1795700000,
      tool: 'prep_search',
      query_preview: 'find auth [REDACTED-SECRET]',
    })
    expect(result.current.agentActivity.alerts.some((a) => a.id === 'empty_search_streak')).toBe(true)
  })

  it('gracefully falls back to Serve status and observations on HTTP 404 without errors', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({ detail: 'Not Found' }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const { result } = renderHook(
      () =>
        useAgentActivity('proj-1', {
          activityStatus: 'inactive',
          fallbackObservations: { total: 5, fresh: 4, stale: 1 },
          pollIntervalMs: 600_000,
        }),
      { wrapper: makeWrapper() },
    )

    await waitFor(() => {
      expect(result.current.endpointAvailable).toBe(false)
    })

    expect(result.current.agentActivity.served).toBe(false)
    expect(result.current.agentActivity.calls24h).toBe(0)
    expect(result.current.agentActivity.recentCalls).toEqual([])
    expect(result.current.agentActivity.observationsTotal).toBe(5)
    expect(result.current.agentActivity.observationsStale).toBe(1)
    expect(result.current.agentActivity.alerts.some((a) => a.id === 'not_served')).toBe(true)
  })
})
