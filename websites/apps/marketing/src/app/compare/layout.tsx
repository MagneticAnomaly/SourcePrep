import { constructMetadata } from '../metadata-helper';

export const metadata = constructMetadata({
  title: 'Compare',
  description:
    'Compare SourcePrep against IDE indexing, CLI grep workflows, and cloud code-search tools across AST call graphs, blast-radius traversal, token budgets, and local privacy.',
  path: '/compare',
});

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
