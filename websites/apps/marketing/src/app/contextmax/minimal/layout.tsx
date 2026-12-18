import type { Metadata } from 'next';
import type { ReactNode } from 'react';

// A review copy of /contextmax: kept out of search indexes and out of
// sitemap.ts, and canonical to the full page, so a deploy made during review
// cannot publish two competing showcase pages. The title, description and
// share card come from the /contextmax layout above this one.
export const metadata: Metadata = {
  alternates: { canonical: '/contextmax' },
  robots: { index: false, follow: false },
};

export default function ContextmaxMinimalLayout({ children }: { children: ReactNode }) {
  return children;
}
