import { Badge, Card, Text } from '@tremor/react';
import {
  Search, GitBranch, RefreshCw, Plug,
  AlertTriangle, Lightbulb, TrendingUp, SlidersHorizontal, Shrink, Brain, Shield, Waypoints, Users, Activity,
  BookOpen, MessageSquare, Crosshair, LayoutDashboard
} from 'lucide-react';

export interface Feature {
  icon: React.ReactNode;
  title: string;
  description: string;
  badge?: string;
  highlight?: boolean;
  href?: string;
  external?: boolean;
}

export interface FeatureBlocksProps {
  features: Feature[];
  variant?: 'cards' | 'list' | 'bento';
  columns?: 2 | 3;
}

export function FeatureBlocks({ features, variant = 'cards', columns = 3 }: FeatureBlocksProps) {
  if (variant === 'bento') {
    return <BentoGrid features={features} />;
  }
  if (variant === 'list') {
    return <FeatureList features={features} />;
  }
  return <FeatureCards features={features} columns={columns} />;
}

function FeatureCards({ features, columns = 3 }: { features: Feature[]; columns?: 2 | 3 }) {
  const gridCols = columns === 2 ? 'grid-cols-1 md:grid-cols-2' : 'grid-cols-1 md:grid-cols-2 lg:grid-cols-3';
  return (
    <div className={`grid ${gridCols} gap-6`}>
      {features.map((feature) => {
        const CardContent = (
          <>
            <div className="flex items-start justify-between">
              <span className="text-primary">{feature.icon}</span>
              {feature.badge && <Badge color="blue">{feature.badge}</Badge>}
            </div>
            <h3 className="mt-4 text-lg font-mono font-medium text-text">{feature.title}</h3>
            <Text className="mt-2 text-text-muted leading-relaxed">{feature.description}</Text>
          </>
        );

        const baseClassName = `border bg-surface transition-colors block h-full p-6 rounded-xl text-left ${feature.highlight
          ? 'border-primary/40 bg-gradient-to-br from-primary/5 to-transparent'
          : 'border-border'
          }`;

        if (feature.href) {
          return (
            <a
              key={feature.title}
              href={feature.href}
              target={feature.external ? "_blank" : undefined}
              rel={feature.external ? "noopener noreferrer" : undefined}
              className={`${baseClassName} cursor-pointer no-underline hover:border-primary/50 hover:shadow-md`}
            >
              {CardContent}
            </a>
          );
        }

        return (
          <Card
            key={feature.title}
            className={baseClassName}
          >
            {CardContent}
          </Card>
        );
      })}
    </div>
  );
}

function FeatureList({ features }: { features: Feature[] }) {
  return (
    <div
      className="rounded-2xl border border-primary/30 bg-surface p-2 sm:p-6 divide-y divide-border-subtle"
      style={{ boxShadow: '0 0 70px -10px color-mix(in srgb, var(--primary) 20%, transparent)' }}
    >
      {features.map((feature) => (
        <div
          key={feature.title}
          className="flex flex-col sm:flex-row gap-4 sm:gap-6 items-start px-4 py-6 sm:px-8 sm:py-7"
        >
          <div className="flex-shrink-0 w-12 h-12 sm:w-14 sm:h-14 rounded-xl bg-surface-raised border border-border-subtle flex items-center justify-center text-primary [&>svg]:w-6 sm:[&>svg]:w-7 [&>svg]:h-6 sm:[&>svg]:h-7">
            {feature.icon}
          </div>
          <div className="flex-1 w-full">
            <div className="flex flex-col sm:flex-row sm:justify-between sm:items-start gap-2 sm:gap-0">
              <h3 className="text-lg font-mono font-medium text-text">{feature.title}</h3>
              {feature.badge && <Badge color="blue">{feature.badge}</Badge>}
            </div>
            <Text className="mt-2 text-text-muted leading-relaxed">{feature.description}</Text>
          </div>
        </div>
      ))}
    </div>
  );
}

function BentoGrid({ features }: { features: Feature[] }) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4 auto-rows-[180px]">
      {features.map((feature, i) => {
        const isLarge = i === 0 || i === 3;
        return (
          <div
            key={feature.title}
            className={`rounded-2xl border p-6 transition-all hover:shadow-lg ${feature.highlight
              ? 'border-primary/50 bg-gradient-to-br from-primary/10 to-primary/5'
              : 'border-border bg-surface'
              } ${isLarge ? 'col-span-2 row-span-2' : ''}`}
          >
            <div className={isLarge ? 'text-primary [&>svg]:w-12 [&>svg]:h-12' : 'text-primary [&>svg]:w-8 [&>svg]:h-8'}>
              {feature.icon}
            </div>
            <h3 className={`mt-4 font-heading font-medium text-text ${isLarge ? 'text-2xl' : 'text-lg'}`}>
              {feature.title}
            </h3>
            <Text className={`mt-2 text-text-muted ${isLarge ? '' : 'text-sm line-clamp-2'}`}>
              {feature.description}
            </Text>
            {feature.badge && (
              <Badge color="blue" className="mt-3">
                {feature.badge}
              </Badge>
            )}
          </div>
        );
      })}
    </div>
  );
}

