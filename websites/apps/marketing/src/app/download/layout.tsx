import { constructMetadata } from '../metadata-helper';
import { IS_BETA_MODE } from '@/lib/beta';

export const metadata = constructMetadata({
  title: 'Download',
  description: IS_BETA_MODE
    ? 'Get SourcePrep for macOS, Windows, and Linux, free and open source under Apache 2.0. Request beta access or build from source, and connect Cursor, Devin Desktop, or Claude Code via MCP.'
    : 'Get SourcePrep for macOS, Windows, and Linux, free and open source under Apache 2.0. Build from source on GitHub or get the desktop app, and connect Cursor, Devin Desktop, or Claude Code via MCP.',
  path: '/download',
});

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
