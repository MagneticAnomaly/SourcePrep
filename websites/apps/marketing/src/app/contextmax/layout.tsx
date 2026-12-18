import type { ReactNode } from 'react';
import { constructMetadata } from '../metadata-helper';

export const metadata = constructMetadata({
  title: 'SubQ Savant 4M Showcase',
  description:
    "SourcePrep indexes a codebase once using SubQ Savant's 4M window, then serves architecture maps, impact checks, and audit findings to Claude, Cursor, and Codex over MCP.",
  path: '/contextmax',
  ogImage: '/images/og-contextmax.png',
  ogAlt:
    'SourcePrep x SubQ Savant share card comparing the audit request at three window settings: 3.22M tokens with the whole codebase at 4M, 740K at a 1M cap and 139K at a 256K cap',
});

export default function ContextmaxLayout({ children }: { children: ReactNode }) {
  return children;
}
