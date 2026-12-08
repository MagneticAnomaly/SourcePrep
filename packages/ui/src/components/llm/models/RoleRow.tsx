import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Check, MoreHorizontal } from 'lucide-react';
import { cn } from '../../../lib/utils';
import { StatusGlyph } from './StatusGlyph';
import type { RoleStatus } from './roles';

export interface RowMenuItem {
  label: string;
  onSelect: () => void;
  disabled?: boolean;
  /** Renders as a checkable item. */
  checked?: boolean;
  danger?: boolean;
}

export interface RoleRowProps {
  /** DOM id — the deep-link target (`?focus=`). */
  anchorId: string;
  label: string;
  powers: ReactNode;
  status?: RoleStatus;
  picker: ReactNode;
  /** Small facts under the picker: context window, local/cloud. */
  facts?: ReactNode;
  menu?: RowMenuItem[];
  highlighted?: boolean;
  last?: boolean;
}

/**
 * One role, one control. Label and what it powers on the left; status and
 * the model picker on the right; row-specific actions behind `⋯`.
 */
export function RoleRow({ anchorId, label, powers, status, picker, facts, menu, highlighted, last }: RoleRowProps) {
  const showDetail = status && (status.kind === 'error' || status.kind === 'missing') && status.detail;
  return (
    <div
      id={anchorId}
      data-highlighted={highlighted || undefined}
      className={cn(
        'scroll-mt-24 py-4 -mx-6 px-6 transition-colors duration-700',
        !last && 'border-b border-border-subtle',
        highlighted && 'bg-primary/5',
      )}
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:gap-6">
        <div className="min-w-0 flex-1 pt-1.5">
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium text-text">{label}</span>
          </div>
          <div className="mt-0.5 text-sm text-text-muted">{powers}</div>
        </div>
        <div className="flex w-full items-start gap-2 sm:w-[360px] sm:shrink-0">
          <div className="min-w-0 flex-1">
            {picker}
            {(status || facts) && (
              <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-text-muted">
                {status && status.kind !== 'inherit' && status.kind !== 'unset' && <StatusGlyph status={status} />}
                {facts}
              </div>
            )}
          </div>
          {menu && menu.length > 0 && <RowMenu label={`More options for ${label}`} items={menu} />}
        </div>
      </div>
      {showDetail && (
        <p className="mt-2 text-xs text-text-muted sm:pl-0" role="status">
          {status!.detail}
        </p>
      )}
    </div>
  );
}

export function RowMenu({ label, items, icon, triggerContent, triggerClassName }: {
  label: string;
  items: RowMenuItem[];
  icon?: ReactNode;
  /** Replaces the icon-only trigger with visible content (e.g. a text button). */
  triggerContent?: ReactNode;
  triggerClassName?: string;
}) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ top: number; right: number } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const close = useCallback((refocus = true) => {
    setOpen(false);
    if (refocus) btnRef.current?.focus();
  }, []);

  useLayoutEffect(() => {
    if (!open || !btnRef.current) return;
    const place = () => {
      const r = btnRef.current!.getBoundingClientRect();
      setPos({ top: r.bottom + 4, right: window.innerWidth - r.right });
    };
    place();
    window.addEventListener('scroll', place, true);
    window.addEventListener('resize', place);
    return () => {
      window.removeEventListener('scroll', place, true);
      window.removeEventListener('resize', place);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    requestAnimationFrame(() => menuRef.current?.querySelector<HTMLElement>('[role^="menuitem"]:not([disabled])')?.focus());
    const onDown = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!menuRef.current?.contains(t) && !btnRef.current?.contains(t)) close(false);
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [open, close]);

  const onMenuKey = (e: React.KeyboardEvent) => {
    const els = Array.from(menuRef.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]:not([disabled])') ?? []);
    const i = els.indexOf(document.activeElement as HTMLElement);
    if (e.key === 'ArrowDown') { e.preventDefault(); els[(i + 1) % els.length]?.focus(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); els[(i - 1 + els.length) % els.length]?.focus(); }
    else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    else if (e.key === 'Tab') close(false);
  };

  return (
    <>
      <button
        ref={btnRef}
        type="button"
        aria-label={triggerContent ? undefined : label}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className={triggerClassName ?? 'mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-text-muted transition-colors hover:bg-surface-raised hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary'}
      >
        {triggerContent ?? icon ?? <MoreHorizontal className="w-4 h-4" aria-hidden />}
      </button>
      {open && pos && createPortal(
        <div
          ref={menuRef}
          role="menu"
          aria-label={label}
          onKeyDown={onMenuKey}
          className="fixed z-[140] min-w-[200px] rounded-md border border-border bg-surface py-1 shadow-[0_8px_24px_-6px_rgba(0,0,0,0.25)]"
          style={{ top: pos.top, right: pos.right }}
        >
          {items.map((item) => (
            <button
              key={item.label}
              type="button"
              role={item.checked === undefined ? 'menuitem' : 'menuitemcheckbox'}
              aria-checked={item.checked === undefined ? undefined : item.checked}
              disabled={item.disabled}
              onClick={() => { close(); item.onSelect(); }}
              className={cn(
                'flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm focus-visible:outline-none focus-visible:bg-surface-raised hover:bg-surface-raised disabled:cursor-not-allowed disabled:opacity-50',
                item.danger ? 'text-error' : 'text-text',
              )}
            >
              {item.checked !== undefined && (
                <span aria-hidden className={cn('inline-flex h-3.5 w-3.5 items-center justify-center rounded-sm border', item.checked ? 'border-primary bg-primary text-primary-foreground' : 'border-border')}>
                  {item.checked && <Check className="h-3 w-3" strokeWidth={3} />}
                </span>
              )}
              {item.label}
            </button>
          ))}
        </div>,
        document.body,
      )}
    </>
  );
}
