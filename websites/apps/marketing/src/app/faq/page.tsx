"use client";

import { useState, type ReactNode } from 'react';
import Link from 'next/link';
import { ChevronDown, ArrowRight } from 'lucide-react';
import { GITHUB_REPO_URL } from '@/lib/links';

const isDev = process.env.NODE_ENV !== 'production';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

interface FAQItem {
  id: string;
  q: string;
  a: ReactNode;
}

const faqs: FAQItem[] = [
  {
    id: 'ide-and-rag',
    q: 'My AI editor or CLI agent already indexes my codebase. What does SourcePrep add?',
    a: (
      <div className="space-y-4">
        <p>
          SourcePrep complements Claude Code, Cursor, and CLI agents over MCP rather than replacing
          them. Vector search finds code that looks similar to your query, while SourcePrep layers a
          deterministic Rust + Tree-sitter dependency graph, blast-radius traversal, and
          file-linked memory on top so one shared local index works across all of your tools.
        </p>
        <div className="overflow-x-auto border-y border-border/60">
          <table className="text-sm w-full border-collapse">
            <thead>
              <tr className="border-b border-border text-left">
                <th scope="col" className="py-2.5 pr-4 font-mono text-xs uppercase tracking-wider text-text">
                  Capability
                </th>
                <th scope="col" className="py-2.5 px-3 font-mono text-xs uppercase tracking-wider text-text-muted">
                  Agentic IDEs
                </th>
                <th scope="col" className="py-2.5 px-3 font-mono text-xs uppercase tracking-wider text-text-muted">
                  CLI agents
                </th>
                <th scope="col" className="py-2.5 pl-3 font-mono text-xs uppercase tracking-wider text-primary">
                  SourcePrep
                </th>
              </tr>
            </thead>
            <tbody className="text-text-muted divide-y divide-border/40">
              {[
                ['Deterministic AST call & import graph', 'Limited', 'Grep / reads', 'Yes (Rust + Tree-sitter)'],
                ['Blast-radius traversal (prep_impact)', 'Partial', 'Manual grep', 'Yes'],
                ['Structural LOD compression (3–20×)', 'No', 'No', 'Yes'],
                ['Inspectable path weights & scope control', 'Ignore rules only', 'Ignore rules only', 'Visual folder tree + weights'],
                ['Cross-session memory ([STALE] on edit)', 'Workspace rules', 'Unlinked notes', 'File-linked SQLite + [STALE]'],
                ['Portable across editors via MCP', 'IDE-locked', 'Client-locked', 'Shared local MCP daemon'],
              ].map(([cap, ide, cli, prep]) => (
                <tr key={cap}>
                  <th scope="row" className="py-2.5 pr-4 text-left font-medium text-text">
                    {cap}
                  </th>
                  <td className="py-2.5 px-3">{ide}</td>
                  <td className="py-2.5 px-3">{cli}</td>
                  <td className="py-2.5 pl-3 text-primary font-medium">{prep}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    ),
  },
  {
    id: 'context-and-windows',
    q: "Can't I just paste my codebase into a 1M-token window, and won't SourcePrep bloat prompts?",
    a: (
      <div className="space-y-4">
        <p>
          Large context windows hold a lot of text, though research consistently shows retrieval
          accuracy saturates between 16K and 64K tokens (ICLR 2025, <em>Long-Context LLMs Meet
          RAG</em>), models under-use middle passages (Liu et al., 2023), and reasoning degrades
          with extra distractor input (Chen et al., 2025). See our{' '}
          <Link href="/research" className="text-primary hover:underline underline-offset-4">
            research bibliography
          </Link>{' '}
          for the primary papers.
        </p>
        <p>
          SourcePrep uses the structural graph as a map so raw graph dumps never enter the prompt. A
          single <code className="bg-surface px-1.5 py-0.5 font-mono text-xs border border-border">prep_search</code>{' '}
          lookup defaults to ~1,500 tokens, and full client-adaptive context assembly stays within
          5K–12.5K tokens by keeping direct hits in full source and compressing callers to
          signatures via Structural LOD. For tuning parameters (<code className="font-mono text-xs">k</code>,{' '}
          <code className="font-mono text-xs">max_chars</code>, path weights), see the{' '}
          <a
            href={`${DOCS_URL}/how-it-works/context`}
            className="text-primary hover:underline underline-offset-4"
          >
            context assembly and budget docs
          </a>
          .
        </p>
      </div>
    ),
  },
  {
    id: 'persistent-memory',
    q: 'Does the AI remember what it learned across sessions, and what happens when code changes?',
    a: (
      <div className="space-y-4">
        <p>
          Yes. SourcePrep stores architectural decisions, edge cases, and design constraints in
          local SQLite and ties freshness tracking directly to your repository:
        </p>
        <ol className="list-decimal list-inside space-y-2.5 text-text-muted">
          <li>
            <strong className="text-text">Incremental re-indexing:</strong> The file watcher detects
            edits and re-indexes only changed symbols rather than rebuilding the full repository.
          </li>
          <li>
            <strong className="text-text">Automatic [STALE] flags:</strong> Observations stored via{' '}
            <code className="bg-surface px-1.5 py-0.5 font-mono text-xs border border-border">prep_observe</code>{' '}
            link to specific files. When a commit or save touches a linked file, attached notes are
            flagged <code className="bg-surface px-1.5 py-0.5 font-mono text-xs border border-border">[STALE]</code>{' '}
            so the agent knows to verify before acting on old assumptions.
          </li>
          <li>
            <strong className="text-text">Dashboard visibility:</strong> The local dashboard shows
            stale file counts, pipeline progress, and scope coverage in one place.
          </li>
        </ol>
      </div>
    ),
  },
  {
    id: 'rules-files',
    q: 'Why not just put everything in CLAUDE.md or AGENTS.md?',
    a: (
      <div className="space-y-4">
        <p>
          Use both together. Human-written rules files are the right place for conventions, test
          commands, and team standards.
        </p>
        <p>
          Static markdown rules cannot track thousands of call-graph edges as teammates refactor,
          trace aliases across modules before a deletion, or pack connected code into a client token
          budget. SourcePrep maintains that structural layer automatically while your rules file
          guides behavior.
        </p>
      </div>
    ),
  },
  {
    id: 'privacy-and-llms',
    q: 'Is my code uploaded to the cloud? Do I need a GPU or cloud API keys?',
    a: (
      <div className="space-y-4">
        <p>
          Your code index, Rust AST graph, local ONNX embeddings, structural LOD compression, and
          SQLite memory always stay on your machine and run on standard CPUs. No GPU is required for
          indexing, search, or compression.
        </p>
        <p>
          For LLM enrichment and reasoning, SourcePrep works with either{' '}
          <strong className="text-text">local/private models via Ollama</strong> (fully offline; a
          GPU helps when running larger local models) or{' '}
          <strong className="text-text">cloud BYOK APIs</strong> (Ollama Cloud, Anthropic, OpenAI,
          Google). Cloud calls go directly to the provider under your own API key with zero
          SourcePrep proxy or markup.
        </p>
        <p>
          The Apache-2.0 open-source build makes zero license calls. Signed Pro and Teams
          installers activated through Lemon Squeezy re-validate with{' '}
          <code className="bg-surface px-1.5 py-0.5 font-mono text-xs border border-border">api.lemonsqueezy.com</code>{' '}
          every 7 days with a 30-day offline grace window and transmit zero source code, index data,
          or usage telemetry (offline Ed25519 verification is planned). See{' '}
          <Link href="/security" className="text-primary hover:underline underline-offset-4">
            Security &amp; Privacy
          </Link>{' '}
          for full details.
        </p>
      </div>
    ),
  },
  {
    id: 'lsp-comparison',
    q: 'Is this just a wrapper around the Language Server Protocol (LSP)?',
    a: (
      <div className="space-y-4">
        <p>
          No. Live language servers excel at IDE type resolution and autocomplete inside an active
          editor session, though they depend on configured project runtimes and return uncompressed
          symbol lists.
        </p>
        <p>
          SourcePrep parses code offline with a single Rust + Tree-sitter binary across 8 languages
          and Markdown, persists the graph in SQLite, runs in headless environments, and compresses
          results by relevance tier into your agent&apos;s token budget.
        </p>
      </div>
    ),
  },
  {
    id: 'editors-and-docs',
    q: 'Which editors, CLI agents, and file types are supported?',
    a: (
      <div className="space-y-4">
        <p>
          SourcePrep runs as a local daemon exposing an MCP server, so connected tools share one
          index on macOS and Windows (Linux support is planned). Supported clients include{' '}
          <strong className="text-text">Claude Code</strong>, <strong className="text-text">OpenAI Codex</strong>,{' '}
          <strong className="text-text">Gemini CLI</strong>, <strong className="text-text">Cursor</strong>,{' '}
          <strong className="text-text">Devin Desktop (Windsurf)</strong>,{' '}
          <strong className="text-text">Antigravity</strong>,{' '}
          <strong className="text-text">VS Code with GitHub Copilot</strong>,{' '}
          <strong className="text-text">Zed</strong>, <strong className="text-text">Cline</strong>, and{' '}
          <strong className="text-text">Roo</strong>, plus the included open-source VS Code extension.
        </p>
        <p>
          Structural AST parsing and LOD compression cover Python, TypeScript/TSX, JavaScript, Go,
          Rust, Java, C, and C++. Markdown documentation is indexed alongside source files so agents
          retrieve architecture specs and code together.
        </p>
      </div>
    ),
  },
  {
    id: 'open-source-and-pricing',
    q: 'Why is it Apache 2.0, and what do paid plans include?',
    a: (
      <div className="space-y-4">
        <p>
          The complete SourcePrep engine, local dashboard, and MCP tools ship free and open source
          under Apache 2.0 with zero capability paywalls.
        </p>
        <p>
          Paid plans exist for packaging convenience and hosted team infrastructure: Pro ($29
          one-time, coming soon) adds signed installers, 12 months of automatic updates, and email
          support; Teams ($9/seat/month, coming soon) adds a hosted shared repository index and a
          priority support channel; Enterprise ($24/seat/month, coming soon) adds SSO, role-based
          access, audit logs, and air-gapped deployment. See{' '}
          <Link href="/pricing" className="text-primary hover:underline underline-offset-4">
            Pricing
          </Link>{' '}
          for full details.
        </p>
      </div>
    ),
  },
];

function FAQDisclosureItem({
  item,
  isOpen,
  isLast,
  onToggle,
}: {
  item: FAQItem;
  isOpen: boolean;
  isLast: boolean;
  onToggle: () => void;
}) {
  return (
    <div className={`border-t border-border ${isLast ? 'border-b' : ''}`}>
      <h2>
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={isOpen}
          className="w-full flex items-center justify-between gap-6 py-6 text-left hover:bg-surface/40 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary focus-visible:outline-offset-[-2px] px-1"
        >
          <span className="font-heading text-lg sm:text-xl font-medium text-text leading-snug">
            {item.q}
          </span>
          <ChevronDown
            aria-hidden="true"
            className={`w-5 h-5 text-text-muted shrink-0 transition-transform duration-200 ${
              isOpen ? 'rotate-180 text-primary' : ''
            }`}
          />
        </button>
      </h2>
      {isOpen && (
        <div className="pb-7 pt-1 pl-4 sm:pl-6 pr-2 border-l-2 border-primary/50 text-sm sm:text-base text-text-muted leading-relaxed [&_strong]:text-text [&_strong]:font-semibold">
          {item.a}
        </div>
      )}
    </div>
  );
}

export default function FAQPage() {
  const [openId, setOpenId] = useState<string | null>('ide-and-rag');

  const toggle = (id: string) => setOpenId((prev) => (prev === id ? null : id));

  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-5xl px-4 sm:px-6 lg:px-8 py-14 md:py-20">
        <div className="mb-10">
          <Link
            href="/"
            className="font-mono text-xs uppercase tracking-wider text-text-muted hover:text-primary transition-colors"
          >
            &larr; Home
          </Link>
        </div>

        {/* Broadsheet Header */}
        <div className="grid grid-cols-12 gap-x-8 pb-12 border-b border-border">
          <div className="col-span-12 md:col-span-3 mb-4 md:mb-0">
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary">
              FAQ
            </span>
          </div>
          <div className="col-span-12 md:col-span-9">
            <h1 className="font-heading text-4xl sm:text-5xl font-medium tracking-tight text-text leading-[1.1] mb-4">
              How SourcePrep fits alongside your AI coding tools
            </h1>
            <p className="font-sans text-lg text-text-muted leading-relaxed max-w-2xl">
              Direct answers on token budgets, local privacy, model choices, and open-source licensing.
            </p>
          </div>
        </div>

        {/* Open Hairline Disclosures */}
        <div className="mt-2">
          {faqs.map((item, idx) => (
            <FAQDisclosureItem
              key={item.id}
              item={item}
              isOpen={openId === item.id}
              isLast={idx === faqs.length - 1}
              onToggle={() => toggle(item.id)}
            />
          ))}
        </div>

        {/* Broadsheet Footer Band */}
        <div className="mt-16 pt-12 border-t border-border grid grid-cols-12 gap-8 items-start">
          <div className="col-span-12 md:col-span-4">
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-2">
              STILL HAVE QUESTIONS?
            </span>
            <p className="font-sans text-sm text-text-muted leading-relaxed">
              Ask maintainers on GitHub Discussions or browse the configuration reference.
            </p>
          </div>
          <div className="col-span-12 md:col-span-8 flex flex-col sm:flex-row gap-4 md:justify-end">
            <a
              href={`${GITHUB_REPO_URL}/discussions`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-2 rounded-none border border-border px-6 py-3 text-sm font-medium text-text hover:bg-surface transition-colors"
            >
              GitHub Discussions
            </a>
            <a
              href={DOCS_URL}
              className="inline-flex items-center justify-center gap-2 rounded-none bg-primary px-6 py-3 text-sm font-semibold text-background hover:bg-primary-hover transition-colors"
            >
              Read the Docs <ArrowRight className="w-4 h-4" />
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
