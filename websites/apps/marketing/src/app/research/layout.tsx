import { constructMetadata } from '../metadata-helper';

export const metadata = constructMetadata({
  title: 'Research',
  description:
    'A bibliography of the papers, repositories, essays, and standards SourcePrep was built on, with notes on how each one was used.',
  path: '/research',
});

export default function ResearchLayout({ children }: { children: React.ReactNode }) {
  return children;
}
