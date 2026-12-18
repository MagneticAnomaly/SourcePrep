import type { Metadata } from 'next';
import { Rocket, LayoutDashboard, Terminal, Plug, Wrench, LifeBuoy, BookOpen, GitBranch } from 'lucide-react';

export const metadata: Metadata = {
  description:
    'Connect local repositories, build a structural code graph and local embeddings, and serve codebase context to any AI editor or terminal agent over MCP.',
};

const docFeatures = [
  {
    icon: <Rocket className="w-8 h-8" />,
    title: 'Getting Started',
    description: 'Install SourcePrep, add a project, and run your first search.',
    href: '/getting-started',
  },
  {
    icon: <GitBranch className="w-8 h-8" />,
    title: 'How It Works',
    description: 'How indexing, the code graph, enrichment, and context assembly fit together.',
    href: '/how-it-works/indexing',
  },
  {
    icon: <LayoutDashboard className="w-8 h-8" />,
    title: 'Dashboard',
    description: 'Visual workspace for project health, 15-stage enrichment pipeline, Knowledge Scope, graph exploration, and settings.',
    href: '/dashboard',
  },
  {
    icon: <Plug className="w-8 h-8" />,
    title: 'MCP Integration',
    description: 'Connect SourcePrep to Claude Code, Cursor, Devin Desktop (Windsurf), Codex, and more.',
    href: '/mcp',
  },
  {
    icon: <Terminal className="w-8 h-8" />,
    title: 'CLI Reference',
    description: 'Commands and flags for managing the daemon and your indexes.',
    href: '/cli',
  },
  {
    icon: <BookOpen className="w-8 h-8" />,
    title: 'Built-in Embeddings',
    description: 'Pick the embedding tier that fits your hardware (CPU or GPU).',
    href: '/how-it-works/embeddings',
  },
  {
    icon: <Wrench className="w-8 h-8" />,
    title: 'Troubleshooting',
    description: 'Fix common setup and build issues.',
    href: '/troubleshooting',
  },
  {
    icon: <LifeBuoy className="w-8 h-8" />,
    title: 'Support',
    description: 'Tickets, bug reports, and security disclosures.',
    href: 'https://sourceprep.io/support',
    external: true,
  },
];

export default function Page() {
  return (
    <div className="space-y-12 max-w-3xl mx-auto pt-6">
      <div>
        <h1 className="text-4xl font-bold tracking-tight mb-4">SourcePrep Documentation</h1>
        <p className="text-xl text-text-muted">
          Connect local repositories, build a structural code graph and local embeddings, and serve codebase context to any AI editor or terminal agent over MCP.
        </p>
      </div>

      <div className="grid md:grid-cols-2 gap-6">
        {docFeatures.map((feature) => (
          <a
            key={feature.title}
            href={feature.href}
            target={(feature as any).external ? '_blank' : undefined}
            rel={(feature as any).external ? 'noopener noreferrer' : undefined}
            className="border border-border bg-surface rounded-lg p-6 text-left block no-underline transition-all hover:shadow-lg hover:-translate-y-1"
          >
            <span className="text-primary">{feature.icon}</span>
            <h2 className="mt-4 text-lg font-mono font-medium text-text">{feature.title}</h2>
            <p className="mt-2 text-text-muted">{feature.description}</p>
          </a>
        ))}
      </div>
    </div>
  );
}
