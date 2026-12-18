"use client";

import { Badge } from '@tremor/react';
import { Box, Menu, Search, X } from 'lucide-react';
import { useState, useEffect, useId, useRef, type ReactNode } from 'react';
import { Button } from '../primitives/Button';

export interface NavLink {
  label: string;
  href: string;
  active?: boolean;
  /** ARIA current token when active. Defaults to 'page'; pass 'true' for section/site-level matches. */
  ariaCurrent?: 'page' | 'true';
}

export interface SiteHeaderSubsite {
  label: string;
  href: string;
}

export interface SiteHeaderProps {
  productName?: string;
  /** Destination for the primary brand lockup (`[Logo] SourcePrep`). Defaults to '/'. */
  homeUrl?: string;
  /** Optional sub-site crumb rendered beside the brand lockup (e.g. `/ Docs`, `/ Support`, `/ Payments`). */
  subsite?: SiteHeaderSubsite;
  productBadge?: string;
  logo?: ReactNode;
  links: NavLink[];
  actions?: ReactNode;
  /** Whether to render the documentation search input. Defaults to false (enabled on `docs` pages). */
  showSearch?: boolean;
  searchPlaceholder?: string;
  docsUrl?: string;
  onSearch?: (query: string) => void;
  className?: string;
  /**
   * Optional content to render in place of the default mobile menu when
   * the hamburger is open. Replaces both the chrome and the content — the
   * provided node is responsible for its own positioning, scrim, and
   * animation. SiteHeader continues to own the toggle button, open/close
   * state, body-scroll-lock, and Esc-to-close.
   *
   * Pass a function `(close) => ReactNode` to receive a programmatic
   * close handler (used by the docs drawer to auto-close on link tap).
   */
  mobileMenuContent?: ReactNode | ((close: () => void) => ReactNode);
  /**
   * Breakpoint at which the mobile hamburger gives way to the inline
   * desktop nav. Defaults to 'md' (768px). Pass 'lg' (1024px) when the
   * consumer needs the hamburger visible at tablet widths (e.g. docs
   * pages where the desktop sidebar is hidden until 1024px).
   */
  mobileBreakpoint?: 'md' | 'lg';
}

export type PrepSiteId = 'marketing' | 'docs' | 'payments' | 'support';

export interface BuildSiteHeaderOptions {
  /** Which public site is rendering the header. */
  site: PrepSiteId;
  /** Current pathname (e.g. from Next.js `usePathname()`), used for active-link highlighting. */
  pathname?: string;
  /**
   * Environment-aware base URLs.
   * Pass `home: ''` on `marketing` so same-site links remain relative (`/pricing`, `/faq`, `/download`),
   * and `docs: ''` on `docs` so the `Docs` link and search target remain same-site (`/` and `/search`).
   */
  urls: {
    home: string;
    docs: string;
  };
  /** Public path to the site's logo image. Defaults to `/sourceprep-logo.png` on marketing and `/prep-logo.png` elsewhere. */
  logoSrc?: string;
}

const SUBSITE_LABELS: Record<Exclude<PrepSiteId, 'marketing'>, string> = {
  docs: 'Docs',
  payments: 'Payments',
  support: 'Support',
};

function normalizePath(pathname?: string): string {
  if (!pathname) return '/';
  if (pathname === '/') return '/';
  return pathname.replace(/\/+$/, '') || '/';
}

function matchesRoute(normalizedPath: string, target: string): boolean {
  return normalizedPath === target || normalizedPath.startsWith(`${target}/`);
}

/**
 * Canonical header configuration — the single source of truth for the global
 * site header across all four public SourcePrep websites (`marketing`, `docs`,
 * `payments`, `support`). Mirrors `buildFooterSections()` in `SiteFooter.tsx`.
 *
 * See `docs/MARKETING_NAV_CANONICAL.md` for ordering rationale and governance.
 */
