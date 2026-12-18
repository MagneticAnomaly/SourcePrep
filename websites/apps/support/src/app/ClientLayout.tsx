"use client";

import type { ReactNode } from 'react';
import { usePathname } from 'next/navigation';
import { SiteHeader, SiteFooter, buildSiteHeaderConfig, buildFooterSections } from '@prep/ui';

const isDev = process.env.NODE_ENV !== 'production';

const MARKETING_URL = isDev ? 'http://localhost:3000' : 'https://sourceprep.io';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

const footerSections = buildFooterSections({
  home: MARKETING_URL,
  docs: DOCS_URL,
  support: `${MARKETING_URL}/support`,
});

export function ClientLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const headerProps = buildSiteHeaderConfig({
    site: 'support',
    pathname: pathname ?? undefined,
    urls: { home: MARKETING_URL, docs: DOCS_URL },
    logoSrc: '/prep-logo.png',
  });

  return (
    <div className="flex flex-col min-h-screen bg-background text-text">
      <SiteHeader {...headerProps} />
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
