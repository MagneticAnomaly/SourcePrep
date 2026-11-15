/**
 * Phase 145 M1 follow-up P3 — App-level per-project state cannot outlive a switch.
 *
 * SCORECARD_uat_m1_2026-10-18 Op-3 screenshot 009: right after PowerMateReborn
 * was re-selected (the reload had auto-selected SourcePrep), its Atlas row
 * read "751 segments · 2191 files", SourcePrep's atlas. App.tsx held the
 * standalone /atlas payload (and the provenance and activity payloads) in
 * plain state, reset by an effect keyed on hydration.hydratedProjectId, which
 * trails the selection by the 250 ms hydration debounce. The panels render
 * the raw selectedProjectId, so for that window, and for every render in it,
 * they showed the outgoing project's atlas; the pipeline panel's last-good
 * stats could also record it and restore it during a rebuild.
 *
 * useProjectScopedState keeps the project a value was fetched for with the
 * value, and reads null for any other selection, from the switch render on.
 */
import { describe, it, expect, afterEach } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { renderHook, act, cleanup } from '@testing-library/react'
import { useProjectScopedState } from '../useProjectScopedState'

afterEach(cleanup)

function setup(initial: string | null) {
  return renderHook(({ pid }: { pid: string | null }) => useProjectScopedState<{ files: number }>(pid), {
    initialProps: { pid: initial },
  })
}

describe('useProjectScopedState', () => {
  it('reads the value set for the selected project', () => {
    const { result } = setup('sourceprep')
    act(() => result.current[1]('sourceprep', { files: 2191 }))
    expect(result.current[0]).toEqual({ files: 2191 })
  })

  it('reads null on the render the selection changes, before any effect resets it', () => {
    const { result, rerender } = setup('sourceprep')
    act(() => result.current[1]('sourceprep', { files: 2191 }))
    rerender({ pid: 'powermate' })
    expect(result.current[0]).toBeNull()
  })

  it('ignores a late value for the previous project', () => {
    const { result, rerender } = setup('sourceprep')
    rerender({ pid: 'powermate' })
    act(() => result.current[1]('sourceprep', { files: 2191 }))
    expect(result.current[0]).toBeNull()
  })

  it('a late value for the previous project does not evict the current one', () => {
    // P3 review: onDeepCompleted / onFastCompleted / the trace actions fetch
    // atlas and provenance with no signal. A response for the outgoing
    // project that landed after the incoming one's replaced the single
    // entry, and the incoming project read null until it hydrated again.
    const { result, rerender } = setup('sourceprep')
    rerender({ pid: 'powermate' })
    act(() => result.current[1]('powermate', { files: 51 }))
    act(() => result.current[1]('sourceprep', { files: 2191 }))
    expect(result.current[0]).toEqual({ files: 51 })
    rerender({ pid: 'powermate' })
    expect(result.current[0]).toEqual({ files: 51 })
  })

  it('reads the new project\'s value once it is set, and clears with null', () => {
    const { result, rerender } = setup('sourceprep')
    act(() => result.current[1]('sourceprep', { files: 2191 }))
    rerender({ pid: 'powermate' })
    act(() => result.current[1]('powermate', { files: 51 }))
    expect(result.current[0]).toEqual({ files: 51 })
    act(() => result.current[1]('powermate', null))
    expect(result.current[0]).toBeNull()
  })

  it('keeps a stable setter', () => {
    const { result, rerender } = setup('sourceprep')
    const set = result.current[1]
    rerender({ pid: 'powermate' })
    expect(result.current[1]).toBe(set)
  })
})

describe('App.tsx — per-project payloads are project-scoped', () => {
  const APP = readFileSync(resolve(__dirname, '../../App.tsx'), 'utf-8')

  // Source pins (useDashboardPanels.pipelineSlices.test.ts pattern): the
  // hook only helps if App holds these payloads in it.
  it.each([
    ['atlas', 'AtlasStatus'],
    ['activity', 'ActivityHeatmapData'],
    ['provenance', 'PipelineProvenance'],
  ])('holds the %s payload in useProjectScopedState', (_name, type) => {
    expect(APP).toMatch(new RegExp(`useProjectScopedState<${type}>\\(selectedProjectId\\)`))
    expect(APP).not.toMatch(new RegExp(`useState<${type} \\| null>`))
  })
})