export const prepFeatures: Feature[] = [
  // Tier 1: Structural Intelligence
  {
    icon: <GitBranch className="w-8 h-8" />,
    title: 'Structural Code Graph',
    description: 'A Rust and tree-sitter engine parses your codebase offline to map imports, call chains, class inheritance, and symbol hierarchies into a persistent local graph.',
    badge: 'Built-in',
    highlight: true,
  },
  {
    icon: <Crosshair className="w-8 h-8" />,
    title: 'Blast Radius & Impact Analysis',
    description: 'Trace callers, re-exports, and downstream consumers across modules before you rename, refactor, or delete a shared symbol.',
    badge: 'Built-in',
    highlight: true,
  },
  {
    icon: <Brain className="w-8 h-8" />,
    title: 'Graph Enrichment Pipeline',
    description: 'Runs a staged local pipeline from AST parsing and embeddings to LLM-driven symbol summaries, subsystem mapping, and parallel worker throughput.',
    badge: 'Built-in',
    href: 'https://docs.sourceprep.io/how-it-works/graph-enrichment',
  },
  {
    icon: <Activity className="w-8 h-8" />,
    title: 'Audit Enrichment',
    description: 'Feed findings from ruff, semgrep, or CodeQL into SourcePrep to attach dependent counts, hub status, risk scores, and related concepts. Outputs SARIF for CI workflows.',
    highlight: true,
  },

  // Tier 2: Agentic Leverage
  {
    icon: <Users className="w-8 h-8" />,
    title: 'Role-Aware Context',
    description: 'Different agents need different slices. A security reviewer sees auth boundaries, while a UI agent sees design tokens. SourcePrep shapes context delivery around the caller role.',
    highlight: true,
  },
  {
    icon: <Waypoints className="w-8 h-8" />,
    title: 'Atlas Routing',
    description: 'Your codebase is mapped into subsystem segments at build time. When an agent asks for context, the Atlas routes the query to the relevant architectural neighborhood first.',
    highlight: true,
  },
  {
    icon: <SlidersHorizontal className="w-8 h-8" />,
    title: 'Path Weights',
    description: 'Boost key directories like docs or core modules and down-weight vendor or generated folders so retrieval prioritizes the files you care about.',
  },
  {
    icon: <Search className="w-8 h-8" />,
    title: 'Instant Context Assembly',
    description: 'One query assembles source-cited, graph-backed context under a strict token ceiling so relevant code fits cleanly inside your model window.',
  },

  // Tier 3: The Enablers
  {
    icon: <Shrink className="w-8 h-8" />,
    title: 'Smart Context Compression',
    description: 'Includes full source for top matches and compact signatures for supporting callers so your agent sees the dependency chain within a tight token budget.',
    badge: 'Built-in',
  },
  {
    icon: <Shield className="w-8 h-8" />,
    title: 'Local or Cloud/BYOK LLMs',
    description: 'Run privately on local Ollama models or bring your own key for Ollama Cloud, Anthropic, OpenAI, or Google. Your code index stays on your machine.',
  },
  {
    icon: <RefreshCw className="w-8 h-8" />,
    title: 'Always-Fresh Index',
    description: 'A file watcher tracks edits and re-indexes changed symbols incrementally in Rust so search results stay current as you code.',
  },
  {
    icon: <Plug className="w-8 h-8" />,
    title: 'Native MCP Server',
    description: 'Connect one local MCP server to Claude Code, OpenAI Codex, Cursor, Devin Desktop (Windsurf), VS Code with Copilot, or any MCP-compatible client.',
    badge: 'MCP',
  },

  // Tier 4: Knowledge Persistence & Supervision
  {
    icon: <MessageSquare className="w-8 h-8" />,
    title: 'Persistent Agent Memory',
    description: 'Observations about decisions, bugs, and constraints persist across sessions and link to specific files. When those files change, linked notes flag [STALE] so the agent re-checks them.',
    highlight: true,
  },
  {
    icon: <BookOpen className="w-8 h-8" />,
    title: 'Concept System',
    description: 'Record architectural rationale, invariants, and constraints in your repository. Concepts turn into pre-edit guardrails that warn agents before changes violate settled rules.',
    highlight: true,
  },
  {
    icon: <LayoutDashboard className="w-8 h-8" />,
    title: 'Local Dashboard',
    description: 'Inspect index freshness, file coverage, path weights, pipeline state, and the exact context served to your agents from localhost.',
  },
];

export const marketingFeatures: Feature[] = [
  {
    icon: <AlertTriangle className="w-8 h-8" />,
    title: 'The Problem: Grep and vector search miss how code connects',
    description: 'Your coding agent finds matching keywords or isolated chunks, then spends turns opening file after file to piece together callers, imports, and constraints. Unrelated snippets fill the context window while key dependencies stay hidden.',
    highlight: true,
  },
  {
    icon: <Lightbulb className="w-8 h-8" />,
    title: 'The Fix: Local code graph plus LLM enrichment',
    description: 'SourcePrep parses your repository in Rust with tree-sitter to map imports, call chains, and symbol hierarchies, then enriches subsystems with your local Ollama model or BYOK cloud API. Queries return source-cited dependency slices scoped to the task.',
  },
  {
    icon: <TrendingUp className="w-8 h-8" />,
    title: 'The Result: Accurate edits from the first prompt',
    description: 'Connect one local MCP server to Claude Code, Codex, Cursor, or Devin Desktop (Windsurf). Your agent starts each task with callers, blast radius, architectural rules, and file-linked memory already resolved.',
  },
];
