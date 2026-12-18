import type { ReactNode } from 'react';
import { constructMetadata } from '../metadata-helper';

export const metadata = constructMetadata({
  title: 'SubQ Savant 4M Showcase',
  description:
    "SourcePrep indexes a codebase once using SubQ Savant's 4M window, then serves architecture maps, impact checks, and audit findings to Claude, Cursor, and Codex over MCP.",
  path: '/contextmax',
  ogImage: '/images/og-contextmax.png',
  ogAlt:
    'SourcePrep x SubQ Savant share card comparing the 4M peak audit request (2.34M tok) against the 1M frontier ceiling and Savant 4M window',
});

export default function ContextmaxLayout({ children }: { children: ReactNode }) {
  return children;
}
