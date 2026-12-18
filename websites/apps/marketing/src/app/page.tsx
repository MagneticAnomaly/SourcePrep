"use client";

import { HomeShell } from '@/components/broadsheet/HomeShell';
import { MinimalBroadsheet } from '@/components/broadsheet/minimal/MinimalBroadsheet';

/**
 * The homepage: the hero, then four short chapters.
 *
 * The longer page this replaced on 2026-12-18 is kept as legacy in
 * `YaleBroadsheet.tsx` with its copy in `broadsheetContent.ts`. No route
 * renders it, so it is not part of a build or a deploy.
 */
export default function Page() {
  return (
    <HomeShell>
      <MinimalBroadsheet />
    </HomeShell>
  );
}
