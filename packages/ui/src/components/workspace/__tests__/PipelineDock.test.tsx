import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { PipelineDock } from '../PipelineDock';
import { pipelineHeadline } from '../../trace/stageResolver';

afterEach(cleanup);

describe('PipelineDock', () => {
  it('renders minified by default while keeping [data-testid="pipeline-panel"] mounted in DOM', () => {
    const onRunOrPause = vi.fn();
    const onExpandedChange = vi.fn();
    const onToggleAutoRun = vi.fn();

    render(
      <PipelineDock
        headline={pipelineHeadline({})}
        pendingCount={12}
        stale
        autoRun={false}
        onToggleAutoRun={onToggleAutoRun}
        onRunOrPause={onRunOrPause}
        expanded={false}
        onExpandedChange={onExpandedChange}
        groups={[
          { id: 'fast_sync', label: 'Fast Sync', state: 'complete', detail: '5/5' },
          { id: 'deep_enrichment', label: 'Deep Enrichment', state: 'idle', detail: '3/5' },
          { id: 'finalize', label: 'Finalize', state: 'idle', detail: '5/5' },
        ]}
      >
        <div data-testid="pipeline-panel">3x5 stages</div>
      </PipelineDock>,
    );

    expect(screen.getByTestId('pipeline-dock-toggle')).toHaveAttribute('aria-expanded', 'false');
    expect(screen.getByTestId('pipeline-panel')).toBeInTheDocument();
    expect(screen.getByTestId('pipeline-dock-status')).toHaveTextContent('Stale · 12 files to run');

    // Pressing Run calls onRunOrPause AND expands the pipeline drawer
    fireEvent.click(screen.getByTestId('pipeline-dock-run-btn'));
    expect(onRunOrPause).toHaveBeenCalledTimes(1);
    expect(onExpandedChange).toHaveBeenCalledWith(true);

    // Toggling Auto-run emits change
    fireEvent.click(screen.getByRole('switch'));
    expect(onToggleAutoRun).toHaveBeenCalledWith(true);
  });

  it('keeps live running status and Pause action visible while minified', () => {
    const onRunOrPause = vi.fn();
    const onExpandedChange = vi.fn();

    const runningHeadline = pipelineHeadline({
      live: {
        fast_sync: null,
        deep_enrichment: {
          project_id: 'p1',
          group: 'deep_enrichment',
          phase: 'running',
          current_stage: 'clustering',
          current_stage_index: 3,
          total_stages: 5,
          started_at: 1,
          finished_at: null,
          error: null,
          stage_results: {},
        },
        finalize: null,
      },
    });

    render(
      <PipelineDock
        headline={runningHeadline}
        autoRun
        onToggleAutoRun={vi.fn()}
        onRunOrPause={onRunOrPause}
        expanded={false}
        onExpandedChange={onExpandedChange}
        groups={[
          { id: 'fast_sync', label: 'Fast Sync', state: 'complete', detail: '5/5' },
          { id: 'deep_enrichment', label: 'Deep Enrichment', state: 'running', detail: '3/5' },
          { id: 'finalize', label: 'Finalize', state: 'idle', detail: '0/5' },
        ]}
      >
        <div data-testid="pipeline-panel">3x5 stages</div>
      </PipelineDock>,
    );

    expect(screen.getByTestId('pipeline-dock-toggle')).toHaveAttribute('aria-expanded', 'false');
    expect(screen.getByTestId('pipeline-dock-status')).toHaveTextContent(runningHeadline.label);
    expect(screen.getByTestId('pipeline-dock-run-btn')).toHaveTextContent('Pause');

    // Clicking Pause stops run without forcing drawer open
    fireEvent.click(screen.getByTestId('pipeline-dock-run-btn'));
    expect(onRunOrPause).toHaveBeenCalledTimes(1);
    expect(onExpandedChange).not.toHaveBeenCalled();
  });
});
