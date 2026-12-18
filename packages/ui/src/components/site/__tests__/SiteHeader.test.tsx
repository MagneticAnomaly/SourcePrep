import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { render, screen, within, fireEvent, cleanup } from '@testing-library/react';
import { SiteHeader, buildSiteHeaderConfig, type PrepSiteId } from '../SiteHeader';
import { DocsLayout } from '../../docs/DocsLayout';
import type { DocNode } from '../../docs/DocsSidebarNav';

const TEST_URLS = {
  home: 'https://sourceprep.io',
  docs: 'https://docs.sourceprep.io',
};

const SAMPLE_SIDEBAR: DocNode[] = [
  {
    title: 'Getting Started',
    href: '/getting-started',
    children: [{ title: 'Installation', href: '/getting-started/installation' }],
  },
  {
    title: 'How It Works',
    href: '',
    children: [{ title: 'Code Graph', href: '/how-it-works/code-graph' }],
  },
];

beforeEach(() => {
  if (!window.matchMedia) {
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: (query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: () => {},
        removeListener: () => {},
        addEventListener: () => {},
        removeEventListener: () => {},
        dispatchEvent: () => false,
      }),
    });
  }
});

afterEach(() => {
  cleanup();
});

describe('buildSiteHeaderConfig canonical parity', () => {
  const sites: PrepSiteId[] = ['marketing', 'docs', 'payments', 'support'];

  it('keeps the exact same primary nav items and order across all four sites', () => {
    for (const site of sites) {
      const config = buildSiteHeaderConfig({
        site,
        pathname: '/',
        urls: {
          home: site === 'marketing' ? '' : TEST_URLS.home,
          docs: site === 'docs' ? '' : TEST_URLS.docs,
        },
      });
      expect(config.links.map((l) => l.label)).toEqual(['Docs', 'Pricing', 'FAQ']);
      expect(config.showSearch).toBe(site === 'docs');
    }
  });

  it('renders docs search solely on docs pages and omits it everywhere else (desktop and mobile)', () => {
    for (const site of ['marketing', 'payments', 'support'] as const) {
      const props = buildSiteHeaderConfig({
        site,
        pathname: '/',
        urls: {
          home: site === 'marketing' ? '' : TEST_URLS.home,
          docs: TEST_URLS.docs,
        },
      });
      const { unmount } = render(<SiteHeader {...props} />);
      expect(screen.queryByRole('search')).toBeNull();
      expect(screen.queryByPlaceholderText('Search docs...')).toBeNull();

      // Open mobile menu and verify search is omitted there as well
      fireEvent.click(screen.getByRole('button', { name: 'Open menu' }));
      expect(screen.queryByRole('search')).toBeNull();
      expect(screen.queryByPlaceholderText('Search docs...')).toBeNull();
      unmount();
    }

    const docsProps = buildSiteHeaderConfig({
      site: 'docs',
      pathname: '/getting-started',
      urls: { home: TEST_URLS.home, docs: '' },
    });
    render(<SiteHeader {...docsProps} />);
    expect(screen.getByRole('search')).toBeTruthy();
    expect(screen.getByPlaceholderText('Search docs...')).toBeTruthy();
  });

  it('always routes the main SourcePrep brand lockup home and renders a subsite crumb on sub-sites', () => {
    const marketing = buildSiteHeaderConfig({
      site: 'marketing',
      pathname: '/pricing',
      urls: { home: '', docs: TEST_URLS.docs },
    });
    expect(marketing.homeUrl).toBe('/');
    expect(marketing.subsite).toBeUndefined();

    const docs = buildSiteHeaderConfig({
      site: 'docs',
      pathname: '/guides/models',
      urls: { home: TEST_URLS.home, docs: '' },
    });
    expect(docs.homeUrl).toBe(TEST_URLS.home);
    expect(docs.subsite).toEqual({ label: 'Docs', href: '/' });

    const payments = buildSiteHeaderConfig({
      site: 'payments',
      pathname: '/',
      urls: TEST_URLS,
    });
    expect(payments.homeUrl).toBe(TEST_URLS.home);
    expect(payments.subsite).toEqual({ label: 'Payments', href: '/' });

    const support = buildSiteHeaderConfig({
      site: 'support',
      pathname: '/',
      urls: TEST_URLS,
    });
    expect(support.homeUrl).toBe(TEST_URLS.home);
    expect(support.subsite).toEqual({ label: 'Support', href: '/' });

    // Verify rendered subsite wordmark uses matching brand typography (no slash or pill border)
    const { container } = render(<SiteHeader {...docs} />);
    const brandHomeLink = screen.getByRole('link', { name: /SourcePrep/ });
    const subsiteLinks = screen.getAllByRole('link', { name: 'Docs' });
    const brandSubsiteLink = subsiteLinks.find((el) => !el.closest('nav'));
    expect(brandHomeLink.getAttribute('href')).toBe(TEST_URLS.home);
    expect(brandSubsiteLink?.getAttribute('href')).toBe('/');
    expect(brandSubsiteLink?.className).not.toContain('border');
    expect(brandSubsiteLink?.className).not.toContain('bg-surface-raised');
    expect(container.querySelector('header')?.textContent).not.toContain('/');
  });

  it('marks active route with aria-current on marketing and docs', () => {
    const pricingProps = buildSiteHeaderConfig({
      site: 'marketing',
      pathname: '/pricing',
      urls: { home: '', docs: TEST_URLS.docs },
    });
    const { unmount } = render(<SiteHeader {...pricingProps} />);
    const nav = screen.getByRole('navigation', { name: 'Primary' });
    expect(within(nav).getByRole('link', { name: 'Pricing' }).getAttribute('aria-current')).toBe('page');
    expect(within(nav).getByRole('link', { name: 'Docs' }).getAttribute('aria-current')).toBeNull();
    expect(within(nav).getByRole('link', { name: 'FAQ' }).getAttribute('aria-current')).toBeNull();
    unmount();

    const docsNestedProps = buildSiteHeaderConfig({
      site: 'docs',
      pathname: '/how-it-works/code-graph',
      urls: { home: TEST_URLS.home, docs: '' },
    });
    render(<SiteHeader {...docsNestedProps} />);
    const docsNav = screen.getByRole('navigation', { name: 'Primary' });
    expect(within(docsNav).getByRole('link', { name: 'Docs' }).getAttribute('aria-current')).toBe('true');
  });

  it('de-duplicates Download vs Get Started and omits the promotional CTA only on payments', () => {
    for (const site of ['marketing', 'docs', 'support'] as const) {
      const props = buildSiteHeaderConfig({
        site,
        pathname: site === 'marketing' ? '/download' : '/',
        urls: {
          home: site === 'marketing' ? '' : TEST_URLS.home,
          docs: site === 'docs' ? '' : TEST_URLS.docs,
        },
      });
      const { unmount } = render(<SiteHeader {...props} />);
      const cta = screen.getByRole('link', { name: 'Get Started' });
      expect(cta.getAttribute('href')).toBe(
        site === 'marketing' ? '/download' : `${TEST_URLS.home}/download`,
      );
      if (site === 'marketing') {
        expect(cta.getAttribute('aria-current')).toBe('page');
      }
      expect(screen.queryByRole('link', { name: 'Download' })).toBeNull();
      unmount();
    }

    const paymentsProps = buildSiteHeaderConfig({
      site: 'payments',
      pathname: '/',
      urls: TEST_URLS,
    });
    render(<SiteHeader {...paymentsProps} />);
    expect(screen.queryByRole('link', { name: 'Get Started' })).toBeNull();
  });
});

