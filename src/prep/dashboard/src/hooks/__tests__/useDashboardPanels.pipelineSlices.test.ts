/**
 * Phase 145 v2 (M1) Task 5 Step 6 — the pipeline panel must forward the
 * row-resolver slices it receives.
 *
 * App.tsx and PanelEnrichmentProps carry pipelineGroups / pipelineLastRuns /
 * zeroOutputStages (tsc enforces those: App passes them), but the three
 * <GraphEnrichmentPipeline> attributes land with Task 6, which adds the
 * component props (before that the dashboard tsc fails with TS2322). Once
 * the component declares them, nothing else notices a missing attribute: the
 * props are optional, so tsc stays green, and the component tests pass the
 * props directly. The live panel would quietly keep resolving rows from cold
 * state.
 *
 * Source pins, like packages/ui statsSafeState.test.ts. Each pin asserts
 * both halves unconditionally: the component declares the prop, and
 * useDashboardPanels.tsx forwards it. (The pins used to skip until the
 * component declared the prop; once it did, a moved or reformatted
 * declaration would have skipped them silently.)
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const PANELS = readFileSync(resolve(__dirname, '..', 'useDashboardPanels.tsx'), 'utf-8')
const COMPONENT = readFileSync(
  resolve(__dirname, '../../../../../../packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx'),
  'utf-8',
)

const SLICES = ['pipelineGroups', 'pipelineLastRuns', 'zeroOutputStages'] as const

/** An optional-prop declaration line (`  name?: T`) — not a comment or a destructure. */
const declares = (src: string, name: string) => new RegExp(`^\\s*${name}\\?:`, 'm').test(src)

describe('useDashboardPanels — Phase 145 v2 M1 pipeline slices', () => {
  for (const name of SLICES) {
    it(`<GraphEnrichmentPipeline> declares ${name} and useDashboardPanels forwards it`, () => {
      expect(declares(COMPONENT, name)).toBe(true)
      expect(PANELS).toContain(`${name}={p.${name}}`)
    })
  }
})
