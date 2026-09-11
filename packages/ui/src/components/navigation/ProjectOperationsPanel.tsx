import { useEffect, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';
import type { ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';

/**
 * The `id` on the panel's `<aside>`. Exported so tests and deep links can
 * address it. It is deliberately not used as an `aria-controls` target: the
 * panel unmounts when closed, so the IDREF would dangle for the whole closed
 * state and fail an accessibility audit. The trigger carries `aria-expanded`
 * and nothing else.
 */
export const PROJECT_OPERATIONS_PANEL_ID = 'project-operations-panel';

export interface ProjectOperationsPanelProps {
  /** Whether the panel is open. When false it renders nothing at all. */
  open: boolean;
  /** The project whose operations the panel holds. */
  project: ProjectSummary;
  /** Called when the user dismisses the panel. */
  onClose(): void;
  className?: string;
  /** The panel's contents. The shell declares only what it reads. */
  children?: ReactNode;
}

/**
 * ProjectOperationsPanel — the per-project operations surface at the left edge
 * of the canvas, beside the sidebar.
 *
 * It is a non-modal `complementary` landmark: no `aria-modal`, no focus trap,
 * and no outside-click dismissal, because it reports live state and the canvas
 * behind it has to stay usable while a run is watched. It closes on its own
 * close button, on Escape, and on the trigger that opened it.
 *
 * Escape is handled by the topmost surface only. While any dialog is on screen
 * the panel ignores the keystroke and lets that dialog consume it; otherwise the
 * panel closes and stops the event, so one press never closes a second surface
 * behind it.
 *
 * Focus moves to the heading when the panel opens and returns to whatever opened
 * it when the panel closes, unless that element has gone away or the user has
 * already moved focus somewhere else.
 *
 * It positions itself with `absolute inset-y-0 left-0` inside AppShell's content
 * region, so it starts at the sidebar's right edge at any sidebar width and
 * leaves the tab strip alone.
 */
export function ProjectOperationsPanel({
  open,
  project,
  onClose,
  className,
  children,
}: ProjectOperationsPanelProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  // The Escape listener is registered once per open, from a ref, so an inline
  // `onClose` arrow from App.tsx cannot silently tear it down and re-register it
  // on every render.
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      // Escape belongs to the topmost surface. Every modal that can sit over
      // this panel is a dialog or an alertdialog; this panel is a complementary
      // landmark, so it can never match itself. Evaluated at event time, so it
      // does not depend on which listener registered first — and the panel is
      // always open before any modal it launches, so it always registers first.
      if (document.querySelector('[role="dialog"],[role="alertdialog"]')) return;
      // Implies stopPropagation, so this also stops the window-level Escape
      // listeners that would otherwise close a second surface on the same press.
      e.stopImmediatePropagation();
      onCloseRef.current();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    openerRef.current = document.activeElement as HTMLElement | null;
    headingRef.current?.focus();
    return () => {
      const opener = openerRef.current;
      openerRef.current = null;
      // The opener can be gone: closing the panel because its project changed
      // unmounts the row that owned the trigger in the same commit.
      if (!opener || !opener.isConnected) return;
      // Passive-effect cleanup runs after the <aside> has already been removed,
      // so on the ordinary close path focus has fallen to <body> and restoring
      // it is right. If something else already owns focus, leave it alone.
      const active = document.activeElement;
      if (active === null || active === document.body || !active.isConnected) {
        opener.focus();
      }
    };
  }, [open]);

  if (!open) return null;

  return (
    <aside
      id={PROJECT_OPERATIONS_PANEL_ID}
      role="complementary"
      aria-label={`Operations for ${project.name}`}
      className={cn(
        'absolute inset-y-0 left-0 z-[45] w-[22rem] max-w-full flex flex-col',
        'bg-surface border-r border-border shadow-xl',
        className,
      )}
    >
      <div className="flex items-start justify-between gap-2 p-4 border-b border-border">
        <div className="min-w-0">
          <h2
            ref={headingRef}
            tabIndex={-1}
            className="font-semibold text-sm text-text truncate outline-none"
          >
            {project.name}
          </h2>
          <p
            className="text-xs text-text-muted font-mono truncate mt-0.5"
            title={project.path}
          >
            {project.path}
          </p>
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={onClose}
          aria-label="Close project operations"
          className="shrink-0 text-text-muted hover:bg-surface-raised hover:text-text"
        >
          <X className="w-4 h-4" />
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto">{children}</div>
    </aside>
  );
}
