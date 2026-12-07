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

  it('renders stale/pending pipeline hero, progress bars, pending file preview, single-click 15-stage toggle, and Inclusive RAG File Tree card', () => {
    const onRunPending = vi.fn();
    const onOpenPipeline = vi.fn();
    const onOpenScope = vi.fn();

    render(
      <OverviewCanvas
        projectName="SourcePrep"
        headline={baseHeadline}
        freshness={{
          ...baseFreshness,
          stale: true,
          staleCount: 10,
          traceStaleCount: 10,
          untracedCount: 45,
          pendingPipelineCount: 55,
          tracedFiles: 2342,
          totalFiles: 2397,
          coveragePct: 97.7,
          enrichedNodes: 2035,
          totalEnrichableNodes: 2343,
          pendingFilesPreview: [
            { path: 'PRODUCT.md', kind: 'untraced' },
            { path: 'src/prep/dashboard/src/App.tsx', kind: 'stale' },
          ],
          includedPathsList: ['docs', 'src'],
          activeScopeName: 'Global',
          excludedCount: 12,
        }}
        agent={baseAgent}
        pipelineSlot={<div data-testid="pipeline-panel">Pipeline stages</div>}
        onRunPending={onRunPending}
        onOpenPipeline={onOpenPipeline}
        onOpenScope={onOpenScope}
      />,
    );

    expect(screen.getByTestId('overview-freshness-status')).toHaveTextContent(
      'Repo stale · 55 files to run',
    );
    expect(screen.getByTestId('overview-coverage-bar')).toHaveAttribute('aria-valuenow', '98');
    expect(screen.getByTestId('overview-deep-bar')).toHaveAttribute('aria-valuenow', '87');
    expect(screen.getByTestId('overview-pending-files')).toHaveTextContent('PRODUCT.md');
    expect(screen.getByTestId('overview-pending-files')).toHaveTextContent('+53 more in queue');

    fireEvent.click(screen.getByTestId('overview-run-pending-btn'));
    expect(onRunPending).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId('overview-open-pipeline-btn'));
    expect(onOpenPipeline).toHaveBeenCalledTimes(1);

    const toggleBtn = screen.getByTestId('overview-toggle-stages-btn');
    expect(toggleBtn).toHaveAttribute('aria-expanded', 'false');
    expect(toggleBtn).toHaveTextContent('Show 15 stages');
    fireEvent.click(toggleBtn);
    expect(toggleBtn).toHaveAttribute('aria-expanded', 'true');
    expect(toggleBtn).toHaveTextContent('Hide 15 stages');

    expect(screen.getByTestId('overview-rag-scope-card')).toHaveTextContent('Inclusive RAG File Tree');
    expect(screen.getByTestId('overview-rag-scope-card')).toHaveTextContent('docs');
    fireEvent.click(screen.getByTestId('overview-open-rag-tree-btn'));
    expect(onOpenScope).toHaveBeenCalledTimes(1);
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
