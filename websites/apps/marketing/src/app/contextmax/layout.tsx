import type { ReactNode } from 'react';
import { constructMetadata } from '../metadata-helper';

export const metadata = constructMetadata({
  title: 'SubQ Savant 4M Showcase',
  description:
    "Compile 3.5M tokens of codebase once in SubQ Savant's 4M sparse-attention window, then query a persistent epistemic graph locally over MCP.",
  path: '/contextmax',
  ogImage: '/images/og-contextmax.png',
  ogAlt: 'SourcePrep x SubQ Savant 4M context fracture beam comparison',
});

export default function ContextmaxLayout({ children }: { children: ReactNode }) {
  return children;
}
