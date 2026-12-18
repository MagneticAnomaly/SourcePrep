import type { ReactNode } from 'react';
import { constructMetadata } from '../metadata-helper';

export const metadata = constructMetadata({
  title: 'SubQ Savant 4M Showcase',
  description:
    "SourcePrep spends SubQ Savant's 4M window at build time. It reads a codebase through subq-savant-1.4 and compiles an atlas, design concepts and an audit that any coding agent queries locally over MCP.",
  path: '/contextmax',
  ogImage: '/images/og-contextmax.png',
  ogAlt:
    "SourcePrep x SubQ Savant share card comparing the largest request of one build at Savant's full 4M window and with the window capped at 128K",
});

export default function ContextmaxLayout({ children }: { children: ReactNode }) {
  return children;
}
