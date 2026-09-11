/**
 * ArcheologyWaves tests (plan S2).
 *
 * The three-wave view is what a reverse-engineering project has instead of a
 * 15-stage list: structural decomposition, one worker per subsystem, then
 * Reflexion and synthesis.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { ArcheologyWaves } from '../ArcheologyWaves';
import type { ArcheologyStatus, ArcheologyClusterStatus } from '../../../types';

afterEach(cleanup);

function cluster(over: Partial<ArcheologyClusterStatus> = {}): ArcheologyClusterStatus {
  return {
    cluster_id: 'cluster:net:0',
    name: 'net',
    state: 'complete',
    tokens_in: 12_000,
    tokens_out: 3_000,
    transitions_found: 4,
    workarounds_found: 1,
    ...over,
  };
}

const BASE: ArcheologyStatus = {
  enabled: true,
  snapshot_complete: true,
  cluster_count: 2,
  clusters: [
    cluster(),
    cluster({ cluster_id: 'cluster:store:1', name: 'store', transitions_found: 0, workarounds_found: 0 }),
  ],
  protocol_count: 3,
  reflexion: { convergences: 18, divergences: 2, absences: 1, convergence_rate: 0.857 },
  manifest: { finished: '2026-09-08T01:00:00Z' },
  stale: false,
};

const setup = (over: Partial<ArcheologyStatus> = {}, props = {}) =>
  render(<ArcheologyWaves status={{ ...BASE, ...over }} {...props} />);

describe('ArcheologyWaves', () => {
  it('renders one card per subsystem, not a stage list', () => {
    setup();
    expect(screen.getAllByTestId(/^archeology-cluster-card-/)).toHaveLength(2);
    expect(screen.queryByTestId('pipeline-stage-row')).toBeNull();
  });

  it('shows all three waves', () => {
    setup();
    expect(screen.getByTestId('archeology-wave-1')).toBeTruthy();
    expect(screen.getByTestId('archeology-wave-2')).toBeTruthy();
    expect(screen.getByTestId('archeology-wave-3')).toBeTruthy();
  });

  it('marks wave 1 complete once clusters exist, and pending when they do not', () => {
    setup();
    expect(screen.getByTestId('archeology-wave-1').getAttribute('data-state')).toBe('complete');
    cleanup();
    setup({ cluster_count: 0, clusters: [] });
    expect(screen.getByTestId('archeology-wave-1').getAttribute('data-state')).toBe('pending');
  });

  it('carries each cluster state onto its card', () => {
    setup({
      clusters: [
        cluster({ state: 'running' }),
        cluster({ cluster_id: 'c2', name: 'store', state: 'failed' }),
      ],
    });
    const cards = screen.getAllByTestId(/^archeology-cluster-card-/);
    expect(cards[0].getAttribute('data-state')).toBe('running');
    expect(cards[1].getAttribute('data-state')).toBe('failed');
  });

  it('shows tokens, transitions and workarounds per subsystem', () => {
    setup();
    const card = screen.getByTestId('archeology-cluster-card-cluster:net:0');
    expect(card.textContent).toContain('12,000');
    expect(card.textContent).toContain('3,000');
    expect(card.textContent).toContain('4');
  });

  it('reports convergence, divergences and protocols in wave 3', () => {
    setup();
    const w3 = screen.getByTestId('archeology-wave-3');
    expect(w3.textContent).toContain('86%');
    expect(w3.textContent).toContain('2');
    expect(w3.textContent).toContain('3');
  });

  it('leaves wave 3 pending while Reflexion has not run', () => {
    setup({ reflexion: null, snapshot_complete: false });
    expect(screen.getByTestId('archeology-wave-3').getAttribute('data-state')).toBe('pending');
  });

  it('shows the stale chip only when the tree has moved', () => {
    setup({ stale: true });
    expect(screen.getByTestId('archeology-stale-chip')).toBeTruthy();
    cleanup();
    setup({ stale: false });
    expect(screen.queryByTestId('archeology-stale-chip')).toBeNull();
  });

  it('counts completed subsystems against the total', () => {
    setup({
      cluster_count: 3,
      clusters: [
        cluster({ state: 'complete' }),
        cluster({ cluster_id: 'c2', state: 'running' }),
        cluster({ cluster_id: 'c3', state: 'pending' }),
      ],
    });
    expect(screen.getByTestId('archeology-wave-2').textContent).toContain('1 of 3');
  });

  // ── operations ───────────────────────────────────────────────────

  it('offers cancel only while a subsystem is running', () => {
    const onCancel = vi.fn();
    setup({ snapshot_complete: false, clusters: [cluster({ state: 'running' })] }, { onCancel });
    fireEvent.click(screen.getByTestId('archeology-cancel'));
    expect(onCancel).toHaveBeenCalled();
  });

  it('hides cancel when nothing is running', () => {
    setup({}, { onCancel: vi.fn() });
    expect(screen.queryByTestId('archeology-cancel')).toBeNull();
  });

  it('offers discard only once a snapshot is complete', () => {
    const onDiscard = vi.fn();
    setup({}, { onDiscard });
    fireEvent.click(screen.getByTestId('archeology-discard'));
    expect(onDiscard).toHaveBeenCalled();
    cleanup();
    setup({ snapshot_complete: false, clusters: [cluster({ state: 'running' })] }, { onDiscard: vi.fn() });
    expect(screen.queryByTestId('archeology-discard')).toBeNull();
  });

  it('offers a re-run once complete', () => {
    const onRerun = vi.fn();
    setup({}, { onRerun });
    fireEvent.click(screen.getByTestId('archeology-rerun'));
    expect(onRerun).toHaveBeenCalled();
  });

  it('omits every action when no handler is given', () => {
    setup();
    expect(screen.queryByTestId('archeology-discard')).toBeNull();
    expect(screen.queryByTestId('archeology-rerun')).toBeNull();
  });

  // ── A1 ───────────────────────────────────────────────────────────

  it('never renders a model name from the manifest', () => {
    setup({
      manifest: { finished: 'x', model_name: 'some-vendor-model', coordinator_model_name: 'another-one' },
    });
    expect(document.body.textContent).not.toContain('some-vendor-model');
    expect(document.body.textContent).not.toContain('another-one');
  });
});

// ── integration with the pipeline panel (S2) ─────────────────────────

describe('GraphEnrichmentPipeline archeology branch', () => {
  it('renders the waves when archeology is enabled, and nothing when it is not', async () => {
    const { GraphEnrichmentPipeline } = await import('../../trace/GraphEnrichmentPipeline');
    const base = {
      trace: { enabled: true, exists: true, building: false, counts: { nodes: 0, edges: 0 }, last_build_at: null },
      onStopRebuild: () => {},
    } as any;

    render(<GraphEnrichmentPipeline {...base} archeology={BASE} />);
    expect(screen.getByTestId('archeology-waves')).toBeTruthy();
    cleanup();

    render(<GraphEnrichmentPipeline {...base} />);
    expect(screen.queryByTestId('archeology-waves')).toBeNull();
    cleanup();

    render(<GraphEnrichmentPipeline {...base} archeology={{ ...BASE, enabled: false }} />);
    expect(screen.queryByTestId('archeology-waves')).toBeNull();
  });
});
