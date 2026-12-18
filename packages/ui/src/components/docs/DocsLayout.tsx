import { useMemo, type ReactNode } from 'react';
import { cn } from '../../lib/utils';
import { DocsSidebarNav, type DocNode } from './DocsSidebarNav';
import { TableOfContents, type TocItem } from './TableOfContents';
import { SiteHeader, type SiteHeaderProps } from '../site/SiteHeader';
import { SiteFooter, type SiteFooterProps } from '../site/SiteFooter';
import { MobileDocsDrawer } from './MobileDocsDrawer';

export interface DocsLayoutProps {
  headerProps: SiteHeaderProps;
  footerProps: SiteFooterProps;
  sidebarItems: DocNode[];
  tocItems?: TocItem[];
  /** Current pathname from the consumer (e.g. Next.js `usePathname()`). Used to mark active sidebar items. */
  currentPath?: string;
  /**
   * When true, omits the desktop left sidebar, inline TOC, and prose wrapper so
   * full-width pages (such as `/how-it-works/*` concept pages) render their own
   * layout while keeping the identical `SiteHeader`, `mobileBreakpoint="lg"`,
   * and `MobileDocsDrawer` navigation tree on mobile/tablet.
   */
  fullWidth?: boolean;
  children: ReactNode;
  className?: string;
}

// Walks one level into children — DocNode trees in this codebase are
// section + leaf and never grandchildren. If a third level is ever added,
// extend this helper to recurse.
function withActive(items: DocNode[], currentPath?: string): DocNode[] {
  if (!currentPath) return items;
  return items.map((section) => ({
    ...section,
    active: !!section.href && section.href === currentPath,
    children: section.children?.map((child) => ({
      ...child,
      active: child.href === currentPath,
    })),
  }));
}

export function DocsLayout({
  headerProps,
  footerProps,
  sidebarItems,
  tocItems,
  currentPath,
  fullWidth = false,
  children,
  className,
}: DocsLayoutProps) {
  const flagged = useMemo(() => withActive(sidebarItems, currentPath), [sidebarItems, currentPath]);

  const handleDrawerSearch =
    headerProps.onSearch ??
    ((query: string) => {
      const base = (headerProps.docsUrl ?? '').replace(/\/$/, '');
      window.location.href = `${base}/search?q=${encodeURIComponent(query)}`;
    });

  return (
    <div className={cn('flex flex-col min-h-screen bg-background text-text', className)}>
      <SiteHeader
        {...headerProps}
        showSearch={headerProps.showSearch ?? true}
        mobileBreakpoint="lg"
        mobileMenuContent={(close) => (
          <MobileDocsDrawer
            items={flagged}
            siteLinks={headerProps.links}
            homeUrl={headerProps.homeUrl}
            actions={headerProps.actions}
            onSearch={handleDrawerSearch}
            onClose={close}
            searchPlaceholder={headerProps.searchPlaceholder}
          />
        )}
      />

      {fullWidth ? (
        <main className="flex-1">{children}</main>
      ) : (
        <div className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col lg:flex-row lg:gap-10">
            {/* Sidebar Navigation - Sticky on Desktop */}
            <aside className="hidden lg:block w-64 shrink-0 py-10 sticky top-14 h-[calc(100vh-3.5rem)] overflow-y-auto border-r border-border pr-6">
              <DocsSidebarNav items={flagged} />
            </aside>

            {/* Main Content Area */}
            <main className="flex-1 py-10 min-w-0">
              {tocItems && tocItems.length > 0 && (
                <details className="xl:hidden mb-6 rounded-md border border-border bg-surface-raised">
                  <summary className="cursor-pointer select-none px-4 py-2 text-sm font-medium text-text-muted hover:text-text">
                    On this page
                  </summary>
                  <ul className="px-4 pb-3 pt-1 space-y-1.5 text-sm">
                    {tocItems.map((item, idx) => (
                      <li key={idx} style={{ paddingLeft: `${(item.level - 1) * 12}px` }}>
                        <a
                          href={item.href}
                          className={cn(
                            'block transition-colors',
                            item.active ? 'text-primary font-medium' : 'text-text-muted hover:text-text'
                          )}
                        >
                          {item.title}
                        </a>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
              <article className="prose prose-slate dark:prose-invert max-w-none">
                {children}
              </article>
            </main>

            {/* Table of Contents - Right Rail */}
            {tocItems && tocItems.length > 0 && (
              <aside className="hidden xl:block w-64 shrink-0 py-10 sticky top-14 h-[calc(100vh-3.5rem)] overflow-y-auto pl-6">
                <TableOfContents items={tocItems} />
              </aside>
            )}
          </div>
        </div>
      )}

      <SiteFooter {...footerProps} className="border-t mt-auto" />
    </div>
  );
}
