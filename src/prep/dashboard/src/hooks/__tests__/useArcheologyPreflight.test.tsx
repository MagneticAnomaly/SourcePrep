/**
 * Task 11 guard — the archeology consent surface's state.
 *
 * Four rules are pinned here, each of which the modal depends on:
 *
 *   - The estimate is never cached. Every open clears the previous one and
 *     refetches. A stale estimate on a consent surface misstates what the run
 *     will cost, and it can be refused three separate ways (`fits`,
 *     `locality.satisfied`, `gate.allowed`) that all move.
 *   - A failed estimate closes the modal. There is nothing to consent to
 *     without one, and a modal left spinning forever is worse than an error the
 *     user can read.
 *   - A refused launch leaves it open. The user typed an origin and ticked an
 *     acknowledgement; throwing that away on a server-side refusal makes them
 *     do it all again.
 *   - Authorize posts against the project the estimate was MEASURED for, not
 *     against whatever the panel is pointing at by then.
 *
 * vitest.config.ts (Task 2) sets `globals: false` and `environment: 'happy-dom'`,
 * so every helper is imported and no docblock is needed. `cleanup` is called by
 * hand: @testing-library/react only auto-registers an afterEach when a global
 * one exists. Both @testing-library/react and happy-dom resolve from the
 * checkout-root node_modules, so neither needs a dashboard-local dependency.
 */
import type { ReactNode } from 'react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { renderHook, act, waitFor, cleanup } from '@testing-library/react'
import { ApiClientProvider, type ApiClient, type ArcheologyPreflight } from '@prep/ui'
import { useArcheologyPreflight } from '../useArcheologyPreflight'

afterEach(cleanup)

const PREFLIGHT: ArcheologyPreflight = {
  clusters: [],
  largest_prompt_tokens: 1_000,
  total_input_tokens: 5_000,
  total_output_tokens: 500,
  window_tokens: 200_000,
  fits: true,
  reason: '',
  resolution: 1,
  locality: { required: false, satisfied: true, detail: '', tasks: [] },
  endpoint: { id: 'e1', display_name: 'Local endpoint', context_window: 200_000 },
  gate: { allowed: true, tier: 'pro', current_tier: 'pro' },
}

/**
 * `Record<string, unknown>` plus one cast, matching Task 2's
 * saveConfigRefresh.test.tsx. A `Partial<ApiClient>` parameter would demand that
 * each vi.fn() satisfy its real signature, which buys nothing here and makes the
 * stubs unreadable.
 */
function wrapperFor(client: Record<string, unknown>) {
  return ({ children }: { children: ReactNode }) => (
    <ApiClientProvider client={client as unknown as ApiClient}>{children}</ApiClientProvider>
  )
}

