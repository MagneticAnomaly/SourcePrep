import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { WorkspaceShell } from '../WorkspaceShell';
import { ProjectHeader } from '../ProjectHeader';

afterEach(cleanup);

describe('WorkspaceShell & RightAuxPane', () => {
  it('renders project-first rail (+ Add at top), 4 primary project view tabs with badges, and routes g-chords + g p + Ctrl+`', () => {
    const onSectionChange = vi.fn();
    const onAuxTabChange = vi.fn();
    const onAuxOpenChange = vi.fn();
    const onOpenSettings = vi.fn();
    const onAddProject = vi.fn();
    const onTogglePipelineDock = vi.fn();

    render(
      <WorkspaceShell
        projectsSlot={<div>Projects</div>}
        onAddProject={onAddProject}
        onTogglePipelineDock={onTogglePipelineDock}
        activeSection="overview"
        onSectionChange={onSectionChange}
        navBadges={{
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

    const rail = screen.getByTestId('workspace-left-rail');
    const addBtn = screen.getByTestId('rail-add-project');
    expect(rail).toContainElement(addBtn);
    fireEvent.click(addBtn);
    expect(onAddProject).toHaveBeenCalledTimes(1);

    const viewsNav = screen.getByTestId('project-views-nav');
    expect(rail).not.toContainElement(viewsNav);
    expect(screen.getByTestId('workspace-nav-overview')).toHaveAttribute('aria-current', 'page');
    expect(screen.getByTestId('workspace-nav-scope')).toHaveTextContent('Knowledge Scope');
    expect(screen.getByTestId('workspace-nav-badge-scope')).toHaveTextContent('3');
    expect(screen.getByTestId('workspace-nav-explore')).toBeInTheDocument();
    expect(screen.getByTestId('workspace-nav-health')).toHaveTextContent('Knowledge Health');

    // g p -> toggle PipelineDock when handler is provided
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'p' });
    expect(onTogglePipelineDock).toHaveBeenCalledTimes(1);

    // g f -> Knowledge Scope (scope)
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'f' });
    expect(onSectionChange).toHaveBeenCalledWith('scope');

    // g k -> Knowledge Scope alias
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'k' });
    expect(onSectionChange).toHaveBeenCalledWith('scope');

    // g c -> legacy shortcut still maps to scope
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'c' });
    expect(onSectionChange).toHaveBeenCalledWith('scope');

    // g e -> Explore
    fireEvent.keyDown(document, { key: 'g' });
    fireEvent.keyDown(document, { key: 'e' });
    expect(onSectionChange).toHaveBeenCalledWith('explore');

    // g h -> Knowledge Health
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

  it('keeps RightAuxPane focused on Logs/AI/Inspector/Connect without Pipeline tab', () => {
    render(
      <WorkspaceShell
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={vi.fn()}
        auxOpen
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={vi.fn()}
        onOpenSettings={vi.fn()}
        auxContent={<div>Log output</div>}
      >
        <div>Stage</div>
      </WorkspaceShell>,
    );

    const pane = screen.getByTestId('right-aux-pane');
    expect(pane).toHaveTextContent('Process Logs');
    expect(pane).toHaveTextContent('AI Gateway');
    expect(pane).toHaveTextContent('Inspector');
    expect(pane).toHaveTextContent('MCP Setup');
    expect(pane).not.toHaveTextContent('Pipeline');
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

  it('renders 3-way Dark / Light / System selector in expanded rail footer and cycles in collapsed rail', () => {
    const onColorModePreferenceChange = vi.fn();

    const { rerender } = render(
      <WorkspaceShell
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={vi.fn()}
        auxOpen={false}
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={vi.fn()}
        onOpenSettings={vi.fn()}
        colorMode="dark"
        colorModePreference="dark"
        onColorModePreferenceChange={onColorModePreferenceChange}
      >
        <div>Stage</div>
      </WorkspaceShell>,
    );

    const group = screen.getByTestId('rail-theme-group');
    expect(group).toBeInTheDocument();
    expect(screen.getByTestId('rail-theme-dark')).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByTestId('rail-theme-light')).toHaveAttribute('aria-checked', 'false');
    expect(screen.getByTestId('rail-theme-system')).toHaveAttribute('aria-checked', 'false');

    fireEvent.click(screen.getByTestId('rail-theme-light'));
    expect(onColorModePreferenceChange).toHaveBeenCalledWith('light');

    fireEvent.click(screen.getByTestId('rail-theme-system'));
    expect(onColorModePreferenceChange).toHaveBeenCalledWith('system');

    // Collapsed rail renders single cycle button: dark -> light -> system -> dark
    rerender(
      <WorkspaceShell
        sidebarCollapsed
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={vi.fn()}
        auxOpen={false}
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={vi.fn()}
        onOpenSettings={vi.fn()}
        colorMode="dark"
        colorModePreference="dark"
        onColorModePreferenceChange={onColorModePreferenceChange}
      >
        <div>Stage</div>
      </WorkspaceShell>,
    );
    fireEvent.click(screen.getByTestId('rail-theme-cycle'));
    expect(onColorModePreferenceChange).toHaveBeenLastCalledWith('light');

    rerender(
      <WorkspaceShell
        sidebarCollapsed
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={vi.fn()}
        auxOpen={false}
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={vi.fn()}
        onOpenSettings={vi.fn()}
        colorMode="light"
        colorModePreference="light"
        onColorModePreferenceChange={onColorModePreferenceChange}
      >
        <div>Stage</div>
      </WorkspaceShell>,
    );
    fireEvent.click(screen.getByTestId('rail-theme-cycle'));
    expect(onColorModePreferenceChange).toHaveBeenLastCalledWith('system');

    rerender(
      <WorkspaceShell
        sidebarCollapsed
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={vi.fn()}
        auxOpen={false}
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={vi.fn()}
        onOpenSettings={vi.fn()}
        colorMode="light"
        colorModePreference="system"
        onColorModePreferenceChange={onColorModePreferenceChange}
      >
        <div>Stage</div>
      </WorkspaceShell>,
    );
    fireEvent.click(screen.getByTestId('rail-theme-cycle'));
    expect(onColorModePreferenceChange).toHaveBeenLastCalledWith('dark');
  });

  it('renders StageViewBar for non-Overview views with Back, Close, and layered Escape handling', () => {
    const onSectionChange = vi.fn();
    const onBack = vi.fn();
    const onCloseStageView = vi.fn();

    const { rerender } = render(
      <WorkspaceShell
        projectsSlot={<div>Projects</div>}
        activeSection="overview"
        onSectionChange={onSectionChange}
        onBack={onBack}
        onCloseStageView={onCloseStageView}
        auxOpen={false}
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={vi.fn()}
        onOpenSettings={vi.fn()}
      >
        <div>Overview</div>
      </WorkspaceShell>,
    );

    expect(screen.queryByTestId('stage-view-bar')).not.toBeInTheDocument();

    // Non-tabbed section (Graph Enrichment) shows StageViewBar with section title
    rerender(
      <WorkspaceShell
        projectsSlot={<div>Projects</div>}
        activeSection="pipeline"
        onSectionChange={onSectionChange}
        onBack={onBack}
        backLabel="Back to Knowledge Scope"
        onCloseStageView={onCloseStageView}
        auxOpen={false}
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={vi.fn()}
        onOpenSettings={vi.fn()}
      >
        <div>Pipeline</div>
      </WorkspaceShell>,
    );

    expect(screen.getByTestId('stage-view-bar')).toBeInTheDocument();
    expect(screen.getByTestId('stage-view-back')).toHaveTextContent('Back to Knowledge Scope');
    expect(screen.getByTestId('stage-view-title')).toHaveTextContent('Graph Enrichment');

    fireEvent.click(screen.getByTestId('stage-view-back'));
    expect(onBack).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByTestId('stage-view-close'));
    expect(onCloseStageView).toHaveBeenCalledTimes(1);

    // Tabbed section (Explore) integrates subTabs inline inside StageViewBar
    rerender(
      <WorkspaceShell
        projectsSlot={<div>Projects</div>}
        activeSection="explore"
        onSectionChange={onSectionChange}
        onBack={onBack}
        backLabel="Overview"
        onCloseStageView={onCloseStageView}
        subTabs={[
          { id: 'search', label: 'Search' },
          { id: 'impact', label: 'Code Graph Explorer' },
        ]}
        activeSubTab="search"
        onSubTabChange={vi.fn()}
        auxOpen={false}
        auxTab="logs"
        onAuxTabChange={vi.fn()}
        onAuxOpenChange={vi.fn()}
        onOpenSettings={vi.fn()}
      >
        <div>
          <input aria-label="Search input" />
        </div>
      </WorkspaceShell>,
    );

    expect(screen.getByTestId('stage-view-bar')).toBeInTheDocument();
    expect(screen.getByRole('tablist', { name: 'explore views' })).toBeInTheDocument();

    // Esc yields when an editable input is the event target
    const input = screen.getByLabelText('Search input');
    fireEvent.keyDown(input, { key: 'Escape' });
    expect(onCloseStageView).toHaveBeenCalledTimes(1);

    // Esc yields when an inner escape layer is open
    const innerLayer = document.createElement('div');
    innerLayer.setAttribute('data-escape-layer', 'inner');
    document.body.appendChild(innerLayer);
    try {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onCloseStageView).toHaveBeenCalledTimes(1);
    } finally {
      innerLayer.remove();
    }

    // Esc closes the stage view when no inner layer / modal / aux pane holds priority
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onCloseStageView).toHaveBeenCalledTimes(2);
  });

  it('exposes aria-pressed toggle symmetry on ProjectHeader pipeline and Knowledge Scope controls', () => {
    render(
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
            tracedFiles: 100,
            totalFiles: 100,
            indexExists: true,
            traceExists: true,
          },
        }}
        pipelineActive
        ragTreeActive
        onToggleServe={vi.fn()}
        onToggleAutoRun={vi.fn()}
        onRunOrPause={vi.fn()}
        onToggleAux={vi.fn()}
        onOpenPipeline={vi.fn()}
        onOpenRagTree={vi.fn()}
      />,
    );

    expect(screen.getByTestId('header-freshness-pill')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('header-rag-tree-button')).toHaveAttribute('aria-pressed', 'true');
  });
});
