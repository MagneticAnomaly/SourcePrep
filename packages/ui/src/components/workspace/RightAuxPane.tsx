import { useEffect, useRef, type ReactNode, type KeyboardEvent } from 'react';
import { X, Activity, Terminal, Cpu, FileSearch, Plug } from 'lucide-react';
import { cn } from '../../lib/utils';
import type { RightAuxTab } from './types';

export interface RightAuxTabDef {
  id: RightAuxTab;
  label: string;
  badge?: number;
}

export interface RightAuxPaneProps {
  open: boolean;
  activeTab: RightAuxTab;
  onTabChange: (tab: RightAuxTab) => void;
  onClose: () => void;
  /** Optional custom tab list; defaults to Pipeline, Logs, AI & Budget, Inspector, Connect. */
  tabs?: RightAuxTabDef[];
  /** True when viewport is below 960px (renders as fixed overlay with backdrop for WCAG 1.4.10). */
  overlay?: boolean;
  /** Optional title override for the current context. */
  title?: string;
  children: ReactNode;
  className?: string;
}

const DEFAULT_TABS: RightAuxTabDef[] = [
  { id: 'pipeline', label: 'Pipeline' },
  { id: 'logs', label: 'Process Logs' },
  { id: 'ai', label: 'AI Gateway' },
  { id: 'inspector', label: 'Inspector' },
  { id: 'connect', label: 'MCP Setup' },
];

const TAB_ICONS: Record<RightAuxTab, ReactNode> = {
  pipeline: <Activity className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />,
  logs: <Terminal className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />,
  ai: <Cpu className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />,
  inspector: <FileSearch className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />,
  connect: <Plug className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />,
};

/**
 * RightAuxPane
 *
 * Contextual Antigravity-style right auxiliary inspector pane:
 * - >= 960px: 380px flex-push column beside the primary stage.
 * - < 960px (including 200% WCAG zoom): fixed right-edge slide-over overlay
 *   with backdrop so the main stage is never crushed.
 * - Escape closes the pane while yielding to true modal dialogs
 *   (`[role="dialog"][aria-modal="true"],[role="alertdialog"]`).
 */
export function RightAuxPane({
  open,
  activeTab,
  onTabChange,
  onClose,
  tabs = DEFAULT_TABS,
  overlay = false,
  title,
  children,
  className,
}: RightAuxPaneProps) {
  const onCloseRef = useRef(onClose);
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const closeBtnRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (e.defaultPrevented) return;
      if (document.querySelector('[role="dialog"][aria-modal="true"],[role="alertdialog"],[role="menu"]')) {
        return;
      }
      e.stopImmediatePropagation();
      onCloseRef.current();
    };
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [open]);

  if (!open) return null;

  const handleTabKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const idx = tabs.findIndex((t) => t.id === activeTab);
    if (idx < 0) return;
    let next = idx;
    if (e.key === 'ArrowRight') next = (idx + 1) % tabs.length;
    else if (e.key === 'ArrowLeft') next = (idx - 1 + tabs.length) % tabs.length;
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = tabs.length - 1;
    else return;
    e.preventDefault();
    onTabChange(tabs[next].id);
    tabRefs.current[next]?.focus();
  };

  const activeLabel = title ?? tabs.find((t) => t.id === activeTab)?.label ?? 'Inspector';

  const paneContent = (
    <aside
      data-testid="right-aux-pane"
      role={overlay ? 'dialog' : 'complementary'}
      aria-modal={overlay ? true : undefined}
      aria-label={`Auxiliary inspector: ${activeLabel}`}
      className={cn(
        'flex flex-col bg-background border-l border-border min-h-0 h-full',
        overlay
          ? 'fixed inset-y-0 right-0 z-[50] w-full max-w-[380px] shadow-xl'
          : 'w-[380px] shrink-0',
        className,
      )}
    >
      {/* Pane header */}
      <div className="flex items-center justify-between gap-2 px-4 h-[52px] border-b border-border shrink-0">
        <h2 className="text-sm font-semibold text-text truncate">{activeLabel}</h2>
        <button
          ref={closeBtnRef}
          type="button"
          onClick={onClose}
          aria-label="Close inspector pane"
          title="Close (Esc)"
          className="p-1.5 rounded-md text-text-muted hover:text-text hover:bg-surface-raised transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <X className="w-4 h-4" aria-hidden="true" />
        </button>
      </div>

      {/* Accessible single-row tablist */}
      <div
        role="tablist"
        aria-label="Inspector sections"
        onKeyDown={handleTabKeyDown}
        className="flex items-center gap-0.5 px-2 border-b border-border overflow-x-auto shrink-0 bg-background"
      >
        {tabs.map((tab, i) => {
          const selected = tab.id === activeTab;
          return (
            <button
              key={tab.id}
              ref={(el) => {
                tabRefs.current[i] = el;
              }}
              type="button"
              role="tab"
              id={`aux-tab-${tab.id}`}
              aria-selected={selected}
              tabIndex={selected ? 0 : -1}
              onClick={() => onTabChange(tab.id)}
              className={cn(
                'relative flex items-center gap-1.5 px-2.5 py-2.5 text-xs font-medium whitespace-nowrap transition-colors shrink-0',
                'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary',
                selected
                  ? 'text-primary after:content-[""] after:absolute after:inset-x-1 after:bottom-0 after:border-b-2 after:border-primary'
                  : 'text-text-muted hover:text-text',
              )}
            >
              {TAB_ICONS[tab.id]}
              <span>{tab.label}</span>
              {tab.badge != null && tab.badge > 0 && (
                <span className="inline-flex items-center justify-center min-w-[18px] h-[18px] px-1 rounded-full bg-error/15 text-error text-xs font-semibold tabular-nums">
                  {tab.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Panel body */}
      <div
        role="tabpanel"
        aria-labelledby={`aux-tab-${activeTab}`}
        className="flex-1 min-h-0 overflow-y-auto p-4 bg-surface"
      >
        {children}
      </div>
    </aside>
  );

  if (overlay) {
    return (
      <>
        <div
          data-testid="right-aux-backdrop"
          className="fixed inset-0 z-[45] bg-black/40"
          onClick={onClose}
          aria-hidden="true"
        />
        {paneContent}
      </>
    );
  }

  return paneContent;
}
