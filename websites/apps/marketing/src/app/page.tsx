"use client";

import { HomeShell } from '@/components/broadsheet/HomeShell';
import { YaleBroadsheet } from '@/components/broadsheet/YaleBroadsheet';

export default function Page() {
  return (
    <HomeShell>
      <YaleBroadsheet />
    </HomeShell>
  );
}
