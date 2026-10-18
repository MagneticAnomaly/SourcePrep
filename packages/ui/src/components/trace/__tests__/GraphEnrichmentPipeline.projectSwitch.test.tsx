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
 * is a "Not run"-style sentinel (Phase 118 U3/U14). The first render for a
 * new project still carries the OUTGOING project's status props, because the
 * dashboard resets them from an effect, and the recording loop wrote them
 * into both refs. In the dashboard that render is a MOUNT:
 * `<ModularDashboard key={selectedProjectId}>` (App.tsx) remounts every
 * panel on a switch, so the refs start empty and the id they were created
 * with is already the new one. An in-place switch (same instance, new
 * projectId) had the same defect after clearing the refs. Both paths are
 * pinned. 7b31ad08 fixed the in-place path for the rebuild snapshot only.
 */
import type { ReactElement } from 'react';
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

/** The same rebuild while still in Fast Sync: the deep group has no live run to anchor on. */
const powerMateRebuildingInFastSync: GraphEnrichmentPipelineProps = {
  ...powerMateRebuilding,
  fastSyncPhase: 'running',
  fastCurrentStage: 'catalogue',
  augmenting: true,
  deepEnrichmentPhase: undefined,
  deepCurrentStage: undefined,
  groupReasoningRunning: false,
  groupReasoning: { enabled: true, group_count: 0, analyzed: 0, running: false },
};

type Switch = (outgoing: GraphEnrichmentPipelineProps, incoming: GraphEnrichmentPipelineProps) => void;

/** Render the outgoing project, switch, then render the incoming project's own props. */
const SWITCHES: [string, Switch][] = [
  ['a remount (ModularDashboard key, the dashboard path)', (outgoing, incoming) => {
    render(<GraphEnrichmentPipeline {...outgoing} />).unmount();
    // The new instance's first render: the new id, the outgoing project's props.
    const { rerender } = render(<GraphEnrichmentPipeline {...outgoing} projectId={incoming.projectId} />);
    // The dashboard's reset effects, then the incoming project's own status.
    rerender(<GraphEnrichmentPipeline {...incoming} />);
  }],
  ['an in-place projectId change', (outgoing, incoming) => {
    const { rerender } = render(<GraphEnrichmentPipeline {...outgoing} />);
    rerender(<GraphEnrichmentPipeline {...outgoing} projectId={incoming.projectId} />);
    rerender(<GraphEnrichmentPipeline {...incoming} />);
  }],
];

const row = (id: string) => screen.getByTestId(`pipeline-stage-row-${id}`);

describe.each(SWITCHES)('GraphEnrichmentPipeline — P3 project switch by %s', (_name, switchProject) => {
  it("a wiped row does not restore the previous project's stats during a rebuild", () => {
    switchProject(sourcePrep, powerMateRebuilding);
    expect(row('clustering')).not.toHaveTextContent('751');
    expect(row('deep_knowledge')).not.toHaveTextContent('9761');
  });

  it("the previous project's completed rows are not frozen green on the new one", () => {
    // Freeze-green keeps a previously complete row green during a rebuild
    // while its group has no live run to anchor on. This project has no
    // clustering output; only SourcePrep's clustering was ever complete.
    switchProject(sourcePrep, powerMateRebuildingInFastSync);
    expect(row('clustering')).not.toHaveAttribute('data-stage-state', 'complete');
  });
});

describe('GraphEnrichmentPipeline — P3 keeps the same-project restore', () => {
  it("restores the project's own last good stats when a rebuild wipes a row", () => {
    const own: GraphEnrichmentPipelineProps = {
      ...sourcePrep,
      projectId: 'powermate',
      modules: { enabled: true, module_count: 6, total_files_clustered: 6, running: false },
    };
    const { rerender } = render(<GraphEnrichmentPipeline {...own} />);
    rerender(<GraphEnrichmentPipeline {...own} />);
    rerender(<GraphEnrichmentPipeline {...powerMateRebuilding} />);
    expect(row('clustering')).toHaveTextContent('6 modules');
  });

  it('a freshly mounted panel restores from its second render on', () => {
    // The mount render is skipped (it may carry the outgoing project's
    // props); any later render with the project's own data records it.
    const own: GraphEnrichmentPipelineProps = {
      ...sourcePrep,
      projectId: 'powermate',
      modules: { enabled: true, module_count: 6, total_files_clustered: 6, running: false },
    };
    const panel = (p: GraphEnrichmentPipelineProps): ReactElement => <GraphEnrichmentPipeline {...p} />;
    const { rerender } = render(panel(own));
    rerender(panel({ ...own }));
    rerender(panel(powerMateRebuilding));
    expect(row('clustering')).toHaveTextContent('6 modules');
  });
});
