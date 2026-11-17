/**
 * DEC-8 review round 3, minor (b): the rebuild dialog's "Keep current data"
 * fallback for a rebuild with no restore record is the barrier clear. When
 * clearBarrier swallowed the API's error (a 409 while a rollback holds the
 * fence included), the dialog closed as if the barrier were gone.
 */
import type { ReactNode } from 'react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { renderHook, act, cleanup } from '@testing-library/react'
import { ApiClientError, ApiClientProvider, type ApiClient } from '@prep/ui'
import { usePipelineHealth } from '../usePipelineHealth'

afterEach(cleanup)

function harness(clearResetBarrier: ApiClient['clearResetBarrier']) {
  const api = {
    getPipelineHealth: vi.fn().mockResolvedValue({ barrier: { active: true, reason: 'rebuild' } }),
    clearResetBarrier: vi.fn(clearResetBarrier),
  } as unknown as ApiClient
  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={api}>{children}</ApiClientProvider>
  )
  const view = renderHook(() => usePipelineHealth('proj-1', false), { wrapper })
  return { api, view }
}

describe('usePipelineHealth.clearBarrier', () => {
  it('rejects when the barrier could not be cleared, after refreshing health', async () => {
    const refused = new ApiClientError('A rebuild rollback is in progress for this project', {
      status: 409, code: 'REBUILD_ROLLBACK_IN_PROGRESS',
    })
    const { api, view } = harness(() => Promise.reject(refused))

    let caught: unknown = null
    await act(async () => {
      await view.result.current.clearBarrier().catch((e: unknown) => { caught = e })
    })

    expect(caught).toBe(refused)
    expect(api.getPipelineHealth).toHaveBeenCalledWith('proj-1')
  })

  it('resolves once the barrier is cleared', async () => {
    const { api, view } = harness(() => Promise.resolve({ cleared: true } as never))

    await act(async () => {
      await view.result.current.clearBarrier()
    })

    expect(api.clearResetBarrier).toHaveBeenCalledWith('proj-1')
  })
})
