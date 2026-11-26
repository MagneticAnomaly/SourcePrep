import { useState, useRef, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { MoreHorizontal, ArchiveRestore, Archive, Trash2 } from 'lucide-react';
import { cn } from '../../lib/utils';

export interface ProjectRowOverflowMenuProps {
  projectName: string;
  isLocked: boolean;
  /** Keep trigger visible even when row is not hovered (always true for locked rows). */
  alwaysVisible?: boolean;
  onUnarchive?: () => void;
  onArchive?: () => void;
  onDelete?: () => void;
}

/**
 * ProjectRowOverflowMenu
 *
 * Compact portaled `⋯` lifecycle menu for sidebar project rows (especially
 * locked/archived rows that cannot be selected into the main workspace).
 */
export function ProjectRowOverflowMenu({
  projectName,
  isLocked,
  alwaysVisible = false,
  onUnarchive,
  onArchive,
  onDelete,
}: ProjectRowOverflowMenuProps) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState({ top: 0, left: 0 });
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    if (btnRef.current) {
      const rect = btnRef.current.getBoundingClientRect();
      setCoords({
        top: rect.bottom + 4,
        left: Math.min(rect.left, window.innerWidth - 180),
      });
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        setOpen(false);
        btnRef.current?.focus();
      }
    };
    const onOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (btnRef.current?.contains(target) || menuRef.current?.contains(target)) return;
      setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onOutside);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onOutside);
    };
  }, [open]);

  if (!onUnarchive && !onArchive && !onDelete) return null;

  return (
    <>
      <button
        ref={btnRef}
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        aria-label={`Project actions for ${projectName}`}
        aria-haspopup="menu"
        aria-expanded={open}
        title={`Actions for ${projectName}`}
        className={cn(
          'p-1 rounded hover:bg-surface-raised text-text-muted hover:text-text transition-all relative z-20 pointer-events-auto',
          'focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary',
          !(alwaysVisible || isLocked || open) &&
            'opacity-0 group-hover:opacity-100 focus-visible:opacity-100',
        )}
      >
        <MoreHorizontal className="w-3.5 h-3.5" aria-hidden="true" />
      </button>

      {open &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            ref={menuRef}
            role="menu"
            aria-label={`Actions for ${projectName}`}
            style={{ top: coords.top, left: coords.left }}
            className="fixed z-[90] min-w-[168px] rounded-lg border border-border bg-surface p-1 shadow-lg text-xs"
            onClick={(e) => e.stopPropagation()}
          >
            {isLocked && onUnarchive && (
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setOpen(false);
                  onUnarchive();
                }}
                className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-text hover:bg-surface-raised transition-colors"
              >
                <ArchiveRestore className="w-3.5 h-3.5 text-primary" aria-hidden="true" />
                Unarchive project
              </button>
            )}
            {!isLocked && onArchive && (
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setOpen(false);
                  onArchive();
                }}
                className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-text hover:bg-surface-raised transition-colors"
              >
                <Archive className="w-3.5 h-3.5 text-text-muted" aria-hidden="true" />
                Archive project
              </button>
            )}
            {onDelete && (
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setOpen(false);
                  onDelete();
                }}
                className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-error hover:bg-error/10 transition-colors"
              >
                <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                Remove project
              </button>
            )}
          </div>,
          document.body,
        )}
    </>
  );
}
