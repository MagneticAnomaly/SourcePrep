"use client";

import { MarketingHero, FeatureBlocks, marketingFeatures, AnimatedCLI, claudeDesktopDemo, type Feature } from '@prep/ui';
import { ArrowRight, Crosshair, MessageSquare, ShieldAlert, LayoutDashboard } from 'lucide-react';
import Link from 'next/link';
import { DevMarketingHero } from './DevMarketingHero';
import { IS_BETA_MODE } from '@/lib/beta';
import { GITHUB_REPO_URL } from '@/lib/links';

const focusedCapabilities: Feature[] = [
  {
    icon: <Crosshair className="w-7 h-7" />,
    title: 'Blast-radius & call-graph traversal',
    description: 'Know every caller, re-export, and downstream consumer before refactoring a shared function.',
  },
  {
    icon: <MessageSquare className="w-7 h-7" />,
    title: 'Staleness-aware agent memory',
    description: 'Decisions and notes linked to files flag [STALE] when code changes, so your agent re-checks outdated assumptions.',
  },
  {
    icon: <ShieldAlert className="w-7 h-7" />,
    title: 'Architectural guardrails & enriched audits',
    description: 'Turn recorded rules into pre-edit warnings, and enrich ruff, semgrep, or CodeQL findings with caller counts, risk scores, and SARIF output.',
  },
  {
    icon: <LayoutDashboard className="w-7 h-7" />,
    title: 'Local dashboard you control',
    description: 'Check index freshness, repository scope, path weights, and the exact context your agent receives from localhost.',
  },
];

const closingFacts = [
  'Apache-2.0 forever, no capability paywalls',
  'Local code index, zero telemetry',
  'Local/private LLMs or Cloud BYOK',
  '8 languages parsed offline in Rust',
];

