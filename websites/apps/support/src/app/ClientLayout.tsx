"use client";

import type { ReactNode } from 'react';
import { SiteHeader, SiteFooter, buildFooterSections } from '@prep/ui';

const isDev = process.env.NODE_ENV !== 'production';

const MARKETING_URL = isDev ? 'http://localhost:3000' : 'https://sourceprep.io';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

// Canonical nav order across all sites: Home · Docs · Pricing · Download · FAQ.
// See docs/MARKETING_NAV_CANONICAL.md.
const navLinks = [
  { label: 'Home', href: MARKETING_URL },
  { label: 'Docs', href: DOCS_URL },
  { label: 'Pricing', href: `${MARKETING_URL}/pricing` },
  { label: 'Download', href: `${MARKETING_URL}/download` },
  { label: 'FAQ', href: `${MARKETING_URL}/faq` },
];

const footerSections = buildFooterSections({
  home: MARKETING_URL,
  docs: DOCS_URL,
  support: `${MARKETING_URL}/support`,
});

export function ClientLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-col min-h-screen bg-background text-text">
      <SiteHeader
        productName="SourcePrep Support"
        logo={<img src="/prep-logo.png" alt="SourcePrep" className="w-6 h-6 rounded" />}
        links={navLinks}
        searchPlaceholder="Search help..."
        onSearch={(query: string) => {
          window.location.href = `${DOCS_URL}/search?q=${encodeURIComponent(query)}`;
        }}
        className="sticky top-0 z-50 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60"
      />
      <main className="flex-1">
        {children}
      </main>
      <SiteFooter
        productName="SourcePrep"
        homeUrl={MARKETING_URL}
        logo={<img src="/prep-logo.png" alt="SourcePrep" style={{ width: '2.5rem', height: '2.5rem' }} className="rounded" />}
        sections={footerSections}
        copyright="© 2026 Magnetic Anomaly LLC."
        socials={{
          twitter: 'https://x.com/SourcePrep',
          github: 'https://github.com/MagneticAnomaly/SourcePrep',
          email: 'support@sourceprep.io',
        }}
        className="border-t mt-auto"
      />
    </div>
  );
}