describe('useArcheologyPreflight', () => {
  it('starts closed and fetches nothing', () => {
    const getArcheologyPreflight = vi.fn()
    const { result } = renderHook(() => useArcheologyPreflight('p1'), {
      wrapper: wrapperFor({ getArcheologyPreflight }),
    })
    expect(result.current.preflightOpen).toBe(false)
    expect(result.current.preflight).toBeNull()
    expect(result.current.preflightLoading).toBe(false)
    expect(getArcheologyPreflight).not.toHaveBeenCalled()
  })

  it('opens in the loading state and resolves to the estimate', async () => {
    let settle: (v: ArcheologyPreflight) => void = () => {}
    const getArcheologyPreflight = vi.fn(
      () => new Promise<ArcheologyPreflight>((res) => { settle = res }),
    )
    const { result } = renderHook(() => useArcheologyPreflight('p1'), {
      wrapper: wrapperFor({ getArcheologyPreflight }),
    })

    // The modal must be on screen, showing data-testid="archeology-preflight-loading"
    // (ArcheologyPreflightModal.tsx:84-87), before the fetch settles — otherwise
    // the button appears to do nothing for the length of a whole-tree measure.
    act(() => { void result.current.openPreflight() })
    expect(result.current.preflightOpen).toBe(true)
    expect(result.current.preflightLoading).toBe(true)
    expect(result.current.preflight).toBeNull()

    await act(async () => { settle(PREFLIGHT) })
    await waitFor(() => expect(result.current.preflightLoading).toBe(false))
    expect(result.current.preflight).toEqual(PREFLIGHT)
    expect(getArcheologyPreflight).toHaveBeenCalledWith('p1')
  })

  it('refetches on every open — a consent surface never shows a cached estimate', async () => {
    const getArcheologyPreflight = vi.fn().mockResolvedValue(PREFLIGHT)
    const { result } = renderHook(() => useArcheologyPreflight('p1'), {
      wrapper: wrapperFor({ getArcheologyPreflight }),
    })
    await act(async () => { await result.current.openPreflight() })
    expect(result.current.preflight).toEqual(PREFLIGHT)
    act(() => { result.current.closePreflight() })
    expect(result.current.preflight).toBeNull()
    expect(result.current.preflightOpen).toBe(false)
    await act(async () => { await result.current.openPreflight() })
    expect(getArcheologyPreflight).toHaveBeenCalledTimes(2)
  })

  it('surfaces a failed estimate and closes, rather than spinning forever', async () => {
    const onError = vi.fn()
    const getArcheologyPreflight = vi.fn().mockRejectedValue(new Error('preflight exploded'))
    const { result } = renderHook(() => useArcheologyPreflight('p1', { onError }), {
      wrapper: wrapperFor({ getArcheologyPreflight }),
    })
    await act(async () => { await result.current.openPreflight() })
    expect(onError).toHaveBeenCalledWith('preflight exploded', 'warning')
    expect(result.current.preflightOpen).toBe(false)
    expect(result.current.preflightLoading).toBe(false)
  })

  it('authorize posts the consent args and closes on success', async () => {
    const getArcheologyPreflight = vi.fn().mockResolvedValue(PREFLIGHT)
    const runArcheology = vi.fn().mockResolvedValue({ started: true })
    const { result } = renderHook(() => useArcheologyPreflight('p1'), {
      wrapper: wrapperFor({ getArcheologyPreflight, runArcheology }),
    })
    await act(async () => { await result.current.openPreflight() })
    await act(async () => {
      await result.current.authorizePreflight({
        origin: 'public GitHub repo', token_ceiling: 7_500, resolution: 1,
      })
    })
    expect(runArcheology).toHaveBeenCalledWith('p1', {
      origin: 'public GitHub repo', token_ceiling: 7_500, resolution: 1,
    })
    expect(result.current.preflightOpen).toBe(false)
  })

  it('a refused launch keeps the modal open so the consent is not lost', async () => {
    const onError = vi.fn()
    const getArcheologyPreflight = vi.fn().mockResolvedValue(PREFLIGHT)
    const runArcheology = vi.fn().mockRejectedValue(new Error('gate refused'))
    const { result } = renderHook(() => useArcheologyPreflight('p1', { onError }), {
      wrapper: wrapperFor({ getArcheologyPreflight, runArcheology }),
    })
    await act(async () => { await result.current.openPreflight() })
    await act(async () => {
      await result.current.authorizePreflight({ origin: 'here', token_ceiling: 1, resolution: 1 })
    })
    expect(onError).toHaveBeenCalledWith('gate refused', 'error')
    expect(result.current.preflightOpen).toBe(true)
  })

  it('posts against the project the estimate was measured for, not a later one', async () => {
    // Contract §8: the panel — and therefore this hook — follows opsProjectId,
    // and opsProjectId can change or go null (the panel's ×) while the modal is
    // still up. Consent was given for the tree that was MEASURED; re-targeting
    // it would spend a different project's tokens on an acknowledgement that
    // never covered them.
    const getArcheologyPreflight = vi.fn().mockResolvedValue(PREFLIGHT)
    const runArcheology = vi.fn().mockResolvedValue({ started: true })
    const { result, rerender } = renderHook(
      ({ pid }: { pid: string | null }) => useArcheologyPreflight(pid),
      {
        wrapper: wrapperFor({ getArcheologyPreflight, runArcheology }),
        initialProps: { pid: 'p1' as string | null },
      },
    )
    await act(async () => { await result.current.openPreflight() })
    rerender({ pid: 'p2' })
    await act(async () => {
      await result.current.authorizePreflight({ origin: 'x', token_ceiling: 1, resolution: 1 })
    })
    expect(runArcheology).toHaveBeenCalledWith('p1', expect.anything())
  })

  it('does nothing without a project to measure', async () => {
    const getArcheologyPreflight = vi.fn()
    const runArcheology = vi.fn()
    const { result } = renderHook(() => useArcheologyPreflight(null), {
      wrapper: wrapperFor({ getArcheologyPreflight, runArcheology }),
    })
    await act(async () => { await result.current.openPreflight() })
    expect(getArcheologyPreflight).not.toHaveBeenCalled()
    expect(result.current.preflightOpen).toBe(false)
    // Authorize without a measured project must not POST either.
    await act(async () => {
      await result.current.authorizePreflight({ origin: 'x', token_ceiling: 1, resolution: 1 })
    })
    expect(runArcheology).not.toHaveBeenCalled()
  })
})
