import type { Metadata } from 'next';
import type { ReactNode } from 'react';

export const metadata: Metadata = {
  title: 'Knowledge & Indexing — SourcePrep Docs',
  description:
    'How SourcePrep indexes selected files, tracks freshness, and applies path weights locally on your machine.',
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
