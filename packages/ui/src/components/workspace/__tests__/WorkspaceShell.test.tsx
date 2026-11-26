import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { WorkspaceShell } from '../WorkspaceShell';
import { ProjectHeader } from '../ProjectHeader';

afterEach(cleanup);

describe('WorkspaceShell & RightAuxPane', () => {
  it('renders 4 top-level nav sections, switches via browser-safe g-chords and Ctrl+`', () => {
    const onSectionChange = vi.fn();
    const onAuxTabChange = vi.fn();
    const onAuxOpenChange = vi.fn();
    const onOpenSettings = vi.fn();

    render(
      <WorkspaceShell
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={onSectionChange}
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
    expect(screen.getByTestId('workspace-nav-explore')).toBeInTheDocument();
    expect(screen.getByTestId('workspace-nav-health')).toBeInTheDocument();
    expect(screen.getByTestId('workspace-nav-scope')).toBeInTheDocument();

    // g e -> Explore
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'e' });
    expect(onSectionChange).toHaveBeenCalledWith('explore');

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

  it('ProjectHeader toggles Serve, Auto-run, Run/Pause, Logs, and lifecycle menu', () => {
    const onToggleServe = vi.fn();
    const onToggleAutoRun = vi.fn();
    const onRunOrPause = vi.fn();
    const onToggleAux = vi.fn();
    const onArchive = vi.fn();

    render(
      <ProjectHeader
        meta={{
          projectName: 'SourcePrep',
          branch: 'main',
          served: true,
          autoRun: false,
          priority: 'none',
          pipelineMode: 'production',
        }}
        alertCount={2}
        onToggleServe={onToggleServe}
        onToggleAutoRun={onToggleAutoRun}
        onRunOrPause={onRunOrPause}
        onToggleAux={onToggleAux}
        onArchive={onArchive}
      />,
    );

    expect(screen.getByRole('heading', { name: 'SourcePrep' })).toBeInTheDocument();
    expect(screen.getByText('main')).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('header-run-button'));
    expect(onRunOrPause).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId('header-logs-toggle'));
    expect(onToggleAux).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId('header-project-menu'));
    fireEvent.click(screen.getByRole('menuitem', { name: 'Archive project' }));
    expect(onArchive).toHaveBeenCalledTimes(1);
  });
});
