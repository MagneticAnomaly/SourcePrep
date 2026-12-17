import type { Metadata } from 'next';
import type { ReactNode } from 'react';

export const metadata: Metadata = {
  title: 'Code Graph — SourcePrep Docs',
  description:
    'How SourcePrep builds a structural graph of definitions, references, and imports with its Rust Tree-sitter engine.',
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
