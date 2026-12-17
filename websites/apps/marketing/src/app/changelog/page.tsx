"use client";

import Link from 'next/link';
import { ArrowRight } from 'lucide-react';
import { GITHUB_REPO_URL } from '@/lib/links';
import { IS_BETA_MODE } from '@/lib/beta';

const isDev = process.env.NODE_ENV !== 'production';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

interface ChangelogEntry {
  version: string;
  date: string;
  title: string;
  highlights: string[];
  type: 'major' | 'minor' | 'patch';
}

const CHANGELOG: ChangelogEntry[] = [
  {
    version: '0.9.0-beta',
    date: 'Planned',
    title: 'Public Beta & Open-Source Launch',
    type: 'minor',
    highlights: [
      'Full SourcePrep source code released under the Apache 2.0 license',
      'Multi-project support with project registry',
      'Context assembly API for LLM prompt construction',
      'Embedded and standalone index modes',
      'CLI commands: serve, add, build, search, mcp',
      'Dashboard UI with WorkspaceShell layout (Overview, Knowledge Scope, Explore, Knowledge Health)',
    ],
  },
  {
    version: '0.5.0-alpha',
    date: 'In progress',
    title: 'Alpha Preview',
    type: 'minor',
    highlights: [
      'Core indexing engine with tree-sitter parsing',
      'Structural Code Graph mapping imports, calls, and symbol hierarchies',
      'Semantic code search with built-in ONNX embeddings',
      'Initial MCP integration for Cursor and Devin Desktop (Windsurf)',
      'Real-time file watcher with incremental rebuild',
      'macOS and Windows support via the desktop app',
    ],
  },
  {
    version: '0.1.0-dev',
    date: 'Jan 2026',
    title: 'Internal Development',
    type: 'patch',
    highlights: [
      'Proof of concept for Rust-based trace indexing',
      'Initial UI design and component library setup',
      'Established MCP bridging capability',
    ],
  },
];

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text selection:bg-primary/20">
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
              RELEASE LOG
            </span>
          </div>
          <div className="col-span-12 md:col-span-9">
            <h1 className="font-heading text-4xl sm:text-5xl font-medium tracking-tight text-text leading-[1.1] mb-4">
              Changelog
            </h1>
            <p className="font-sans text-lg text-text-muted max-w-2xl leading-relaxed">
              Release milestones and upcoming public beta deliverables for SourcePrep.
            </p>
          </div>
        </div>

        {/* Hairline Broadsheet Timeline (No Cards) */}
        <div className="divide-y divide-border border-b border-border">
          {CHANGELOG.map((entry) => (
            <article key={entry.version} className="py-10 md:py-12 grid grid-cols-12 gap-x-8 gap-y-4">
              <div className="col-span-12 md:col-span-3 flex flex-col gap-2">
                <span className="font-mono text-lg font-semibold text-text">v{entry.version}</span>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[11px] uppercase tracking-wider px-2 py-0.5 border border-border text-text-muted">
                    {entry.type}
                  </span>
                  <span className="font-mono text-xs text-primary">{entry.date}</span>
                </div>
              </div>

              <div className="col-span-12 md:col-span-9 md:border-l md:border-border/60 md:pl-8">
                <h2 className="font-heading text-2xl font-medium text-text mb-4">{entry.title}</h2>
                <ul className="space-y-2.5 font-sans text-sm text-text-muted leading-relaxed">
                  {entry.highlights.map((item) => (
                    <li key={item} className="flex items-start gap-3">
                      <span aria-hidden="true" className="text-primary font-mono mt-0.5">
                        —
                      </span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </article>
          ))}
        </div>

        {/* Footer Actions */}
        <div className="mt-14 flex flex-col sm:flex-row gap-4">
          {IS_BETA_MODE ? (
            <a
              href="mailto:support@sourceprep.io?subject=SourcePrep%20Beta%20Access%20Request"
              className="inline-flex items-center justify-center gap-2 rounded-none bg-primary px-6 py-3 text-sm font-semibold text-background hover:bg-primary-hover transition-colors"
            >
              Request Beta Access <ArrowRight className="w-4 h-4" />
            </a>
          ) : (
            <a
              href={`${GITHUB_REPO_URL}/releases`}
              className="inline-flex items-center justify-center gap-2 rounded-none bg-primary px-6 py-3 text-sm font-semibold text-background hover:bg-primary-hover transition-colors"
            >
              Download Latest Build <ArrowRight className="w-4 h-4" />
            </a>
          )}
          <a
            href={DOCS_URL}
            className="inline-flex items-center justify-center gap-2 rounded-none border border-border px-6 py-3 text-sm font-medium text-text hover:bg-surface transition-colors"
          >
            Read Documentation
          </a>
        </div>
      </div>
    </div>
  );
}
