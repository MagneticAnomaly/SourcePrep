/**
 * GraphEnrichmentPipeline — another project's stats must not survive a switch.
 *
 * Phase 145 M1 follow-up P3 (SCORECARD_uat_m1_2026-10-18, Op-3 screenshots
 * 009/011): after the mid-rebuild page reload the dashboard auto-selected
 * SourcePrep, then PowerMateReborn was re-selected. During PowerMateReborn's
 * rebuild its wiped rows showed SourcePrep's figures: "751 modules · 751
 * files", "9761 chunks embedded".
 *
 * The panel remembers, per stage, whether it was ever complete and its last
 * good stats line, and restores that line during a rebuild when the live one
 * is a "Not run"-style sentinel (Phase 118 U3/U14). Both refs are cleared on
 * the render where projectId changes, but that render still carries the
 * OUTGOING project's status props (the dashboard resets them from an effect),
 * and the recording loop later in the same render refilled both refs from
 * them. 7b31ad08 fixed the same render for the rebuild snapshot only.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { GraphEnrichmentPipeline } from '../GraphEnrichmentPipeline';
import type { GraphEnrichmentPipelineProps } from '../GraphEnrichmentPipeline';

afterEach(cleanup);

const base: GraphEnrichmentPipelineProps = {
  trace: {
    enabled: true, exists: true, building: false,
    counts: { nodes: 272, edges: 312 }, last_build_at: '2026-10-18T10:00:00Z',
  },
  onStopRebuild: () => {},
  fastCollapsed: false,
  deepCollapsed: false,
  finalizeCollapsed: false,
};

/** SourcePrep, settled: every deep stage complete with its own figures. */
const sourcePrep: GraphEnrichmentPipelineProps = {
  ...base,
  projectId: 'sourceprep',
  deepEnrichmentPhase: 'completed',
  epistemic: { enabled: true, enriched_nodes: 2001, avg_confidence: 0.84, running: false },
  groupReasoning: { enabled: true, group_count: 189, analyzed: 189, running: false },
  modules: { enabled: true, module_count: 751, total_files_clustered: 751, running: false },
  deepening: { running: false, total_scored: 900, settled_count: 900, settled_ratio: 1, avg_score: 0.8 },
  deepKnowledge: {
    enabled: true, running: false, chunks_embedded: 9761, deep_chunks_embedded: 9761,
    last_run_at: '2026-10-18T09:00:00Z',
  },
  barrier: { active: false },
};

/** PowerMateReborn mid-rebuild: group_reasoning running, downstream rows wiped. */
const powerMateRebuilding: GraphEnrichmentPipelineProps = {
  ...base,
  projectId: 'powermate',
  deepEnrichmentPhase: 'running',
  deepCurrentStage: 'group_reasoning',
  groupReasoningRunning: true,
  epistemic: { enabled: true, enriched_nodes: 6, avg_confidence: 0.87, running: false },
  groupReasoning: { enabled: true, group_count: 0, analyzed: 0, running: true },
  modules: { enabled: true, module_count: 0, total_files_clustered: 0, running: false },
  deepening: { running: false, total_scored: 0, settled_count: 0, settled_ratio: 0, avg_score: 0 },
  deepKnowledge: { enabled: true, running: false, chunks_embedded: 0, deep_chunks_embedded: 0, last_run_at: null },
  barrier: { active: true, reason: 'rebuild' },
};

function switchToPowerMateMidRebuild() {
  const { rerender } = render(<GraphEnrichmentPipeline {...sourcePrep} />);
  expect(screen.getByTestId('pipeline-stage-row-clustering')).toHaveTextContent('751 modules');
  // The switch render: the new id, the outgoing project's props.
  rerender(<GraphEnrichmentPipeline {...sourcePrep} projectId="powermate" />);
  // The dashboard's reset effect, then PowerMateReborn's own status.
  rerender(<GraphEnrichmentPipeline {...powerMateRebuilding} />);
}

describe('GraphEnrichmentPipeline — P3 project switch', () => {
  it("a wiped row does not restore the previous project's stats during a rebuild", () => {
    switchToPowerMateMidRebuild();
    expect(screen.getByTestId('pipeline-stage-row-clustering')).not.toHaveTextContent('751');
    expect(screen.getByTestId('pipeline-stage-row-deep_knowledge')).not.toHaveTextContent('9761');
  });

  it("the previous project's completed rows are not frozen green on the new one", () => {
    // Freeze-green keeps a previously complete row green during a rebuild
    // while its group has no live run to anchor on: here the rebuild is
    // still in Fast Sync and this project has no clustering output. Only
    // SourcePrep's clustering was ever complete.
    const { rerender } = render(<GraphEnrichmentPipeline {...sourcePrep} />);
    rerender(<GraphEnrichmentPipeline {...sourcePrep} projectId="powermate" />);
    rerender(<GraphEnrichmentPipeline
      {...powerMateRebuilding}
      fastSyncPhase="running"
      fastCurrentStage="catalogue"
      augmenting
      deepEnrichmentPhase={undefined}
      deepCurrentStage={undefined}
      groupReasoningRunning={false}
      groupReasoning={{ enabled: true, group_count: 0, analyzed: 0, running: false }}
    />);
    expect(screen.getByTestId('pipeline-stage-row-clustering')).not.toHaveAttribute('data-stage-state', 'complete');
  });

  it('still restores the same project\'s last good stats when a rebuild wipes a row', () => {
    // The Phase 118 behaviour the fix keeps: PowerMateReborn's own figures.
    const own: GraphEnrichmentPipelineProps = {
      ...sourcePrep,
      projectId: 'powermate',
      modules: { enabled: true, module_count: 6, total_files_clustered: 6, running: false },
    };
    const { rerender } = render(<GraphEnrichmentPipeline {...own} />);
    rerender(<GraphEnrichmentPipeline {...own} />);
    rerender(<GraphEnrichmentPipeline {...powerMateRebuilding} />);
    expect(screen.getByTestId('pipeline-stage-row-clustering')).toHaveTextContent('6 modules');
  });
});
