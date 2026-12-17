import type { Metadata } from 'next';
import type { ReactNode } from 'react';

export const metadata: Metadata = {
  title: 'Graph Enrichment — SourcePrep Docs',
  description:
    'How the 15-stage Sync, Enrich, and Finalize pipeline turns raw syntax into a living codebase knowledge graph.',
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