export default function Page() {
  const showDevToolbar = process.env.NODE_ENV !== 'production';

  return (
    <main className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-12 space-y-24">
        {/* Hero */}
        {showDevToolbar ? <DevMarketingHero /> : <MarketingHero variant="yale" />}

        {/* SEO — screen-reader only, crawlers only */}
        <section className="sr-only">
          <h2>What is SourcePrep?</h2>
          <p>
            SourcePrep is an Apache-2.0 local codebase intelligence MCP server for AI coding agents.
            It builds a local code index in Rust using tree-sitter and ONNX embeddings, then pairs that graph with local/private LLMs via Ollama or cloud BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google).
            Connect one MCP server to Claude Code, OpenAI Codex, Cursor, Windsurf, VS Code with Copilot, and any MCP client.
          </p>
        </section>

        {/* Section 1: Problem -> Fix -> Result */}
        <section>
          <div className="text-center mb-14">
            <p className="text-sm font-semibold uppercase tracking-widest text-primary mb-3">
              Structural context first
            </p>
            <h2 className="text-3xl font-medium tracking-tight text-text sm:text-4xl">
              Run prep before grep
            </h2>
            <p className="mt-4 text-lg text-text-muted max-w-2xl mx-auto">
              Coding agents usually orient by running grep and opening files one guess at a time. SourcePrep hands your agent a local call graph, subsystem map, and file-linked notes up front so every edit starts from the actual architecture.
            </p>
          </div>
          <FeatureBlocks features={marketingFeatures} variant="list" />
        </section>

        {/* Section 2: Star Demo — Claude Desktop interaction */}
        <section>
          <div className="text-center mb-10">
            <p className="text-sm font-semibold uppercase tracking-widest text-primary mb-3">
              In Claude Desktop
            </p>
            <h2 className="text-3xl font-medium tracking-tight text-text sm:text-4xl">
              Catch the callers grep misses
            </h2>
            <p className="mt-4 text-lg text-text-muted max-w-2xl mx-auto">
              Ask whether{' '}
              <code className="font-mono text-sm text-text bg-surface px-1.5 py-0.5 rounded border border-border-subtle">
                verify_webhook_token
              </code>{' '}
              is safe to delete. SourcePrep traces aliased re-exports into background retry workers and surfaces a{' '}
              <code className="font-mono text-sm text-text bg-surface px-1.5 py-0.5 rounded border border-border-subtle">
                [STALE]
              </code>{' '}
              rotation note before a line gets removed.
            </p>
          </div>

          <div className="max-w-5xl mx-auto">
            <AnimatedCLI script={claudeDesktopDemo} className="w-full" />
          </div>
        </section>

        {/* Section 3: Focused Capabilities + Your LLMs, your editors */}
        <section className="space-y-10">
          <div className="text-center">
            <p className="text-sm font-semibold uppercase tracking-widest text-primary mb-3">
              Capabilities
            </p>
            <h2 className="text-2xl font-medium tracking-tight text-text sm:text-3xl">
              What the local index gives your agent
            </h2>
          </div>

          <FeatureBlocks features={focusedCapabilities} variant="cards" columns={2} />

          <div className="rounded-2xl border border-border bg-surface p-6 sm:p-8">
            <h3 className="text-xl font-medium tracking-tight text-text mb-6">
              Your LLMs, your editors
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
              <div>
                <h4 className="text-sm font-mono font-semibold uppercase tracking-wider text-primary mb-2">
                  Local/private or cloud/BYOK LLMs
                </h4>
                <p className="text-sm text-text-muted leading-relaxed">
                  Run privately on local Ollama models, or connect cloud/BYOK (Ollama Cloud, Anthropic, OpenAI, Google). Your code index stays on your machine.
                </p>
              </div>
              <div>
                <h4 className="text-sm font-mono font-semibold uppercase tracking-wider text-primary mb-2">
                  One MCP server across your tools
                </h4>
                <p className="text-sm text-text-muted leading-relaxed">
                  Connect Claude Code, OpenAI Codex, Cursor, Windsurf, VS Code (Copilot), and any MCP client to the same local graph and agent memory.
                </p>
                <a
                  href="https://docs.sourceprep.io/mcp"
                  className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline"
                >
                  MCP setup guide <ArrowRight className="w-3.5 h-3.5" />
                </a>
              </div>
            </div>
          </div>
        </section>

        {/* Section 4: Honest Closing Strip + CTA */}
        <section className="text-center space-y-8 border-t border-border pt-16">
          <h2 className="text-2xl font-medium tracking-tight text-text sm:text-3xl">
            Run SourcePrep on your own codebase
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 max-w-5xl mx-auto">
            {closingFacts.map((fact) => (
              <div
                key={fact}
                className="rounded-lg border border-border bg-surface px-4 py-3 text-sm font-medium text-text"
              >
                {fact}
              </div>
            ))}
          </div>
          <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-4">
            {IS_BETA_MODE ? (
              <a
                href="mailto:support@sourceprep.io?subject=SourcePrep%20Beta%20Access%20Request"
                className="inline-flex items-center gap-2 rounded-md bg-primary px-6 py-3 text-sm font-semibold text-background shadow-lg shadow-primary/25 hover:bg-primary-hover transition-colors"
              >
                Request Beta Access <ArrowRight className="w-4 h-4" />
              </a>
            ) : (
              <Link
                href="/download"
                className="inline-flex items-center gap-2 rounded-md bg-primary px-6 py-3 text-sm font-semibold text-background shadow-lg shadow-primary/25 hover:bg-primary-hover transition-colors"
              >
                Get SourcePrep <ArrowRight className="w-4 h-4" />
              </Link>
            )}
            <Link
              href="/compare"
              className="inline-flex items-center gap-2 rounded-md border border-border px-6 py-3 text-sm font-semibold text-text hover:bg-surface transition-colors"
            >
              Compare <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-sm text-text-muted">
            <Link href="/faq" className="text-primary hover:underline font-medium">
              Read the FAQ
            </Link>
            <a
              href={`${GITHUB_REPO_URL}/discussions`}
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary hover:underline font-medium"
            >
              GitHub Discussions
            </a>
          </div>
        </section>
      </div>
    </main>
  );
}
