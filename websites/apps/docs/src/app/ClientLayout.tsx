"use client";

import type { ReactNode } from 'react';
import { usePathname } from 'next/navigation';
import { DocsLayout, buildSiteHeaderConfig, buildFooterSections } from '@prep/ui';
import { docsSidebar } from '../config/docs';

const isDev = process.env.NODE_ENV !== 'production';

const HOME_URL = isDev ? 'http://localhost:3000' : 'https://sourceprep.io';
const SUPPORT_URL = `${HOME_URL}/support`;

// Docs is same-site for Documentation ('/'), cross-site (HOME_URL) for the rest.
const footerSections = buildFooterSections({ home: HOME_URL, docs: '/', support: SUPPORT_URL });

const footerProps = {
  productName: 'SourcePrep',
  homeUrl: HOME_URL,
  logo: <img src="/prep-logo.png" alt="SourcePrep" style={{ width: '2.5rem', height: '2.5rem' }} className="rounded" />,
  sections: footerSections,
  socials: {
    twitter: 'https://x.com/SourcePrep',
    github: 'https://github.com/MagneticAnomaly/SourcePrep',
    email: 'hello@sourceprep.io',
  },
  copyright: '© 2026 Magnetic Anomaly LLC.',
};

export function ClientLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  // How-It-Works pages are designed full-width with their own internal section nav
  // (see components/ConceptPageShell), omitting the desktop left sidebar while
  // keeping the identical SiteHeader + MobileDocsDrawer on tablet and mobile.
  const useFullWidth = pathname?.startsWith('/how-it-works/') ?? false;
  const headerProps = buildSiteHeaderConfig({
    site: 'docs',
    pathname: pathname ?? undefined,
    urls: { home: HOME_URL, docs: '' },
    logoSrc: '/prep-logo.png',
  });

  return (
    <DocsLayout
      headerProps={headerProps}
      footerProps={footerProps}
      sidebarItems={docsSidebar}
      currentPath={pathname ?? undefined}
      fullWidth={useFullWidth}
    >
      {children}
    </DocsLayout>
  );
}
