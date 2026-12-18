"use client";

import { HomeShell } from '@/components/broadsheet/HomeShell';
import { MinimalBroadsheet } from '@/components/broadsheet/minimal/MinimalBroadsheet';

/**
 * Minimalist alternate of the homepage, for review beside `/`. Same header,
 * hero and footer; the chapters below the hero carry a third to a half of the
 * copy. Only one of the two pages is meant to be published.
 */
export default function MinimalPage() {
  return (
    <HomeShell>
      <MinimalBroadsheet />
    </HomeShell>
  );
}
