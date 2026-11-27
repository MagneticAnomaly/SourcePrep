import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { OverviewCanvas } from '../OverviewCanvas';
import type { PipelineHeadline } from '../../trace/stageResolver';
import type { AgentActivityData, OverviewFreshnessSummary } from '../types';

afterEach(cleanup);

const baseHeadline: PipelineHeadline = {
  state: 'completed',
  label: 'Idle',
  isAlert: false,
};

const baseFreshness: OverviewFreshnessSummary = {
  indexExists: true,
  traceEnabled: true,
  traceExists: true,
  stale: false,
  staleCount: 0,
  untracedCount: 0,
  coveragePct: 99.4,
  tracedFiles: 2333,
  totalFiles: 2358,
  totalChunks: 14200,
  graphNodes: 33631,
  lastBuildAt: new Date(Date.now() - 4 * 60_000).toISOString(),
};

const baseAgent: AgentActivityData = {
  served: true,
  activityStatus: 'active',
  lastCallAt: Math.floor(Date.now() / 1000) - 120,
  lastClientDisplay: 'Claude Code',
  calls24h: 42,
  consecutiveEmptySearches: 0,
  p50LatencyMs: 1400,
  observationsTotal: 67,
  observationsFresh: 67,
  observationsStale: 0,
  recentCalls: [
    {
      at: Math.floor(Date.now() / 1000) - 120,
      tool: 'prep_search',
      intent: 'explain',
      empty: false,
      elapsed_ms: 1420,
      result_chars: 4722,
      client: 'Claude Code',
      query_preview: 'how does stageResolver resolve [REDACTED]?',
    },
  ],
  alerts: [],
};

describe('OverviewCanvas', () => {
  it('renders calm trust digest, keeps pipelineSlot mounted, and hides query preview until expanded', () => {
    render(
      <OverviewCanvas
        projectName="SourcePrep"
        headline={baseHeadline}
        freshness={baseFreshness}
        agent={baseAgent}
        pipelineSlot={<div data-testid="pipeline-panel">Pipeline stages</div>}
      />,
    );

    expect(screen.getByText('Index fresh')).toBeInTheDocument();
    expect(screen.getByText('Served over MCP')).toBeInTheDocument();
    expect(screen.getByText(/Last agent call/)).toBeInTheDocument();
    expect(screen.getAllByText(/Claude Code/).length).toBeGreaterThan(0);

    // Pipeline slot stays mounted in DOM for Phase 145 Playwright smoke even when collapsed
    expect(screen.getByTestId('pipeline-panel')).toBeInTheDocument();

    // Redacted preview is hidden until row click; tool uses human title from mcp-display.ts
    expect(screen.queryByText(/how does stageResolver/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Prep: Code Search/i }));
    expect(screen.getByText(/how does stageResolver/)).toBeInTheDocument();
  });

  it('labels CodeIndex-only projects clearly when trace is disabled', () => {
    render(
      <OverviewCanvas
        projectName="DocsRepo"
        headline={baseHeadline}
        freshness={{
          ...baseFreshness,
          traceEnabled: false,
          traceExists: false,
        }}
        agent={baseAgent}
      />,
    );

    expect(screen.getByText('Code index · Fresh (Graph off)')).toBeInTheDocument();
  });

  it('renders 2-step first-run onboarding when neither index nor trace exists', () => {
    const onInit = vi.fn();
    render(
      <OverviewCanvas
        projectName="NewRepo"
        headline={{ state: 'idle', label: 'Idle', isAlert: false }}
        freshness={{
          ...baseFreshness,
          indexExists: false,
          traceExists: false,
        }}
        agent={{ ...baseAgent, lastCallAt: null, calls24h: 0, recentCalls: [] }}
        onInitializeIndex={onInit}
      />,
    );

    expect(screen.getByTestId('first-run-onboarding')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('first-run-initialize-btn'));
    expect(onInit).toHaveBeenCalledTimes(1);
  });
});