describe('DocsLayout fullWidth parity (/how-it-works/*)', () => {
  it('preserves MobileDocsDrawer and active tree item even when fullWidth omits the desktop sidebar', () => {
    const headerProps = buildSiteHeaderConfig({
      site: 'docs',
      pathname: '/how-it-works/code-graph',
      urls: { home: TEST_URLS.home, docs: '' },
    });

    render(
      <DocsLayout
        headerProps={headerProps}
        footerProps={{ productName: 'SourcePrep', homeUrl: TEST_URLS.home }}
        sidebarItems={SAMPLE_SIDEBAR}
        currentPath="/how-it-works/code-graph"
        fullWidth
      >
        <div data-testid="concept-shell">Concept body</div>
      </DocsLayout>,
    );

    expect(screen.getByTestId('concept-shell')).toBeTruthy();
    // Desktop sidebar is omitted in fullWidth mode
    expect(screen.queryByRole('navigation', { name: 'Sidebar' })).toBeNull();

    // Tapping the mobile hamburger still opens the full Documentation drawer
    fireEvent.click(screen.getByRole('button', { name: 'Open menu' }));
    const drawer = screen.getByRole('dialog', { name: 'Documentation navigation' });
    expect(within(drawer).getByRole('link', { name: 'Code Graph' })).toBeTruthy();
    expect(within(drawer).getByRole('link', { name: 'Home' }).getAttribute('href')).toBe(TEST_URLS.home);
    expect(within(drawer).getByRole('link', { name: 'Get Started' }).getAttribute('href')).toBe(
      `${TEST_URLS.home}/download`,
    );
  });
});
