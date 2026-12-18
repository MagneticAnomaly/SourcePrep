import type { ReactNode } from 'react';
import { constructMetadata } from '../metadata-helper';

export const metadata = constructMetadata({
  title: 'SubQ Savant 4M Showcase',
  description:
    "SourcePrep indexes a codebase once using SubQ Savant's 4M window, then serves architecture maps, impact checks, and audit findings to Claude, Cursor, and Codex over MCP.",
  path: '/contextmax',
  ogImage: '/images/og-contextmax.png',
  ogAlt:
    'SourcePrep x SubQ Savant share card comparing the 4M build and 128K-capped build on 1,076 files',
});

export default function ContextmaxLayout({ children }: { children: ReactNode }) {
  return children;
}
