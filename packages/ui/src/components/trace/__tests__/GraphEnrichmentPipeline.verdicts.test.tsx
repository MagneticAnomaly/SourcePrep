/**
 * Phase 145 v2 (M1) — rendered-panel pins for the Task 6 review fixes.
 *
 * V1 freeze-green anchors on pipelineGroups, the same source the row
 *    resolver anchors on. A paused or cancelling rebuild (A7) leaves the
 *    rows downstream of its current stage not_built; freeze-green must not
 *    repaint them green because the legacy current-stage props are unset
 *    outside running/queued/pausing/recovering.
 * V2 a failed finalize verdict reads 'Failed', never 'Not run', next to
 *    its red badge; a failed fast or deep verdict whose status payload is
 *    absent reads 'Failed', never 'Complete' (or validation's '0 issues
 *    found' placeholder).
 * V3 a failed row's 'Failed' text is not remembered as the row's last good
 *    stats, so a later rebuild cannot restore it onto the row.
 *
 * Task 7 (GraphEnrichmentPipeline.resolver.test.tsx) pins the rest of the
 * S1-first wiring.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { GraphEnrichmentPipeline } from '../GraphEnrichmentPipeline';
import type { GraphEnrichmentPipelineProps } from '../GraphEnrichmentPipeline';
import type { PipelineGroupRun } from '../../../types';

afterEach(() => cleanup());

const FAST = ['structural', 'inferred_edges', 'catalogue', 'validation', 'knowledge'];
const DEEP = ['enrichment', 'group_reasoning', 'clustering', 'deepening', 'deep_knowledge'];
const FIN = ['atlas', 'rules', 'concepts', 'audit', 'antibodies'];
const allCompleted = (ids: string[]) => Object.fromEntries(ids.map((i) => [i, 'completed']));

const run = (
  group: string,
  phase: PipelineGroupRun['phase'],
  current: string | null,
  results: Record<string, string>,
): PipelineGroupRun => ({
  project_id: 'p', group, phase, current_stage: current, current_stage_index: 0,
  total_stages: 5, started_at: 1, finished_at: null, error: null, stage_results: results,
});

const noGroups = { fast_sync: null, deep_enrichment: null, finalize: null };
const rebuildBarrier = { active: true, reason: 'rebuild' };

const base: GraphEnrichmentPipelineProps = {
  trace: { enabled: true, exists: true, building: false, counts: { nodes: 120, edges: 340 }, last_build_at: null },
  onStopRebuild: () => {},
  fastCollapsed: false,
  deepCollapsed: false,
  finalizeCollapsed: false,
  pipelineGroups: noGroups,
};

// Prior data on disk, so every fast row's cold state is complete and only
// the resolver's positional rule can make a downstream row not_built (A7).
const fastData: Partial<GraphEnrichmentPipelineProps> = {
  augmentation: {
    enabled: true, total_nodes: 120, augmented_nodes: 120, validated_nodes: 120,
    avg_confidence: 0.9, low_confidence_count: 0, last_validate_at: '2026-10-01T00:00:00Z',
  },
  knowledge: { enabled: true, running: false, chunks_embedded: 50, last_run_at: null },
};

const row = (id: string) => screen.getByTestId(`pipeline-stage-row-${id}`);
const stateOf = (id: string) => row(id).getAttribute('data-stage-state');

describe('GraphEnrichmentPipeline — Task 6 review pins (Phase 145 v2 M1)', () => {
  it.each(['paused', 'cancelling'] as const)(
    'V1: a %s rebuild keeps rows downstream of its current stage not_built',
    (phase) => {
      const { rerender } = render(
        <GraphEnrichmentPipeline
          {...base}
          {...fastData}
          pipelineGroups={{ ...noGroups, fast_sync: run('fast_sync', 'completed', null, allCompleted(FAST)) }}
        />,
      );
      // Every fast row is remembered by wasCompleteRef.
      expect(FAST.map(stateOf)).toEqual(FAST.map(() => 'complete'));

      // No fastCurrentStage: the dashboard sets it only for running /
      // queued / pausing / recovering, so a paused or cancelling run
      // reaches the panel through pipelineGroups alone.
      rerender(
        <GraphEnrichmentPipeline
          {...base}
          {...fastData}
          barrier={rebuildBarrier}
          pipelineGroups={{
            ...noGroups,
            fast_sync: run('fast_sync', phase, 'catalogue', { structural: 'completed', inferred_edges: 'completed' }),
          }}
        />,
      );
      expect(stateOf('structural')).toBe('complete');
      expect(stateOf('validation')).toBe('not_built');
      expect(stateOf('knowledge')).toBe('not_built');
    },
  );

  it.each(FIN.map((id, i) => [id, i] as const))(
    "V2: a failed %s verdict reads 'Failed', not 'Not run'",
    (stageId, i) => {
      const results: Record<string, string> = allCompleted(FIN.slice(0, i));
      results[stageId] = 'failed';
      render(
        <GraphEnrichmentPipeline
          {...base}
          pipelineGroups={{ ...noGroups, finalize: run('finalize', 'failed', stageId, results) }}
        />,
      );
      expect(stateOf(stageId)).toBe('error');
      expect(row(stageId)).toHaveTextContent('Failed');
      expect(row(stageId)).not.toHaveTextContent('Not run');
    },
  );

  // structural is left out: its stats line is the graph counts the trace
  // prop always carries.
  it.each([
    ...FAST.slice(1).map((id) => ['fast_sync', id] as const),
    ...DEEP.map((id) => ['deep_enrichment', id] as const),
  ])("V2: a failed %s verdict for %s with no status payload reads 'Failed', not 'Complete'", (group, stageId) => {
    const ids = group === 'fast_sync' ? FAST : DEEP;
    const results: Record<string, string> = allCompleted(ids.slice(0, ids.indexOf(stageId)));
    results[stageId] = 'failed';
    render(
      <GraphEnrichmentPipeline
        {...base}
        pipelineGroups={{ ...noGroups, [group]: run(group, 'failed', stageId, results) }}
      />,
    );
    expect(stateOf(stageId)).toBe('error');
    expect(row(stageId)).toHaveTextContent('Failed');
    expect(row(stageId)).not.toHaveTextContent('Complete');
    expect(row(stageId)).not.toHaveTextContent('0 issues found');
  });

  it("V3: a rebuild does not restore a failed row's 'Failed' text as its last good stats", () => {
    const seeded = { seeded: true, count: 12 };
    const wiped = { seeded: false, count: 0 };
    const { rerender } = render(
      <GraphEnrichmentPipeline
        {...base}
        conceptsStatus={seeded}
        pipelineGroups={{ ...noGroups, finalize: run('finalize', 'completed', null, allCompleted(FIN)) }}
      />,
    );
    expect(row('concepts')).toHaveTextContent('12 concepts');

    rerender(
      <GraphEnrichmentPipeline
        {...base}
        conceptsStatus={wiped}
        pipelineGroups={{
          ...noGroups,
          finalize: run('finalize', 'failed', 'concepts', { atlas: 'completed', rules: 'completed', concepts: 'failed' }),
        }}
      />,
    );
    expect(row('concepts')).toHaveTextContent('Failed');

    // The rebuild's finalize run starts over: START cleared the verdicts.
    rerender(
      <GraphEnrichmentPipeline
        {...base}
        conceptsStatus={wiped}
        barrier={rebuildBarrier}
        pipelineGroups={{ ...noGroups, finalize: run('finalize', 'running', 'atlas', {}) }}
      />,
    );
    expect(stateOf('concepts')).toBe('not_built');
    expect(row('concepts')).not.toHaveTextContent('Failed');
    // The stats restore (unconditional by design) brings back the count
    // from before the failure.
    expect(row('concepts')).toHaveTextContent('12 concepts');
  });
});
