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
function withRole(role: 'dialog' | 'alertdialog', run: () => void) {
  const el = document.createElement('div');
  el.setAttribute('role', role);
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
