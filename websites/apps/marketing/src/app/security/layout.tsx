import { constructMetadata } from '../metadata-helper';

export const metadata = constructMetadata({
  title: 'Security & Privacy',
  description: 'SourcePrep is local-first by design: your code index, embeddings, and SQLite memory stay on your machine with zero telemetry.',
  path: '/security',
});

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
