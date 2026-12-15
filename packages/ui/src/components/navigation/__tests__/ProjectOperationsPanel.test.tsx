/**
 * Task 6 guard — the operations panel shell.
 *
 * vitest.config.ts sets `globals: false`, so describe/it/expect/vi/afterEach are
 * imported explicitly and `cleanup` is called by hand — @testing-library/react
 * only auto-registers an afterEach when a global one exists. vitest.setup.ts
 * pulls in `@testing-library/jest-dom/vitest`, so `toBeInTheDocument` is
 * available. The include glob matches this `__tests__/` sibling.
 *
 * Three contract clauses are pinned here and nowhere else:
 *   §8  Escape is consumed by the topmost surface only, and the panel stops the
 *       keystroke it consumes.
 *   §9  focus moves to the heading on open and returns to the opener on close;
 *       the landmark is named `Operations for <project>`.
 *   §8  z-[45], w-[22rem] + max-w-full, and a stable exported id with no
 *       aria-controls anywhere.
 */
import { useState, type ComponentProps } from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import {
  ProjectOperationsPanel,
  PROJECT_OPERATIONS_PANEL_ID,
} from '../ProjectOperationsPanel';
import type { ProjectSummary } from '../../../types';
import {
  ProjectOperationsSections,
  type ProjectOperationsSectionsProps,
} from '../ProjectOperationsPanel.sections';

afterEach(cleanup);

const project: ProjectSummary = {
  id: 'p1',
  name: 'Demo',
  path: '/tmp/demo',
  mode: 'standalone',
  status: 'fresh',
  activity_status: 'active',
  priority_level: 'none',
};

function setup(over: Partial<ComponentProps<typeof ProjectOperationsPanel>> = {}) {
  const onClose = vi.fn();
  render(<ProjectOperationsPanel open project={project} onClose={onClose} {...over} />);
  return { onClose };
}

/** Stand in for a modal the panel launched, or one launched over it. */
function withRole(role: 'dialog' | 'alertdialog', run: () => void, opts?: { modal?: boolean }) {
  const el = document.createElement('div');
  el.setAttribute('role', role);
  if (role === 'dialog' && opts?.modal !== false) {
    el.setAttribute('aria-modal', 'true');
  }
  document.body.appendChild(el);
  try {
    run();
  } finally {
    el.remove();
  }
}

/**
 * A trigger, an unrelated control, and the panel — enough to watch focus move
 * across a real open -> close transition. `unmountTrigger` reproduces the one
 * case the restore must not chase: the row that owns the trigger going away in
 * the same commit that opens the panel.
 */
function Harness({ unmountTrigger = false }: { unmountTrigger?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      {!(unmountTrigger && open) && (
        <button data-testid="trigger" onClick={() => setOpen(true)}>
          ops
        </button>
      )}
      <button data-testid="elsewhere">elsewhere</button>
      <ProjectOperationsPanel open={open} project={project} onClose={() => setOpen(false)} />
    </>
  );
}

/**
 * The helper is typed by the real props interface so a wrong prop name is a
 * compile error — vitest transpiles with esbuild and never typechecks, so an
 * untyped fixture factory would let one ship.
 */
function sectionProps(
  over: Partial<ProjectOperationsSectionsProps> = {},
): ProjectOperationsSectionsProps {
  return {
    project,
    onSetActive: vi.fn(),
    onSetAutoBuild: vi.fn(),
    onSetPriority: vi.fn(),
    onUnarchive: vi.fn(),
    onDelete: vi.fn(),
    ...over,
  };
}

function renderSections(over: Partial<ProjectOperationsSectionsProps> = {}) {
  render(<ProjectOperationsSections {...sectionProps(over)} />);
}

const activeBox = () => screen.getByRole('checkbox', { name: 'Serve over MCP' }) as HTMLButtonElement;
const autoBuildBox = () => screen.getByRole('checkbox', { name: 'Auto-run incremental builds' }) as HTMLButtonElement;

/**
 * Resolve what a control actually *describes*, rather than what happens to sit
 * next to it. `Checkbox` takes an explicit `aria-label`, and an aria-label wins
 * the name computation outright — so adjacent prose is unreachable unless it is
 * wired with `aria-describedby`. A `getByText` assertion would pass over that.
 */
const describedText = (el: Element) =>
  document.getElementById(el.getAttribute('aria-describedby') ?? '')?.textContent ?? '';

