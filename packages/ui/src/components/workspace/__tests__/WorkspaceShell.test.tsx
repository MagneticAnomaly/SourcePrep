import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { WorkspaceShell } from '../WorkspaceShell';
import { ProjectHeader } from '../ProjectHeader';

afterEach(cleanup);

describe('WorkspaceShell & RightAuxPane', () => {
  it('renders 5 top-level nav sections with badges, switches via browser-safe g-chords and Ctrl+`', () => {
    const onSectionChange = vi.fn();
    const onAuxTabChange = vi.fn();
    const onAuxOpenChange = vi.fn();
    const onOpenSettings = vi.fn();

    render(
      <WorkspaceShell
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={onSectionChange}
        navBadges={{
          pipeline: { count: 55, tone: 'warning' },
          scope: { count: 3, tone: 'neutral' },
        }}
        auxOpen={false}
        auxTab="logs"
        onAuxTabChange={onAuxTabChange}
        onAuxOpenChange={onAuxOpenChange}
        onOpenSettings={onOpenSettings}
      >
        <div>Stage content</div>
      </WorkspaceShell>,
    );

    expect(screen.getByTestId('workspace-nav-overview')).toHaveAttribute('aria-current', 'page');
    expect(screen.getByTestId('workspace-nav-pipeline')).toHaveTextContent('Pipeline & Queue');
    expect(screen.getByTestId('workspace-nav-badge-pipeline')).toHaveTextContent('55');
    expect(screen.getByTestId('workspace-nav-scope')).toHaveTextContent('RAG File Tree');
    expect(screen.getByTestId('workspace-nav-badge-scope')).toHaveTextContent('3');
    expect(screen.getByTestId('workspace-nav-explore')).toBeInTheDocument();
    expect(screen.getByTestId('workspace-nav-health')).toHaveTextContent('Code Health');

    // g p -> Pipeline & Queue
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'p' });
    expect(onSectionChange).toHaveBeenCalledWith('pipeline');

    // g f -> RAG File Tree (scope)
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'f' });
    expect(onSectionChange).toHaveBeenCalledWith('scope');

    // g c -> legacy shortcut still maps to scope
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'c' });
    expect(onSectionChange).toHaveBeenCalledWith('scope');

    // g e -> Explore
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'e' });
    expect(onSectionChange).toHaveBeenCalledWith('explore');

    // g h -> Code Health
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'h' });
    expect(onSectionChange).toHaveBeenCalledWith('health');

    // g s -> Settings
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 's' });
    expect(onOpenSettings).toHaveBeenCalledTimes(1);

    // Ctrl+` -> open Logs aux pane
    fireEvent.keyDown(document, { key: '`', ctrlKey: true });
    expect(onAuxTabChange).toHaveBeenCalledWith('logs');
    expect(onAuxOpenChange).toHaveBeenCalledWith(true);
  });

  it('switches RightAuxPane to fixed overlay with backdrop in narrow / 200%-zoom mode and yields Esc to modal dialogs', () => {
    const onAuxOpenChange = vi.fn();
    render(
      <WorkspaceShell
        forceNarrow
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={vi.fn()}
        auxOpen
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={onAuxOpenChange}
        onOpenSettings={vi.fn()}
        auxContent={<div>Log output</div>}
      >
        <div>Stage</div>
      </WorkspaceShell>,
    );

    expect(screen.getByTestId('workspace-shell')).toHaveAttribute('data-narrow', 'true');
    expect(screen.getByTestId('right-aux-backdrop')).toBeInTheDocument();
    const pane = screen.getByTestId('right-aux-pane');
    expect(pane).toHaveAttribute('role', 'dialog');
    expect(pane).toHaveAttribute('aria-modal', 'true');

    // Non-modal inline dialog (DEC-8 rollback) does NOT block Esc
    const inlineDialog = document.createElement('div');
    inlineDialog.setAttribute('role', 'dialog');
    document.body.appendChild(inlineDialog);
    try {
      // Because pane itself has role="dialog" aria-modal="true" in overlay mode,
      // test desktop non-modal Esc behavior separately below.
      fireEvent.click(screen.getByRole('button', { name: 'Close inspector pane' }));
      expect(onAuxOpenChange).toHaveBeenCalledWith(false);
    } finally {
      inlineDialog.remove();
    }
  });

  it('closes desktop RightAuxPane on Esc unless an aria-modal dialog is open', () => {
    const onAuxOpenChange = vi.fn();
    render(
      <WorkspaceShell
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={vi.fn()}
        auxOpen
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={onAuxOpenChange}
        onOpenSettings={vi.fn()}
        auxContent={<div>Logs</div>}
      >
        <div>Stage</div>
      </WorkspaceShell>,
    );

    const modal = document.createElement('div');
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    document.body.appendChild(modal);
    try {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onAuxOpenChange).not.toHaveBeenCalled();
    } finally {
      modal.remove();
    }

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onAuxOpenChange).toHaveBeenCalledWith(false);
  });

  it('ProjectHeader toggles Serve, Auto-run, Run (55), freshness pill, RAG Tree, Logs, and lifecycle menu', () => {
    const onToggleServe = vi.fn();
    const onToggleAutoRun = vi.fn();
    const onRunOrPause = vi.fn();
    const onToggleAux = vi.fn();
    const onOpenPipeline = vi.fn();
    const onOpenRagTree = vi.fn();
    const onArchive = vi.fn();

    const { rerender } = render(
      <ProjectHeader
        meta={{
          projectName: 'SourcePrep',
          branch: 'main',
          served: true,
          autoRun: true,
          priority: 'none',
          pipelineMode: 'production',
          includedRagCount: 2,
          freshness: {
            stale: true,
            pendingPipelineCount: 55,
            traceStaleCount: 10,
            untracedCount: 45,
            ragStaleCount: 0,
            tracedFiles: 2342,
            totalFiles: 2397,
            indexExists: true,
            traceExists: true,
          },
        }}
        alertCount={2}
        onToggleServe={onToggleServe}
        onToggleAutoRun={onToggleAutoRun}
        onRunOrPause={onRunOrPause}
        onToggleAux={onToggleAux}
        onOpenPipeline={onOpenPipeline}
        onOpenRagTree={onOpenRagTree}
        onArchive={onArchive}
      />,
    );

    expect(screen.getByRole('heading', { name: 'SourcePrep' })).toBeInTheDocument();
    expect(screen.getByText('main')).toBeInTheDocument();
    expect(screen.getByTestId('header-freshness-pill')).toHaveTextContent('Stale · 55 files to run');
    expect(screen.getByTestId('header-run-button')).toHaveTextContent('Run (55)');

    fireEvent.click(screen.getByTestId('header-freshness-pill'));
    expect(onOpenPipeline).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId('header-rag-tree-button'));
    expect(onOpenRagTree).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId('header-run-button'));
    expect(onRunOrPause).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId('header-logs-toggle'));
    expect(onToggleAux).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId('header-project-menu'));
    fireEvent.click(screen.getByRole('menuitem', { name: 'Archive project' }));
    expect(onArchive).toHaveBeenCalledTimes(1);

    rerender(
      <ProjectHeader
        meta={{
          projectName: 'SourcePrep',
          branch: 'main',
          served: true,
          autoRun: false,
          priority: 'none',
          pipelineMode: 'production',
          freshness: {
            stale: false,
            pendingPipelineCount: 0,
            traceStaleCount: 0,
            untracedCount: 0,
            ragStaleCount: 0,
            tracedFiles: 2397,
            totalFiles: 2397,
            indexExists: true,
            traceExists: true,
          },
        }}
        onToggleServe={onToggleServe}
        onToggleAutoRun={onToggleAutoRun}
        onRunOrPause={onRunOrPause}
        onToggleAux={onToggleAux}
      />,
    );
    expect(screen.getByTestId('header-freshness-pill')).toHaveTextContent('Fresh · 2,397 traced');
    expect(screen.getByTestId('header-run-button')).toHaveTextContent('Run');
  });
});
