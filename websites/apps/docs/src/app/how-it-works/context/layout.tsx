import type { Metadata } from 'next';
import type { ReactNode } from 'react';

export const metadata: Metadata = {
  title: 'Context Assembly — SourcePrep Docs',
  description:
    'How SourcePrep retrieves, scores, budgets, compresses, and formats code context for AI coding agents.',
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
