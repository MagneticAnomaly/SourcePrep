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
 * V4 (M1 review) a Recover restore's "restored_from_backup" verdict, live
 *    or from the journal, renders the restored row complete and drops its
 *    Recover panel; a failed verdict over the same data keeps both.
 * V5 (M1 review) a failed structural verdict with no graph left reads
 *    'Failed', not '0 nodes · 0 edges'.
 * V6 (M1 review) a live paused run's paused stage is painted paused even
 *    when its cold state is complete (an incremental run's paused stage
 *    still holds the prior run's data), including on the group's last
 *    stage, where every row being complete used to hide the pause.
 *
 * Task 7 (GraphEnrichmentPipeline.resolver.test.tsx) pins the rest of the
 * S1-first wiring.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { GraphEnrichmentPipeline } from '../GraphEnrichmentPipeline';
import type { GraphEnrichmentPipelineProps } from '../GraphEnrichmentPipeline';
import type { PipelineGroupRun, PipelineLastRuns } from '../../../types';
import type { ApiClient } from '../../../api/client';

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

// Prior data on disk for every deep row, so each one's cold state is
// complete and only the positional rule can make one not_built (A7).
const deepData: Partial<GraphEnrichmentPipelineProps> = {
  ...fastData,
  epistemic: { enabled: true, enriched_nodes: 40, avg_confidence: 0.9, running: false },
  modules: { enabled: true, module_count: 4, total_files_clustered: 40, running: false },
  deepening: {
    running: false, total_scored: 40, settled_count: 36, settled_ratio: 0.9, avg_score: 0.8,
  },
  deepKnowledge: {
    enabled: true, running: false, chunks_embedded: 80, deep_chunks_embedded: 30, last_run_at: null,
  },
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

  it.each(['paused', 'cancelling'] as const)(
    'V1: a %s deep rebuild keeps rows downstream of its current stage not_built',
    (phase) => {
      const { rerender } = render(
        <GraphEnrichmentPipeline
          {...base}
          {...deepData}
          pipelineGroups={{ ...noGroups, deep_enrichment: run('deep_enrichment', 'completed', null, allCompleted(DEEP)) }}
        />,
      );
      // Every deep row is remembered by wasCompleteRef.
      expect(DEEP.map(stateOf)).toEqual(DEEP.map(() => 'complete'));

      rerender(
        <GraphEnrichmentPipeline
          {...base}
          {...deepData}
          barrier={rebuildBarrier}
          pipelineGroups={{
            ...noGroups,
            deep_enrichment: run('deep_enrichment', phase, 'group_reasoning', { enrichment: 'completed' }),
          }}
        />,
      );
      expect(stateOf('enrichment')).toBe('complete');
      expect(stateOf('clustering')).toBe('not_built');
      expect(stateOf('deepening')).toBe('not_built');
      expect(stateOf('deep_knowledge')).toBe('not_built');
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
    const seededPanel = () => (
      <GraphEnrichmentPipeline
        {...base}
        conceptsStatus={seeded}
        pipelineGroups={{ ...noGroups, finalize: run('finalize', 'completed', null, allCompleted(FIN)) }}
      />
    );
    // Rendered twice: the panel records nothing on its mount render, which in
    // the dashboard carries the outgoing project's props (P3, projectSwitch test).
    const { rerender } = render(seededPanel());
    rerender(seededPanel());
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

  // The Recover panel shows on error rows. A restore copies the stage's
  // files back; the backend then records "restored_from_backup" for the
  // stage (record_stage_restored), live and in the journal.
  const recoverButton = () =>
    screen.queryByRole('button', { name: 'Recover Module Synthesis from snapshot' });
  const recoverProps = { projectId: 'p', apiClient: {} as ApiClient };
  const deepAt = (clustering: string): Record<string, string> => ({
    enrichment: 'completed', group_reasoning: 'completed', clustering,
  });
  const journal = (results: Record<string, string>): PipelineLastRuns => ({
    fast_sync: null,
    finalize: null,
    deep_enrichment: {
      source: 'journal', run_id: 'r1', status: 'failed', finished_at: 2,
      stage_results: results, error: 'boom',
    },
  });

  it.each([
    {
      source: 'live',
      props: (v: string): Partial<GraphEnrichmentPipelineProps> => ({
        pipelineGroups: { ...noGroups, deep_enrichment: run('deep_enrichment', 'failed', 'clustering', deepAt(v)) },
      }),
    },
    {
      source: 'journal',
      props: (v: string): Partial<GraphEnrichmentPipelineProps> => ({ pipelineLastRuns: journal(deepAt(v)) }),
    },
  ])('V4: a $source restored_from_backup verdict renders the restored row complete, with no Recover panel', ({ props }) => {
    // The restored modules are on disk in both renders.
    const { rerender } = render(
      <GraphEnrichmentPipeline {...base} {...deepData} {...recoverProps} {...props('failed')} />,
    );
    expect(stateOf('clustering')).toBe('error');
    expect(recoverButton()).toBeInTheDocument();

    rerender(
      <GraphEnrichmentPipeline {...base} {...deepData} {...recoverProps} {...props('restored_from_backup')} />,
    );
    expect(stateOf('clustering')).toBe('complete');
    expect(row('clustering')).toHaveTextContent('4 modules · 40 files');
    expect(recoverButton()).toBeNull();
  });

  it("V5: a failed structural verdict with no graph left reads 'Failed'", () => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        trace={{ ...base.trace, counts: { nodes: 0, edges: 0 } }}
        pipelineGroups={{ ...noGroups, fast_sync: run('fast_sync', 'failed', 'structural', { structural: 'failed' }) }}
      />,
    );
    expect(stateOf('structural')).toBe('error');
    expect(row('structural')).toHaveTextContent('Failed');
    expect(row('structural')).not.toHaveTextContent('0 nodes');
  });

  it('V5: a failed structural verdict over a graph from an earlier run keeps its counts', () => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        pipelineGroups={{ ...noGroups, fast_sync: run('fast_sync', 'failed', 'structural', { structural: 'failed' }) }}
      />,
    );
    expect(stateOf('structural')).toBe('error');
    expect(row('structural')).toHaveTextContent('120 nodes · 340 edges');
  });

  const fastIndicated = () => screen.queryAllByTestId('current-stage-indicator')
    .map((el) => el.closest('[data-stage-id]')?.getAttribute('data-stage-id'))
    .filter((id) => FAST.includes(id ?? ''));

  it('V6: a live paused run paints its paused stage paused even when that stage is complete', () => {
    // Incremental run paused at catalogue: the prior run left full coverage.
    render(
      <GraphEnrichmentPipeline
        {...base}
        augmentation={{
          enabled: true, total_nodes: 120, augmented_nodes: 120, validated_nodes: 0,
          avg_confidence: 0.9, low_confidence_count: 0,
        }}
        fastSyncPhase="paused"
        fastPaused
        fastPausedStage="catalogue"
        pipelineGroups={{
          ...noGroups,
          fast_sync: run('fast_sync', 'paused', 'catalogue', { structural: 'completed', inferred_edges: 'completed' }),
        }}
      />,
    );
    expect(stateOf('catalogue')).toBe('paused');
    expect(row('catalogue')).toHaveTextContent('Paused · 100% coverage');
    expect(stateOf('validation')).toBe('not_built');
    expect(fastIndicated()).toEqual(['catalogue']);
  });

  it("V6: a live run paused at its group's last stage is still paused when every row is complete", () => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        {...fastData}
        fastSyncPhase="paused"
        fastPaused
        fastPausedStage="knowledge"
        pipelineGroups={{
          ...noGroups,
          fast_sync: run('fast_sync', 'paused', 'knowledge', allCompleted(FAST.slice(0, 4))),
        }}
      />,
    );
    expect(stateOf('knowledge')).toBe('paused');
    expect(fastIndicated()).toEqual(['knowledge']);
  });

  it('V6: with no live run, a complete stage named by the paused flag is not painted paused', () => {
    // The guard for a stale fastPausedStage surviving a restart stays.
    render(<GraphEnrichmentPipeline {...base} {...fastData} fastPaused fastPausedStage="catalogue" />);
    expect(stateOf('catalogue')).toBe('complete');
    expect(fastIndicated()).toEqual([]);
  });
});
