/**
 * useProjectBoundState — useState for data that belongs to one project.
 *
 * Phase 145 M1 follow-up P3 (other panels): the audit, spaghetti, goalposts,
 * roadmap, opportunities, architecture and concept hooks fetch against the
 * debounced hydratedProjectId while their panels render the raw selection,
 * clear their state in an effect after the render that changes project, and
 * write from async paths (polls, refetches, regenerate completions) with no
 * project check. Each of those let the previous project's data reach the
 * next project's panel.
 *
 * The helper's setter is bound to the project it was created under: a write
 * from an older project's closure is dropped. The value reads as the initial
 * value unless it was written for the bound project and that project is the
 * visible one.
 */
import { describe, it, expect, afterEach } from 'vitest'
import { renderHook, act, cleanup } from '@testing-library/react'
import { useProjectBoundState } from '../useProjectBoundState'

afterEach(cleanup)

type Props = { pid: string | null; visible?: string | null }

function setup(initial: Props) {
  return renderHook(
    ({ pid, visible }: Props) => useProjectBoundState<string[]>(pid, [], visible),
    { initialProps: initial },
  )
}

describe('useProjectBoundState', () => {
  it('works like useState for the bound project', () => {
    const { result } = setup({ pid: 'a' })
    act(() => result.current[1](['x']))
    expect(result.current[0]).toEqual(['x'])
    act(() => result.current[1]((prev) => [...prev, 'y']))
    expect(result.current[0]).toEqual(['x', 'y'])
  })

  it('reads the initial value on the render the project changes, before any effect', () => {
    const { result, rerender } = setup({ pid: 'a' })
    act(() => result.current[1](['a-data']))
    const seen: string[][] = []
    rerender({ pid: 'b' })
    seen.push(result.current[0])
    expect(seen).toEqual([[]])
  })

  it('drops a write from a setter bound to an earlier project', () => {
    const { result, rerender } = setup({ pid: 'a' })
    const setForA = result.current[1]
    rerender({ pid: 'b' })
    act(() => result.current[1](['b-data']))
    act(() => setForA(['late-a-data']))
    expect(result.current[0]).toEqual(['b-data'])
  })

  it('reads the initial value while another project is visible', () => {
    // The debounce window: still bound to a, the selection is already b.
    const { result, rerender } = setup({ pid: 'a', visible: 'a' })
    act(() => result.current[1](['a-data']))
    rerender({ pid: 'a', visible: 'b' })
    expect(result.current[0]).toEqual([])
    // Switching back before the debounce fires shows a's data again.
    rerender({ pid: 'a', visible: 'a' })
    expect(result.current[0]).toEqual(['a-data'])
  })

  it('a functional update after a switch starts from the initial value', () => {
    const { result, rerender } = setup({ pid: 'a' })
    act(() => result.current[1](['a-data']))
    rerender({ pid: 'b' })
    act(() => result.current[1]((prev) => [...prev, 'b-data']))
    expect(result.current[0]).toEqual(['b-data'])
  })

  it('returns the same initial value object every time it is masked', () => {
    const { result, rerender } = setup({ pid: 'a', visible: 'b' })
    const first = result.current[0]
    rerender({ pid: 'a', visible: 'c' })
    expect(result.current[0]).toBe(first)
  })
})