export function buildSiteHeaderConfig(options: BuildSiteHeaderOptions): SiteHeaderProps {
  const { site, pathname, urls } = options;
  const normalizedPath = normalizePath(pathname);

  const homeBase = urls.home.replace(/\/+$/, '');
  const docsBase = urls.docs.replace(/\/+$/, '');

  const homeHref = homeBase || '/';
  const docsHref = docsBase || '/';
  const pricingHref = `${homeBase}/pricing`;
  const faqHref = `${homeBase}/faq`;
  const downloadHref = `${homeBase}/download`;

  const logoSrc = options.logoSrc ?? (site === 'marketing' ? '/sourceprep-logo.png' : '/prep-logo.png');

  const isDocsSite = site === 'docs';
  const isMarketingSite = site === 'marketing';
  const isPricingActive = isMarketingSite && matchesRoute(normalizedPath, '/pricing');
  const isFaqActive = isMarketingSite && matchesRoute(normalizedPath, '/faq');
  const isDownloadActive = isMarketingSite && matchesRoute(normalizedPath, '/download');

  const links: NavLink[] = [
    {
      label: 'Docs',
      href: docsHref,
      active: isDocsSite,
      ariaCurrent: normalizedPath === '/' ? 'page' : 'true',
    },
    {
      label: 'Pricing',
      href: pricingHref,
      active: isPricingActive,
      ariaCurrent: 'page',
    },
    {
      label: 'FAQ',
      href: faqHref,
      active: isFaqActive,
      ariaCurrent: 'page',
    },
  ];

  const subsite: SiteHeaderSubsite | undefined =
    site === 'marketing'
      ? undefined
      : {
          label: SUBSITE_LABELS[site],
          href: '/',
        };

  // Checkout / license-recovery flows on `payments` intentionally omit the
  // promotional CTA so users mid-transaction have no competing primary action.
  const actions: ReactNode =
    site === 'payments' ? undefined : (
      <a
        href={downloadHref}
        aria-current={isDownloadActive ? 'page' : undefined}
        className={`inline-flex items-center justify-center px-4 py-2 rounded-md text-sm font-medium transition-colors shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-background ${
          isDownloadActive
            ? 'bg-primary text-background ring-2 ring-primary ring-offset-2 ring-offset-background'
            : 'bg-primary text-background hover:bg-primary-hover'
        }`}
      >
        Get Started
      </a>
    );

  return {
    productName: 'SourcePrep',
    homeUrl: homeHref,
    subsite,
    logo: (
      <img
        src={logoSrc}
        alt="SourcePrep"
        style={{ width: '3rem', height: '3rem' }}
        className="rounded"
      />
    ),
    links,
    actions,
    showSearch: isDocsSite,
    searchPlaceholder: 'Search docs...',
    docsUrl: docsBase,
  };
}

