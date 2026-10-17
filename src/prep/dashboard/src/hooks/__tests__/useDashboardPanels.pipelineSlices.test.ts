/**
 * Phase 145 v2 (M1) Task 5 Step 6 — the pipeline panel must forward the
 * row-resolver slices it receives.
 *
 * App.tsx and PanelEnrichmentProps carry pipelineGroups / pipelineLastRuns /
 * zeroOutputStages, but the three <GraphEnrichmentPipeline> attributes land
 * with Task 6, which adds the component props (before that the dashboard tsc
 * fails with TS2322). Once the component declares them, nothing else notices
 * a missing attribute: the props are optional, so tsc stays green, and the
 * component tests pass the props directly. The live panel would quietly keep
 * resolving rows from cold state.
 *
 * Source pins, like packages/ui statsSafeState.test.ts. Each forwarding pin
 * is skipped until GraphEnrichmentPipeline declares that prop, then fails
 * until useDashboardPanels.tsx forwards it.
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
  it.each(SLICES)('PanelEnrichmentProps declares %s', (name) => {
    expect(declares(PANELS, name)).toBe(true)
  })

  for (const name of SLICES) {
    it.skipIf(!declares(COMPONENT, name))(
      `forwards ${name} to <GraphEnrichmentPipeline> once the component declares it`,
      () => {
        expect(PANELS).toContain(`${name}={p.${name}}`)
      },
    )
  }
})