describe('ProjectOperationsPanel shell', () => {
  it('renders nothing when closed', () => {
    setup({ open: false });
    expect(screen.queryByRole('complementary')).toBeNull();
  });

  it('is a non-modal landmark named for the project whose controls it holds', () => {
    setup();
    const region = screen.getByRole('complementary', { name: 'Operations for Demo' });
    expect(region.tagName).toBe('ASIDE');
    expect(region.getAttribute('aria-modal')).toBeNull();
  });

  it('carries the exported panel id', () => {
    setup();
    expect(screen.getByRole('complementary').id).toBe(PROJECT_OPERATIONS_PANEL_ID);
    expect(PROJECT_OPERATIONS_PANEL_ID).toBe('project-operations-panel');
  });

  it('names the project in a heading and shows its path', () => {
    setup();
    expect(screen.getByRole('heading', { name: 'Demo' })).toBeInTheDocument();
    expect(screen.getByText('/tmp/demo')).toBeInTheDocument();
  });

  it('renders a locked project — the shell makes no tier assumption', () => {
    setup({ project: { ...project, activity_status: 'locked' } });
    expect(screen.getByRole('complementary', { name: 'Operations for Demo' })).toBeInTheDocument();
  });

  it('renders children in a body that scrolls independently of the header', () => {
    setup({ children: <p data-testid="sections">sections</p> });
    const body = screen.getByTestId('sections').parentElement!;
    expect(body.className).toContain('overflow-y-auto');
    expect(body.contains(screen.getByRole('heading', { name: 'Demo' }))).toBe(false);
  });

  it('closes on the close button', () => {
    const { onClose } = setup();
    fireEvent.click(screen.getByRole('button', { name: 'Close project operations' }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('does NOT close when the canvas behind it is clicked', () => {
    const { onClose } = setup();
    fireEvent.mouseDown(document.body);
    fireEvent.click(document.body);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('layers above the z-40 catchers and below the z-50 band', () => {
    setup();
    expect(screen.getByRole('complementary').className.split(/\s+/)).toContain('z-[45]');
  });

  it('cannot overflow a main area narrower than its own width', () => {
    setup();
    const classes = screen.getByRole('complementary').className.split(/\s+/);
    expect(classes).toContain('w-[22rem]');
    expect(classes).toContain('max-w-full');
  });
});

describe('ProjectOperationsPanel Escape precedence', () => {
  it('closes on Escape when it is the topmost surface', () => {
    const { onClose } = setup();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('ignores every other key', () => {
    const { onClose } = setup();
    fireEvent.keyDown(document, { key: 'Enter' });
    fireEvent.keyDown(document, { key: 'Esc' });
    expect(onClose).not.toHaveBeenCalled();
  });

  it('yields Escape to an open dialog above it', () => {
    const { onClose } = setup();
    withRole('dialog', () => {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onClose).not.toHaveBeenCalled();
    });
  });

  it('yields Escape to an open alertdialog above it', () => {
    const { onClose } = setup();
    withRole('alertdialog', () => {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onClose).not.toHaveBeenCalled();
    });
  });

  it('does NOT yield Escape to a non-modal inline role="dialog" (DEC-8 rollback)', () => {
    const { onClose } = setup();
    withRole(
      'dialog',
      () => {
        fireEvent.keyDown(document, { key: 'Escape' });
        expect(onClose).toHaveBeenCalledTimes(1);
      },
      { modal: false },
    );
  });

  it('closes on the next Escape once the dialog above it has gone', () => {
    const { onClose } = setup();
    withRole('dialog', () => {
      fireEvent.keyDown(document, { key: 'Escape' });
    });
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('stops the keystroke it consumes reaching any other listener', () => {
    const laterOnDocument = vi.fn();
    const onWindow = vi.fn();
    const { onClose } = setup();
    // Registered AFTER the panel's, on the same node: only
    // stopImmediatePropagation suppresses this one. The window listener stands
    // in for SettingsOverlay and ModularDashboard, which both listen there.
    document.addEventListener('keydown', laterOnDocument);
    window.addEventListener('keydown', onWindow);
    try {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onClose).toHaveBeenCalledTimes(1);
      expect(laterOnDocument).not.toHaveBeenCalled();
      expect(onWindow).not.toHaveBeenCalled();
    } finally {
      document.removeEventListener('keydown', laterOnDocument);
      window.removeEventListener('keydown', onWindow);
    }
  });

  it('lets Escape through untouched while closed', () => {
    const onWindow = vi.fn();
    const { onClose } = setup({ open: false });
    window.addEventListener('keydown', onWindow);
    try {
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(onClose).not.toHaveBeenCalled();
      expect(onWindow).toHaveBeenCalledTimes(1);
    } finally {
      window.removeEventListener('keydown', onWindow);
    }
  });
});

describe('ProjectOperationsPanel focus', () => {
  it('moves focus to the heading on open and back to the opener on close', () => {
    render(<Harness />);
    const trigger = screen.getByTestId('trigger');
    trigger.focus();
    fireEvent.click(trigger);
    expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Demo' }));
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(document.activeElement).toBe(trigger);
  });

  it('does not steal focus back when the user has already moved it elsewhere', () => {
    render(<Harness />);
    const trigger = screen.getByTestId('trigger');
    trigger.focus();
    fireEvent.click(trigger);
    const elsewhere = screen.getByTestId('elsewhere');
    elsewhere.focus();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(document.activeElement).toBe(elsewhere);
  });

  it('does not chase an opener that unmounted with its row', () => {
    render(<Harness unmountTrigger />);
    const trigger = screen.getByTestId('trigger');
    trigger.focus();
    fireEvent.click(trigger);
    expect(screen.queryByTestId('trigger')).toBeNull();
    expect(() => fireEvent.keyDown(document, { key: 'Escape' })).not.toThrow();
    expect(document.activeElement).toBe(document.body);
  });
});

describe('ProjectOperationsSections — background tasks', () => {
  it('toggles Serve over MCP on an active project', () => {
    const onSetActive = vi.fn();
    renderSections({ onSetActive });
    fireEvent.click(activeBox());
    expect(onSetActive).toHaveBeenCalledWith(false);
  });

  it('will not let an archived project be activated', () => {
    const onSetActive = vi.fn();
    renderSections({
      onSetActive,
      project: { ...project, activity_status: 'locked' },
    });
    expect(activeBox().disabled).toBe(true);
    fireEvent.click(activeBox());
    expect(onSetActive).not.toHaveBeenCalled();
    expect(describedText(activeBox())).toMatch(/unarchive it first/i);
  });

  it('describes the Serve over MCP control programmatically, not merely beside it', () => {
    renderSections();
    expect(describedText(activeBox())).toMatch(/expose this project's index to connected tools/i);
  });

  it('toggles auto-build on and off, independently of the MCP toggle', () => {
    const onSetAutoBuild = vi.fn();
    renderSections({ onSetAutoBuild, project: { ...project, auto_rebuild_enabled: false } });
    expect(autoBuildBox().getAttribute('aria-checked')).toBe('false');
    fireEvent.click(autoBuildBox());
    expect(onSetAutoBuild).toHaveBeenCalledWith(true);
  });

  it('shows auto-build as checked when the project has it configured', () => {
    renderSections({ project: { ...project, auto_rebuild_enabled: true } });
    expect(autoBuildBox().getAttribute('aria-checked')).toBe('true');
  });

  it('disables auto-build for reverse-engineer projects with an explanation', () => {
    const onSetAutoBuild = vi.fn();
    renderSections({
      onSetAutoBuild,
      project: { ...project, pipeline_mode: 'reverse_engineer' },
    });
    expect(autoBuildBox().disabled).toBe(true);
    fireEvent.click(autoBuildBox());
    expect(onSetAutoBuild).not.toHaveBeenCalled();
    expect(describedText(autoBuildBox())).toMatch(/not available for reverse-engineering/i);
  });

  it('disables auto-build for archived projects', () => {
    const onSetAutoBuild = vi.fn();
    renderSections({
      onSetAutoBuild,
      project: { ...project, activity_status: 'locked' },
    });
    expect(autoBuildBox().disabled).toBe(true);
    expect(describedText(autoBuildBox())).toMatch(/unarchive it first/i);
  });
});

describe('ProjectOperationsSections — scheduler priority', () => {
  it('offers the three levels by name, not one overloaded star', () => {
    renderSections();
    expect(screen.getByRole('radio', { name: 'Standard' })).toBeTruthy();
    expect(screen.getByRole('radio', { name: 'Boost' })).toBeTruthy();
    expect(screen.getByRole('radio', { name: 'Exclusive' })).toBeTruthy();
    expect(screen.getByRole('radiogroup', { name: 'Scheduler priority' })).toBeTruthy();
  });

  it("marks the project's current level", () => {
    renderSections({ project: { ...project, priority_level: 'boost' } });
    expect((screen.getByRole('radio', { name: 'Boost' }) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByRole('radio', { name: 'Standard' }) as HTMLInputElement).checked).toBe(
      false,
    );
  });

  it('calls onSetPriority with the level chosen', () => {
    const onSetPriority = vi.fn();
    renderSections({ onSetPriority, project: { ...project, priority_level: 'boost' } });
    fireEvent.click(screen.getByRole('radio', { name: 'Exclusive' }));
    expect(onSetPriority).toHaveBeenCalledWith('exclusive');
  });

  it('associates the exclusive warning with the control, not just the page', () => {
    renderSections();
    expect(describedText(screen.getByRole('radio', { name: 'Exclusive' }))).toMatch(
      /other projects/i,
    );
  });
});

describe('ProjectOperationsSections — lifecycle', () => {
  it('deletes behind a typed confirmation, and leaves the index on disk', () => {
    const onDelete = vi.fn();
    renderSections({ onDelete });
    fireEvent.click(screen.getByRole('button', { name: /^Delete project/ }));
    const dialog = screen.getByRole('alertdialog');
    expect(dialog.textContent).toMatch(/index files stay on disk/i);
    expect(dialog.textContent).not.toMatch(/purge/i);
    expect((screen.getByRole('button', { name: 'Delete' }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(onDelete).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText(/type the project name/i), { target: { value: 'Demo' } });
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(onDelete).toHaveBeenCalledTimes(1);
  });

  it('moves focus into the typed-confirm input', () => {
    renderSections();
    fireEvent.click(screen.getByRole('button', { name: /^Delete project/ }));
    expect(document.activeElement).toBe(screen.getByLabelText(/type the project name/i));
  });

  it('does not offer Archive: it existed to free a Free-tier slot', () => {
    renderSections({ project: { ...project, activity_status: 'inactive' } });
    expect(screen.queryByRole('button', { name: 'Archive project' })).toBeNull();
  });

  it('offers Unarchive for an archived project', () => {
    const onUnarchive = vi.fn();
    renderSections({ onUnarchive, project: { ...project, activity_status: 'locked' } });
    expect(screen.queryByRole('button', { name: 'Archive project' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Unarchive project' }));
    expect(onUnarchive).toHaveBeenCalledTimes(1);
  });
});

describe('ProjectOperationsSections — inside the panel', () => {
  it('Escape at the confirm step closes the dialog, not the whole panel', () => {
    const { onClose } = setup({
      children: <ProjectOperationsSections {...sectionProps()} />,
    });
    fireEvent.click(screen.getByRole('button', { name: /^Delete project/ }));
    expect(screen.getByRole('alertdialog')).toBeTruthy();

    // The panel's listener is registered first and yields, because a dialog is
    // on screen; ConfirmDialog's own listener cancels itself.
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(onClose).not.toHaveBeenCalled();

    // With the dialog gone the panel is topmost again and takes the next press.
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('scopes its control ids so two instances cannot cross-wire', () => {
    render(
      <>
        <ProjectOperationsSections {...sectionProps()} />
        <ProjectOperationsSections {...sectionProps()} />
      </>,
    );
    const ids = screen.getAllByRole('checkbox', { name: 'Serve over MCP' }).map((el) => el.id);
    expect(ids).toHaveLength(2);
    expect(new Set(ids).size).toBe(2);
    expect(ids.every(Boolean)).toBe(true);
  });
});

describe('ProjectOperationsSections — archeology launch affordance', () => {
  it('is absent when no handler is supplied', () => {
    renderSections();
    expect(screen.queryByRole('button', { name: /reverse-engineering/i })).toBeNull();
  });

  it('opens the pre-flight when invoked', () => {
    const onLaunchArcheologyPreflight = vi.fn();
    renderSections({ onLaunchArcheologyPreflight });
    fireEvent.click(screen.getByRole('button', { name: /reverse-engineering/i }));
    expect(onLaunchArcheologyPreflight).toHaveBeenCalledTimes(1);
  });

  it('says consent is required and names no model', () => {
    renderSections({ onLaunchArcheologyPreflight: vi.fn() });
    // Anchored on the heading's ROLE, not on its text. A bare
    // getByText(/reverse-engineering/i) matches BOTH the Section's <h3> and the
    // Button's own text node — Button renders `children` as a direct text node
    // (primitives/Button.tsx:69-76) — and getBy* throws on two matches. The four
    // Section titles this panel renders are "Background tasks", "Scheduler
    // priority", "Reverse-engineering" and "Lifecycle", so the anchored regex
    // resolves to exactly one heading.
    const section = screen
      .getByRole('heading', { name: /^reverse-engineering$/i })
      .closest('section')!;
    // A1: the panel says a run needs consent and never names a model or a tier.
    // The estimate itself belongs to the modal, which can refuse three separate
    // ways (`fits`, `locality.satisfied`, `gate.allowed`); a copy of it here
    // would go stale and misreport all three.
    expect(section.textContent).toMatch(/consent/i);
    expect(section.textContent).not.toMatch(/claude|gpt|gemini|opus|sonnet|llama/i);
  });

  it('exposes the explanation as the button’s description, not as text that merely sits nearby', () => {
    renderSections({ onLaunchArcheologyPreflight: vi.fn() });
    const launch = screen.getByRole('button', { name: /reverse-engineering/i });
    // Contract §9: "Every control description in the panel is associated
    // programmatically (aria-describedby), not merely adjacent text." What this
    // button consents to — the WHOLE SOURCE TREE leaving the machine — is
    // exactly the sentence a reader must not have to go hunting for. Reached by
    // Tab, or from a screen reader's element list, an unassociated paragraph is
    // simply not there.
    //
    // describedText (Task 7's helper) resolves aria-describedby -> the
    // referenced element's text, and returns '' when the attribute is absent or
    // its IDREF dangles. Both failure modes therefore fail these assertions —
    // which is why the description is COMPUTED here rather than asserted as a
    // bare attribute, and why this needs no jest-dom matcher import.
    expect(launch.getAttribute('aria-describedby')).toBeTruthy();
    expect(describedText(launch)).toMatch(/consent/i);
    expect(describedText(launch)).toMatch(/whole source tree/i);
  });
});

describe('ProjectOperationsSections — Location relink section (Phase 152)', () => {
  it('is absent when onRelink is omitted', () => {
    renderSections();
    expect(screen.queryByRole('heading', { name: /^location$/i })).toBeNull();
  });

  it('renders warning when path_exists is false and saves new path via onRelink', async () => {
    const onRelink = vi.fn().mockResolvedValue(undefined);
    renderSections({
      project: { ...project, path_exists: false },
      onRelink,
    });
    expect(screen.getByText(/folder not found/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /edit path/i }));

    const input = screen.getByLabelText('Project folder path') as HTMLInputElement;
    expect(input.getAttribute('aria-invalid')).toBe('false');
    fireEvent.change(input, { target: { value: '/tmp/demo-moved' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    await vi.waitFor(() => {
      expect(onRelink).toHaveBeenCalledWith('/tmp/demo-moved', undefined);
    });
  });

  it('offers Relink anyway confirmation on UNVERIFIED and displays inline error on POINTER_MISMATCH', async () => {
    const onRelink = vi
      .fn()
      .mockRejectedValueOnce({ code: 'UNVERIFIED', message: 'No marker' })
      .mockResolvedValueOnce(undefined);

    renderSections({ onRelink });
    fireEvent.click(screen.getByRole('button', { name: /edit path/i }));
    const input = screen.getByLabelText('Project folder path');
    fireEvent.change(input, { target: { value: '/tmp/unmarked' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    const confirmBtn = await screen.findByRole('button', { name: 'Relink anyway' });
    expect(input.getAttribute('aria-invalid')).toBe('true');
    expect(describedText(input)).toMatch(/no sourceprep marker found/i);

    fireEvent.click(confirmBtn);
    await vi.waitFor(() => {
      expect(onRelink).toHaveBeenCalledWith('/tmp/unmarked', true);
    });

    // Foreign pointer mismatch shows error with no retry confirm button
    const mismatchRelink = vi.fn().mockRejectedValue({
      code: 'POINTER_MISMATCH',
      message: "Owned by 'OtherRepo'",
    });
    cleanup();
    renderSections({ onRelink: mismatchRelink });
    fireEvent.click(screen.getByRole('button', { name: /edit path/i }));
    fireEvent.change(screen.getByLabelText('Project folder path'), {
      target: { value: '/tmp/other' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    expect(await screen.findByText(/owned by 'OtherRepo'/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Relink anyway' })).toBeNull();
  });
});