export function SiteHeader({
  productName = 'SourcePrep',
  homeUrl = '/',
  subsite,
  productBadge,
  logo = <Box className="w-5 h-5" />,
  links,
  actions,
  showSearch = false,
  searchPlaceholder = 'Search docs...',
  docsUrl = 'https://docs.sourceprep.io',
  onSearch,
  className = '',
  mobileMenuContent,
  mobileBreakpoint = 'md',
}: SiteHeaderProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const desktopSearchId = useId();
  const mobileSearchId = useId();
  const close = (restoreFocus = false) => {
    setMobileMenuOpen(false);
    if (restoreFocus) {
      requestAnimationFrame(() => menuButtonRef.current?.focus());
    }
  };

  // Body scroll lock while menu open
  useEffect(() => {
    if (mobileMenuOpen) {
      document.body.style.overflow = 'hidden';
    } else {
      document.body.style.overflow = '';
    }
    return () => {
      document.body.style.overflow = '';
    };
  }, [mobileMenuOpen]);

  // Esc to close and return focus to trigger button
  useEffect(() => {
    if (!mobileMenuOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close(true);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [mobileMenuOpen]);

  // Force-close when viewport crosses the desktop breakpoint while open
  // (prevents body-scroll-lock from sticking and orphaning the menu state)
  useEffect(() => {
    const query = mobileBreakpoint === 'lg' ? '(min-width: 1024px)' : '(min-width: 768px)';
    const mql = window.matchMedia(query);
    const onChange = (e: MediaQueryListEvent) => {
      if (e.matches) close();
    };
    mql.addEventListener('change', onChange);
    return () => mql.removeEventListener('change', onChange);
  }, [mobileBreakpoint]);

  const handleSearch = (query: string) => {
    const trimmed = query.trim();
    if (!trimmed) return;
    if (onSearch) {
      onSearch(trimmed);
    } else {
      const base = docsUrl.replace(/\/$/, '');
      window.location.href = `${base}/search?q=${encodeURIComponent(trimmed)}`;
    }
  };

  // Visibility classes derived from breakpoint
  const hamburgerClass = mobileBreakpoint === 'lg' ? 'lg:hidden' : 'md:hidden';
  const desktopNavClass = mobileBreakpoint === 'lg' ? 'hidden lg:flex' : 'hidden md:flex';
  const desktopActionsClass = mobileBreakpoint === 'lg' ? 'hidden lg:flex' : 'hidden md:flex';

  const renderedSlot =
    typeof mobileMenuContent === 'function' ? mobileMenuContent(() => close(true)) : mobileMenuContent;

  return (
    <header
      className={`sticky top-0 z-50 w-full border-b border-border bg-background/90 backdrop-blur-md supports-[backdrop-filter]:bg-background/75 ${className}`}
    >
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        {/* Left: Brand Lockup & Desktop Nav */}
        <div className="flex h-full items-center gap-8">
          <div className="flex items-center gap-2">
            <a
              href={homeUrl}
              className="flex items-center font-mono font-bold text-lg tracking-tight text-text hover:text-primary transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-sm"
            >
              <span className="text-primary">{logo}</span>
              {productName}
              {productBadge && (
                <Badge size="xs" color="blue" className="ml-1 px-1.5 py-0">
                  {productBadge}
                </Badge>
              )}
            </a>
            {subsite && (
              <>
                <span aria-hidden="true" className="font-mono text-base text-border select-none">
                  /
                </span>
                <a
                  href={subsite.href}
                  className="font-mono text-xs font-semibold tracking-tight text-text-muted hover:text-primary transition-colors px-2 py-0.5 rounded bg-surface-raised border border-border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {subsite.label}
                </a>
              </>
            )}
          </div>

          <nav aria-label="Primary" className={`${desktopNavClass} h-full items-center gap-6`}>
            {links.map((link) => (
              <a
                key={`${link.label}-${link.href}`}
                href={link.href}
                aria-current={link.active ? (link.ariaCurrent ?? 'page') : undefined}
                className={`inline-flex h-full items-center border-b-2 -mb-px text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary ${
                  link.active
                    ? 'border-primary font-semibold text-primary'
                    : 'border-transparent font-medium text-text-muted hover:text-primary hover:border-border'
                }`}
              >
                {link.label}
              </a>
            ))}
          </nav>
        </div>

        {/* Right: Search (Docs only), Actions & Mobile Toggle */}
        <div className="flex items-center gap-4">
          {showSearch && (
            <div role="search" className="hidden sm:block relative">
              <label htmlFor={desktopSearchId} className="sr-only">
                {searchPlaceholder}
              </label>
              <Search aria-hidden="true" className="absolute left-2.5 top-1/2 -translate-y-1/2 w-4 h-4 text-text-subtle" />
              <input
                id={desktopSearchId}
                type="text"
                placeholder={searchPlaceholder}
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                className="h-9 w-64 rounded-md border border-border bg-surface-raised pl-9 pr-4 text-sm text-text placeholder:text-text-subtle focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary transition-all"
                onKeyDown={(e) => e.key === 'Enter' && handleSearch(e.currentTarget.value)}
              />
            </div>
          )}

          {actions && (
            <div className={`${desktopActionsClass} items-center gap-3`}>
              {actions}
            </div>
          )}

          <Button
            ref={menuButtonRef}
            variant="ghost"
            size="icon"
            className={hamburgerClass}
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            aria-label={mobileMenuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </Button>
        </div>
      </div>

      {/* Mobile Menu */}
      {mobileMenuOpen && (
        renderedSlot !== undefined ? (
          // Custom slot — caller provides full chrome (positioning, scrim, animation)
          renderedSlot
        ) : (
          // Default: top-anchored dropdown with site links
          <div
            className={`absolute top-full left-0 w-full ${hamburgerClass} border-b border-border bg-background p-4 space-y-4 shadow-lg overflow-y-auto`}
            style={{ maxHeight: 'calc(100dvh - 3.5rem)' }}
          >
            {showSearch && (
              <div role="search" className="relative mb-4">
                <label htmlFor={mobileSearchId} className="sr-only">
                  {searchPlaceholder}
                </label>
                <Search aria-hidden="true" className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-text-subtle" />
                <input
                  id={mobileSearchId}
                  type="text"
                  placeholder={searchPlaceholder}
                  autoCorrect="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  className="h-10 w-full rounded-md border border-border bg-surface-raised pl-10 pr-4 text-sm text-text placeholder:text-text-subtle focus:border-primary focus:outline-none"
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      handleSearch(e.currentTarget.value);
                      close();
                    }
                  }}
                />
              </div>
            )}

            <nav aria-label="Primary" className="flex flex-col space-y-2">
              {homeUrl && homeUrl !== '/' && (
                <a
                  href={homeUrl}
                  onClick={() => close()}
                  className="text-base font-medium text-text-muted px-3 py-2 rounded-md hover:bg-surface-raised hover:text-primary transition-colors"
                >
                  Home
                </a>
              )}
              {links.map((link) => (
                <a
                  key={`${link.label}-${link.href}`}
                  href={link.href}
                  aria-current={link.active ? (link.ariaCurrent ?? 'page') : undefined}
                  onClick={() => close()}
                  className={`text-base px-3 py-2 rounded-md transition-colors ${
                    link.active
                      ? 'font-semibold text-primary bg-surface-raised border border-primary/30'
                      : 'font-medium text-text-muted hover:bg-surface-raised hover:text-primary'
                  }`}
                >
                  {link.label}
                </a>
              ))}
            </nav>

            {actions && (
              <div
                className="pt-4 border-t border-border flex flex-col gap-3"
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest('a')) close();
                }}
              >
                {actions}
              </div>
            )}
          </div>
        )
      )}
    </header>
  );
}
