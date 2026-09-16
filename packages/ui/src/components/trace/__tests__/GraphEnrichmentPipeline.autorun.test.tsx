/**
 * Auto-run is the single automation authority (spec 2026-09-15).
 * The panel has no Manual/Auto/Schedule pills and no group Run buttons.
 * One Run button (stages 1–15) appears only when auto-run is off.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { GraphEnrichmentPipeline } from '../GraphEnrichmentPipeline';
import type { GraphEnrichmentPipelineProps } from '../GraphEnrichmentPipeline';

const base: GraphEnrichmentPipelineProps = {
  trace: { enabled: true, exists: true, building: false, counts: { nodes: 12, edges: 8 }, last_build_at: null },
  onStopRebuild: () => {},
  fastCollapsed: true,
  deepCollapsed: true,
  finalizeCollapsed: true,
};

afterEach(cleanup);

describe('GraphEnrichmentPipeline — auto-run', () => {
  it('shows one Run button when auto-run is off', () => {
    render(<GraphEnrichmentPipeline {...base} autoRunEnabled={false} onRunAll={() => {}} />);
    expect(screen.getByTestId('pipeline-run-all')).toBeEnabled();
    expect(screen.queryByText('Watching')).toBeNull();
  });

  it('hides Run and shows Watching when auto-run is on', () => {
    render(<GraphEnrichmentPipeline {...base} autoRunEnabled={true} onRunAll={() => {}} />);
    expect(screen.queryByTestId('pipeline-run-all')).toBeNull();
    expect(screen.getByText('Watching')).toBeInTheDocument();
  });

  it('disables Run when the project limit is reached', () => {
    render(<GraphEnrichmentPipeline {...base} autoRunEnabled={false} onRunAll={() => {}} limitReached />);
    expect(screen.getByTestId('pipeline-run-all')).toBeDisabled();
  });

  it('renders no mode pills anywhere', () => {
    render(<GraphEnrichmentPipeline {...base} autoRunEnabled={false} onRunAll={() => {}} fastCollapsed={false} deepCollapsed={false} finalizeCollapsed={false} />);
    expect(screen.queryByText('Manual')).toBeNull();
    expect(screen.queryByText('Sched')).toBeNull();
    expect(screen.queryByTestId('pipeline-run-fast_sync')).toBeNull();
    expect(screen.queryByTestId('pipeline-run-deep_enrichment')).toBeNull();
    expect(screen.queryByTestId('pipeline-run-finalize')).toBeNull();
  });

  it('no longer takes Serve state or auto_config into account', () => {
    const src = readFileSync(resolve(__dirname, '..', 'GraphEnrichmentPipeline.tsx'), 'utf-8');
    expect(src).not.toMatch(/\binactive\b/);
    expect(src).not.toMatch(/SlidingSwitch/);
    expect(src).not.toMatch(/EnrichmentAutoConfig/);
  });
});
