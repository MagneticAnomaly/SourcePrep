import type { Metadata } from 'next';
import type { ReactNode } from 'react';

export const metadata: Metadata = {
  title: 'Built-in Embeddings — SourcePrep Docs',
  description:
    'How SourcePrep runs built-in ONNX embeddings locally and integrates optional Ollama embedding models.',
};

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
