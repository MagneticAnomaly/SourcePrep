import type { Metadata } from 'next';
import type { ReactNode } from 'react';

export const metadata: Metadata = {
  title: 'Context Compression — SourcePrep Docs',
  description:
    'How structural Level-of-Detail (LOD) compression adapts code fidelity to your AI tool context window without an ML model.',
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
