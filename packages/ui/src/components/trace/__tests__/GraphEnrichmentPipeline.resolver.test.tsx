/**
 * Phase 145 v2 (M1) — the pipeline panel resolves rows from S1.
 *
 * R1 §2n after a restart (journal verdict, 0 antibodies) → complete.
 * R2 §2l Thread A (completed + empty artifact) → warning.
 * R3 failed verdict from an older daemon ("failed: …") → error.
 * R4 §2r stale running flags → exactly one running row per group; an
 *    upstream row's flag is cleared by its verdict or, with none, by the
 *    upstream positional rule.
 * R5 freeze-green does not repaint a verdict during a rebuild.
 * R6 (A7) a paused live run anchors positional rules: rows past the paused
 *    stage render not_built even with prior data on disk, and the paused
 *    stage keeps its cold state. Restart hydration pauses by default, so
 *    this is the after-restart panel (no barrier).
 * A8 a failed verdict under a rebuild barrier renders StageRow's
 *    error && isRebuilding branch: the rebuild bar with its failed overlay,
 *    and the row keeps the current-stage indicator.
 * U3 a Deep-scoped rebuild leaves fast's live run in place, so a stale
 *    failed fast verdict is not part of the rebuild: the fast rows do not
 *    take that branch, and only the deep current stage is indicated. The
 *    same holds for deep rows under a stuck Fast-scoped barrier and for
 *    finalize rows under any barrier but a full rebuild's. A collapsed
 *    group's rollup follows the same scope (M1 review), and a failed deep
 *    verdict inside a Deep-scoped rebuild keeps A8's branch.
 *
 * These render the real component (no resolver mock), so they pin the
 * wiring as well as the resolver. Each case also passes the legacy phase /
 * current-stage / running / paused props the dashboard derives from the
 * same /pipeline/status snapshot (useEnrichment.ts), so the pre-M1
 * component sees the inputs it saw in production and each case fails
 * there on the row it pins, not merely because pipelineGroups is ignored.
 *
 * GraphEnrichmentPipeline.verdicts.test.tsx pins the Task 6 review fixes.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { GraphEnrichmentPipeline } from '../GraphEnrichmentPipeline';
import type { GraphEnrichmentPipelineProps } from '../GraphEnrichmentPipeline';
import type { PipelineGroupRun, PipelineGroupRuns, PipelineLastRuns } from '../../../types';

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

const noGroups: PipelineGroupRuns = { fast_sync: null, deep_enrichment: null, finalize: null };
const noLastRuns: PipelineLastRuns = { fast_sync: null, deep_enrichment: null, finalize: null };
const rebuildBarrier = { active: true, reason: 'rebuild' };

const base: GraphEnrichmentPipelineProps = {
  trace: { enabled: true, exists: true, building: false, counts: { nodes: 120, edges: 340 }, last_build_at: null },
  onStopRebuild: () => {},
  fastCollapsed: false,
  deepCollapsed: false,
  finalizeCollapsed: false,
  pipelineGroups: noGroups,
};

const row = (id: string) => screen.getByTestId(`pipeline-stage-row-${id}`);
const stateOf = (id: string) => row(id).getAttribute('data-stage-state');

describe('GraphEnrichmentPipeline — rows resolve from S1 (Phase 145 v2 M1)', () => {
  it('R1: after a restart, a journal-completed stage with 0 antibodies renders complete, not "Not run"', () => {
    const lastRuns: PipelineLastRuns = {
      ...noLastRuns,
      finalize: {
        source: 'journal', run_id: 'r1', status: 'completed', finished_at: 2,
        stage_results: allCompleted(FIN), error: null,
      },
    };
    // No live run after a restart: the dashboard has no phase or current
    // stage to pass either.
    render(<GraphEnrichmentPipeline {...base} pipelineLastRuns={lastRuns} antibodiesStatus={{ count: 0 }} />);
    expect(stateOf('antibodies')).toBe('complete');
    expect(row('antibodies')).not.toHaveTextContent('Not run');
  });

  it('R2: completed enrichment with an empty artifact renders warning', () => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        deepEnrichmentPhase="completed"
        pipelineGroups={{ ...noGroups, deep_enrichment: run('deep_enrichment', 'completed', null, allCompleted(DEEP)) }}
        zeroOutputStages={['enrichment']}
        epistemic={{ enabled: true, enriched_nodes: 0, avg_confidence: 0, running: false }}
      />,
    );
    expect(stateOf('enrichment')).toBe('warning');
    expect(stateOf('clustering')).toBe('complete');
  });

  it('R3: a "failed: <detail>" verdict renders error', () => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        finalizePhase="failed"
        pipelineGroups={{ ...noGroups, finalize: run('finalize', 'failed', 'rules', { atlas: 'completed', rules: 'failed: boom' }) }}
      />,
    );
    expect(stateOf('rules')).toBe('error');
  });

  // With a verdict, inferred_edges resolves through the verdict rule; without
  // one, only the upstream positional rule (§2r) can stop its stale running
  // flag from spinning.
  it.each<{ rule: string; results: Record<string, string> }>([
    { rule: 'verdict', results: { structural: 'completed', inferred_edges: 'completed' } },
    { rule: 'upstream positional', results: { structural: 'completed' } },
  ])('R4 ($rule): stale running flags cannot put two rows of a group in a running state', ({ results }) => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        fastSyncPhase="running"
        fastCurrentStage="catalogue"
        pipelineGroups={{ ...noGroups, fast_sync: run('fast_sync', 'running', 'catalogue', results) }}
        inferredEdgesRunning
        augmenting
        fastKnowledgeBuilding
      />,
    );
    const running = FAST.filter((id) => ['running', 'rerunning', 'rebuilding'].includes(stateOf(id) ?? ''));
    expect(running).toEqual(['catalogue']);
    expect(stateOf('inferred_edges')).toBe('complete');
    expect(stateOf('knowledge')).toBe('not_built');
  });

  it('R5: during a rebuild, freeze-green does not repaint a zero-output warning green', () => {
    const deepDone = { ...noGroups, deep_enrichment: run('deep_enrichment', 'completed', null, allCompleted(DEEP)) };
    const epistemic = { enabled: true, enriched_nodes: 0, avg_confidence: 0, running: false };
    const { rerender } = render(
      <GraphEnrichmentPipeline {...base} deepEnrichmentPhase="completed" pipelineGroups={deepDone} epistemic={epistemic} />,
    );
    expect(stateOf('enrichment')).toBe('complete'); // remembered by wasCompleteRef
    rerender(
      <GraphEnrichmentPipeline
        {...base}
        deepEnrichmentPhase="completed"
        pipelineGroups={deepDone}
        epistemic={epistemic}
        zeroOutputStages={['enrichment']}
        barrier={rebuildBarrier}
      />,
    );
    expect(stateOf('enrichment')).toBe('warning');
  });

  it('R6 (A7): a paused run anchors positional rules — rows past the paused stage render not_built despite prior data', () => {
    // Restart hydration paused the run mid-catalogue. Upstream rows have
    // verdicts; catalogue is part-way through (cold 'stale'); validation and
    // knowledge still have the prior run's data, so their cold state is
    // 'complete'. No barrier: this is the resolver itself, not freeze-green.
    // useEnrichment sets fastCurrentStage only for running / queued /
    // pausing / recovering, so a paused run reaches the legacy props as a
    // phase and a paused stage alone.
    render(
      <GraphEnrichmentPipeline
        {...base}
        inferredEdges={{ enabled: true, exists: true, edge_count: 12 }}
        augmentation={{
          enabled: true, total_nodes: 120, augmented_nodes: 40, validated_nodes: 120,
          avg_confidence: 0.9, low_confidence_count: 0, last_validate_at: '2026-10-01T00:00:00Z',
        }}
        knowledge={{ enabled: true, running: false, chunks_embedded: 50, last_run_at: null }}
        fastSyncPhase="paused"
        fastPaused
        fastPausedStage="catalogue"
        pipelineGroups={{
          ...noGroups,
          fast_sync: run('fast_sync', 'paused', 'catalogue', { structural: 'completed', inferred_edges: 'completed' }),
        }}
      />,
    );
    // Upstream: finished in this run.
    expect(stateOf('structural')).toBe('complete');
    expect(stateOf('inferred_edges')).toBe('complete');
    // The anchor keeps its cold state ('stale'), which StageRow paints paused.
    // data-stage-state reads 'paused' for a live paused run's paused stage
    // whatever its resolved state (verdicts V6), so it cannot tell 'stale'
    // from, say, 'not_built'. The stats line (derived from the resolved
    // state) pins the cold state: the prior run's coverage, not 'Not run'.
    expect(stateOf('catalogue')).toBe('paused');
    expect(row('catalogue')).toHaveTextContent('Paused · 33% coverage · 90% conf');
    expect(row('catalogue')).not.toHaveTextContent('Not run');
    // Downstream: not reached in this run, prior data notwithstanding (A7).
    expect(stateOf('validation')).toBe('not_built');
    expect(stateOf('knowledge')).toBe('not_built');
  });

  // A9 keeps a failed verdict in last_runs under a barrier with nothing
  // running, so a stuck rebuild still shows the failure that explains it;
  // both sources reach the same branch.
  it.each([
    {
      source: 'live',
      props: {
        finalizePhase: 'failed',
        pipelineGroups: {
          ...noGroups,
          finalize: {
            ...run('finalize', 'failed', 'rules', { atlas: 'completed', rules: 'failed' }),
            error: 'boom',
            stage_errors: { rules: 'boom' },
          },
        },
      },
    },
    {
      source: 'journal',
      props: {
        pipelineLastRuns: {
          ...noLastRuns,
          finalize: {
            source: 'journal', run_id: 'r2', status: 'failed', finished_at: 2,
            stage_results: { rules: 'failed' }, error: 'boom',
          },
        },
      },
    },
  ] satisfies { source: string; props: Partial<GraphEnrichmentPipelineProps> }[])(
    "A8: a failed $source verdict under a rebuild barrier renders StageRow's error && isRebuilding branch",
    ({ props }) => {
      render(<GraphEnrichmentPipeline {...base} {...props} barrier={rebuildBarrier} />);
      const rules = row('rules');
      expect(stateOf('rules')).toBe('error');
      // isRunning is true for error && isRebuilding, so the row keeps the
      // current-stage indicator and draws the progress bar, with the stats
      // line ('Failed', asserted last) under it.
      expect(within(rules).getByTestId('current-stage-indicator')).toBeInTheDocument();
      // The rebuild variant with the failed overlay (red top half at full
      // width over the green bottom half), not the orange in-progress rebuild
      // fill or the blue initialize bar.
      const failedFill = rules.querySelector<HTMLElement>('.bg-red-500');
      expect(failedFill).not.toBeNull();
      expect(failedFill?.style.width).toBe('100%');
      expect(rules.querySelector('.bg-success')).not.toBeNull();
      expect(rules.querySelector('.bg-orange-500')).toBeNull();
      expect(rules.querySelector('.bg-blue-500')).toBeNull();
      expect(rules).toHaveTextContent('Failed');
    },
  );

  it('U3: under a Deep-scoped rebuild a stale failed fast verdict is not an active rebuild stage', () => {
    // A forced Deep rebuild drops finalize's state machine but not
    // fast_sync's, so fast's earlier failed run is still live.
    render(
      <GraphEnrichmentPipeline
        {...base}
        barrier={{ active: true, reason: 'rebuild', scope: 'enrichment' }}
        fastSyncPhase="failed"
        deepEnrichmentPhase="running"
        deepCurrentStage="clustering"
        epistemic={{ enabled: true, enriched_nodes: 40, avg_confidence: 0.9, running: false }}
        clusterRunning
        pipelineGroups={{
          ...noGroups,
          fast_sync: {
            ...run('fast_sync', 'failed', 'validation', {
              structural: 'completed', inferred_edges: 'completed', catalogue: 'completed', validation: 'failed',
            }),
            error: 'boom',
            stage_errors: { validation: 'boom' },
          },
          deep_enrichment: run('deep_enrichment', 'running', 'clustering', {
            enrichment: 'completed', group_reasoning: 'completed',
          }),
        }}
      />,
    );
    expect(stateOf('validation')).toBe('error');
    expect(stateOf('clustering')).toBe('rebuilding');
    const indicated = screen.getAllByTestId('current-stage-indicator')
      .map((el) => el.closest('[data-stage-id]')?.getAttribute('data-stage-id'));
    expect(indicated).toEqual(['clustering']);
    // The fast row is a plain failed row: stats line, no rebuild bar.
    const validation = row('validation');
    expect(validation).toHaveTextContent('Failed');
    expect(validation.querySelector('.bg-red-500')).toBeNull();
    expect(validation.querySelector('.bg-success')).toBeNull();
  });

  it('U3: under a stuck Fast-scoped rebuild a failed deep journal verdict is not an active rebuild stage', () => {
    // A failed Fast rebuild leaves its 'sync' barrier in place
    // (maybe_clear_scoped_barrier clears on completion only). The forced
    // rebuild dropped deep's state machine, so deep's pre-rebuild journal
    // row is served, and A9 keeps its failed verdict.
    render(
      <GraphEnrichmentPipeline
        {...base}
        barrier={{ active: true, reason: 'rebuild', scope: 'sync' }}
        fastSyncPhase="failed"
        pipelineGroups={{
          ...noGroups,
          fast_sync: {
            ...run('fast_sync', 'failed', 'validation', {
              structural: 'completed', inferred_edges: 'completed', catalogue: 'completed', validation: 'failed',
            }),
            error: 'boom',
            stage_errors: { validation: 'boom' },
          },
        }}
        pipelineLastRuns={{
          ...noLastRuns,
          deep_enrichment: {
            source: 'journal', run_id: 'r3', status: 'failed', finished_at: 2,
            stage_results: { clustering: 'failed' }, error: 'boom',
          },
        }}
      />,
    );
    expect(stateOf('validation')).toBe('error');
    expect(stateOf('clustering')).toBe('error');
    // Fast is the rebuild's scope, so its failed row keeps A8's branch.
    const indicated = screen.getAllByTestId('current-stage-indicator')
      .map((el) => el.closest('[data-stage-id]')?.getAttribute('data-stage-id'));
    expect(indicated).toEqual(['validation']);
    // The deep row is a plain failed row: stats line, no rebuild bar.
    const clustering = row('clustering');
    expect(clustering).toHaveTextContent('Failed');
    expect(clustering.querySelector('.bg-red-500')).toBeNull();
    expect(clustering.querySelector('.bg-success')).toBeNull();
  });

  // Finalize is in scope only for a full ('all') rebuild: a Deep rebuild's
  // barrier clears when deep completes, before finalize starts.
  it.each(['sync', 'enrichment'] as const)(
    'U3: under a stuck %s-scoped rebuild a failed finalize verdict is not an active rebuild stage',
    (scope) => {
      render(
        <GraphEnrichmentPipeline
          {...base}
          barrier={{ active: true, reason: 'rebuild', scope }}
          finalizePhase="failed"
          pipelineGroups={{
            ...noGroups,
            finalize: {
              ...run('finalize', 'failed', 'rules', { atlas: 'completed', rules: 'failed' }),
              error: 'boom',
              stage_errors: { rules: 'boom' },
            },
          }}
        />,
      );
      expect(stateOf('rules')).toBe('error');
      expect(screen.queryAllByTestId('current-stage-indicator')).toEqual([]);
      const rules = row('rules');
      expect(rules).toHaveTextContent('Failed');
      expect(rules.querySelector('.bg-red-500')).toBeNull();
      expect(rules.querySelector('.bg-success')).toBeNull();
    },
  );

  // The Deep-scoped rebuild of the U3 case above, as a reusable fixture.
  const deepScoped: Partial<GraphEnrichmentPipelineProps> = {
    barrier: { active: true, reason: 'rebuild', scope: 'enrichment' },
    fastSyncPhase: 'failed',
    deepEnrichmentPhase: 'running',
    deepCurrentStage: 'clustering',
    epistemic: { enabled: true, enriched_nodes: 40, avg_confidence: 0.9, running: false },
    clusterRunning: true,
    pipelineGroups: {
      ...noGroups,
      fast_sync: {
        ...run('fast_sync', 'failed', 'validation', {
          structural: 'completed', inferred_edges: 'completed', catalogue: 'completed', validation: 'failed',
        }),
        error: 'boom',
        stage_errors: { validation: 'boom' },
      },
      deep_enrichment: run('deep_enrichment', 'running', 'clustering', {
        enrichment: 'completed', group_reasoning: 'completed',
      }),
    },
  };

  it('U3: collapsed, a group outside the rebuild scope draws no rebuild bar under its rollup', () => {
    render(<GraphEnrichmentPipeline {...base} {...deepScoped} fastCollapsed deepCollapsed />);
    const fast = screen.getByTestId('pipeline-group-rollup-fast_sync');
    expect(fast).toHaveAttribute('data-rollup-state', 'error');
    expect(fast.querySelector('.bg-orange-500')).toBeNull();
    expect(fast.querySelector('.bg-success')).toBeNull();
    // The rebuild's own group keeps its bar.
    const deep = screen.getByTestId('pipeline-group-rollup-deep_enrichment');
    expect(deep.querySelector('.bg-success')).not.toBeNull();
  });

  it('U3: collapsed, deep under a stuck Fast-scoped rebuild draws no rebuild bar', () => {
    render(
      <GraphEnrichmentPipeline
        {...base}
        deepCollapsed
        barrier={{ active: true, reason: 'rebuild', scope: 'sync' }}
        pipelineLastRuns={{
          ...noLastRuns,
          deep_enrichment: {
            source: 'journal', run_id: 'r3', status: 'failed', finished_at: 2,
            stage_results: { clustering: 'failed' }, error: 'boom',
          },
        }}
      />,
    );
    const deep = screen.getByTestId('pipeline-group-rollup-deep_enrichment');
    expect(deep).toHaveAttribute('data-rollup-state', 'error');
    expect(deep.querySelector('.bg-success')).toBeNull();
  });

  it.each(['sync', 'enrichment'] as const)(
    'U3: collapsed, finalize under a %s-scoped rebuild draws no rebuild bar',
    (scope) => {
      render(
        <GraphEnrichmentPipeline
          {...base}
          finalizeCollapsed
          barrier={{ active: true, reason: 'rebuild', scope }}
          pipelineGroups={{
            ...noGroups,
            finalize: run('finalize', 'failed', 'rules', { atlas: 'completed', rules: 'failed' }),
          }}
        />,
      );
      const fin = screen.getByTestId('pipeline-group-rollup-finalize');
      expect(fin).toHaveAttribute('data-rollup-state', 'error');
      expect(fin.querySelector('.bg-success')).toBeNull();
    },
  );

  it('U3: inside a Deep-scoped rebuild a failed deep verdict keeps A8\'s rebuild branch', () => {
    // The rebuild's deep run failed at clustering and its barrier is stuck.
    render(
      <GraphEnrichmentPipeline
        {...base}
        barrier={{ active: true, reason: 'rebuild', scope: 'enrichment' }}
        deepEnrichmentPhase="failed"
        epistemic={{ enabled: true, enriched_nodes: 40, avg_confidence: 0.9, running: false }}
        pipelineGroups={{
          ...noGroups,
          deep_enrichment: {
            ...run('deep_enrichment', 'failed', 'clustering', {
              enrichment: 'completed', group_reasoning: 'completed', clustering: 'failed',
            }),
            error: 'boom',
            stage_errors: { clustering: 'boom' },
          },
        }}
      />,
    );
    const clustering = row('clustering');
    expect(stateOf('clustering')).toBe('error');
    expect(within(clustering).getByTestId('current-stage-indicator')).toBeInTheDocument();
    const failedFill = clustering.querySelector<HTMLElement>('.bg-red-500');
    expect(failedFill?.style.width).toBe('100%');
    expect(clustering.querySelector('.bg-success')).not.toBeNull();
  });
});
