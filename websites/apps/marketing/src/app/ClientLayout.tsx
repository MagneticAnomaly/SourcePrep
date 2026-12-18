"use client";

import type { ReactNode } from 'react';
import { usePathname } from 'next/navigation';
import { SiteHeader, SiteFooter, buildSiteHeaderConfig, buildFooterSections } from '@prep/ui';
import { GITHUB_REPO_URL } from '@/lib/links';
import { DevToolbar } from './DevToolbar';

const isDev = process.env.NODE_ENV !== 'production';

// Dev mode: point to local dev servers instead of production domains
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';
const SUPPORT_URL = isDev ? 'http://localhost:3002' : 'https://support.sourceprep.io';

// Same-site relative links (home: '') so footer nav works in dev and prod.
const footerSections = buildFooterSections({ home: '', docs: DOCS_URL, support: SUPPORT_URL });

export function ClientLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const headerProps = buildSiteHeaderConfig({
    site: 'marketing',
    pathname: pathname ?? undefined,
    urls: { home: '', docs: DOCS_URL },
    logoSrc: '/sourceprep-logo.png',
  });

  return (
    <>
      <SiteHeader {...headerProps} />
      <main className="flex-1">
        {children}
      </main>
      <SiteFooter
        productName="SourcePrep"
        logo={<img src="/sourceprep-logo.png" alt="SourcePrep" style={{ width: '2.5rem', height: '2.5rem' }} className="rounded" />}
        sections={footerSections}
        socials={{
          twitter: 'https://x.com/SourcePrep',
          github: GITHUB_REPO_URL,
          email: 'hello@sourceprep.io',
        }}
        copyright="© 2026 Magnetic Anomaly LLC."
      />
      <DevToolbar />
    </>
  );
}
