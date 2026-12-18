"use client";

import { useEffect, useId, useRef, type ReactNode } from 'react';
import { Search } from 'lucide-react';
import { DocsSidebarNav, type DocNode } from './DocsSidebarNav';
import type { NavLink } from '../site/SiteHeader';

export interface MobileDocsDrawerProps {
  /** Sidebar tree (already flagged with active state by the consumer). */
  items: DocNode[];
  /** Site-level nav links shown in the sticky bottom strip. */
  siteLinks: NavLink[];
  /** Cross-site home URL (when non-root, adds a `Home` link to the sticky bottom strip). */
  homeUrl?: string;
  /** Optional header CTA actions rendered in the sticky bottom footer. */
  actions?: ReactNode;
  /** Optional search submit handler. Defaults to redirecting to /search. */
  onSearch?: (query: string) => void;
  /** Called when the user dismisses the drawer (scrim tap, link tap, search submit, Esc). */
  onClose: () => void;
  /** Placeholder for the search input. */
  searchPlaceholder?: string;
}

export function MobileDocsDrawer({
  items,
  siteLinks,
  homeUrl,
  actions,
  onSearch,
  onClose,
  searchPlaceholder = 'Search docs...',
}: MobileDocsDrawerProps) {
  const searchRef = useRef<HTMLInputElement>(null);
  const searchId = useId();

  // Autofocus search on open and handle Esc to close
  useEffect(() => {
    searchRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const handleSearchKey = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== 'Enter') return;
    const q = e.currentTarget.value.trim();
    if (!q) return;
    if (onSearch) {
      onSearch(q);
    } else {
      window.location.href = `/search?q=${encodeURIComponent(q)}`;
    }
    onClose();
  };

  const stripLinks: NavLink[] =
    homeUrl && homeUrl !== '/'
      ? [{ label: 'Home', href: homeUrl }, ...siteLinks]
      : siteLinks;

  return (
    <>
      {/* Scrim — click to close */}
      <div
        className="fixed inset-0 top-14 z-40 bg-black/40 backdrop-blur-sm lg:hidden"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Drawer panel */}
      <div
        className="prep-drawer-slide-in fixed top-14 left-0 z-50 flex flex-col w-[85%] max-w-[320px] h-[calc(100vh-3.5rem)] supports-[height:100dvh]:h-[calc(100dvh-3.5rem)] bg-background border-r border-border shadow-xl lg:hidden"
        role="dialog"
        aria-modal="true"
        aria-label="Documentation navigation"
      >
        {/* Search */}
        <div role="search" className="border-b border-border bg-background p-4">
          <div className="relative">
            <label htmlFor={searchId} className="sr-only">
              {searchPlaceholder}
            </label>
            <Search aria-hidden="true" className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-text-subtle" />
            <input
              id={searchId}
              ref={searchRef}
              type="text"
              placeholder={searchPlaceholder}
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              className="h-10 w-full rounded-md border border-border bg-surface-raised pl-10 pr-4 text-sm text-text placeholder:text-text-subtle focus:border-primary focus:outline-none"
              onKeyDown={handleSearchKey}
            />
          </div>
        </div>

        {/* Scrollable tree */}
        <nav aria-label="Documentation" className="flex-1 overflow-y-auto p-4">
          <DocsSidebarNav items={items} className="w-full" onLinkClick={onClose} />
        </nav>

        {/* Sticky site-link & CTA strip */}
        <div className="border-t border-border bg-surface-raised px-4 py-3 space-y-3">
          <ul className="flex items-center justify-between gap-2 text-xs text-text-muted">
            {stripLinks.map((link) => (
              <li key={`${link.label}-${link.href}`}>
                <a
                  href={link.href}
                  aria-current={link.active ? (link.ariaCurrent ?? 'page') : undefined}
                  onClick={onClose}
                  className={`transition-colors ${
                    link.active
                      ? 'font-semibold text-primary underline underline-offset-4'
                      : 'hover:text-primary'
                  }`}
                >
                  {link.label}
                </a>
              </li>
            ))}
          </ul>
          {actions && (
            <div
              className="flex flex-col"
              onClick={(e) => {
                if ((e.target as HTMLElement).closest('a')) onClose();
              }}
            >
              {actions}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
