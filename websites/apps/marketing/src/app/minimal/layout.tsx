import type { Metadata } from 'next';
import type { ReactNode } from 'react';

// A review copy of the homepage: kept out of search indexes and out of
// sitemap.ts, and canonical to `/`, so a deploy made during review cannot
// publish two competing homepages.
export const metadata: Metadata = {
  alternates: { canonical: '/' },
  robots: { index: false, follow: false },
};

export default function MinimalLayout({ children }: { children: ReactNode }) {
  return children;
}
