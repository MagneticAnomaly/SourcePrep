import type { ReactNode } from 'react';
import { cn } from '../../lib/utils';

export interface AppShellProps {
  sidebar: ReactNode;
  tabs?: ReactNode;
  children: ReactNode;
  /**
   * Rendered as a sibling of `<main>` inside the **content region** — the box
   * below the tab strip, which is `relative` for exactly this purpose.
   *
   * An overlay positioned `absolute inset-y-0 left-0` therefore spans the
   * content area only: it starts at the sidebar's right edge at any sidebar
   * width (the sidebar is user-resizable 240-480px with its width in React
   * state, so no CSS offset can track it), and it stops short of the tab strip,
   * which stays visible and clickable.
   *
   * It is a sibling of `<main>`, not a child, so it does not scroll with the
   * canvas.
   */
  overlay?: ReactNode;
  className?: string;
}

/**
 * AppShell - Main application layout container
 *
 * Provides structure for:
 * - Sidebar (project list)
 * - Project tabs (top)
 * - Main content area
 * - Overlay (optional, anchored to the content area)
 *
 * Layout: [Sidebar] | [Tabs / (Content + Overlay)]
 */
export function AppShell({
  sidebar,
  tabs,
  children,
  overlay,
  className,
}: AppShellProps) {
  return (
    <div className={cn('flex h-screen bg-background text-text overflow-hidden', className)}>
      {/* Sidebar */}
      <div className="flex-shrink-0">
        {sidebar}
      </div>

      {/* Main area */}
      <div className="flex-1 flex flex-col min-w-0 relative bg-background">
        {/* Project tabs */}
        <div className="flex-shrink-0">
          {tabs}
        </div>

        {/*
          Content region. `relative` here — not on the main area above — is the
          positioning context for `overlay`, so an `inset-y-0` overlay spans the
          content only and never occludes the tab strip.
        */}
        <div className="flex-1 flex flex-col min-h-0 relative">
          {/* Content */}
          <main className="flex-1 overflow-auto p-6 scroll-smooth">
            {children}
          </main>

          {overlay}
        </div>
      </div>
    </div>
  );
}
