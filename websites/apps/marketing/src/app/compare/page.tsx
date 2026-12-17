"use client";

import { CompetitorMatrix } from '@prep/ui';
import Link from 'next/link';
import { ArrowRight } from 'lucide-react';

const isDev = process.env.NODE_ENV !== 'production';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

export default function ComparePage() {
  return (
    <div className="min-h-screen bg-background text-text py-12 md:py-16">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="mb-10">
          <Link
            href="/"
            className="font-mono text-xs uppercase tracking-wider text-text-muted hover:text-primary transition-colors"
          >
            &larr; Home
          </Link>
        </div>

        <div className="grid grid-cols-12 gap-x-8 pb-12">
          <div className="col-span-12 md:col-span-3 mb-4 md:mb-0">
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary">
              COMPARISON · DECEMBER 2026
            </span>
          </div>
          <div className="col-span-12 md:col-span-9">
            <h1 className="font-heading text-4xl sm:text-5xl font-medium tracking-tight text-text leading-[1.1] mb-4">
              How SourcePrep compares
            </h1>
            <p className="font-sans text-lg text-text-muted max-w-2xl leading-relaxed">
              SourcePrep pairs with Claude Code and Cursor over MCP rather than replacing them.
              Here is how its local code graph, compression, and memory compare with common alternatives.
            </p>
          </div>
        </div>

        <CompetitorMatrix mobileVariant="detailed" />

        <aside className="mt-16 pt-10 border-t border-border grid grid-cols-12 gap-8 items-start">
          <div className="col-span-12 md:col-span-3">
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary">
              BIBLIOGRAPHY &amp; SETUP
            </span>
          </div>
          <div className="col-span-12 md:col-span-9 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-6">
            <p className="font-sans text-sm text-text-muted leading-relaxed max-w-xl">
              Explore the retrieval and compression papers behind this comparison, or connect
              SourcePrep to your editor over MCP.
            </p>
            <div className="flex flex-wrap gap-4 shrink-0">
              <Link
                href="/research"
                className="inline-flex items-center gap-2 rounded-none border border-border px-5 py-2.5 text-sm font-medium text-text hover:bg-surface transition-colors"
              >
                Read the research
              </Link>
              <a
                href={`${DOCS_URL}/mcp`}
                className="inline-flex items-center gap-2 rounded-none bg-primary px-5 py-2.5 text-sm font-semibold text-background hover:bg-primary-hover transition-colors"
              >
                MCP Setup Docs <ArrowRight className="w-4 h-4" />
              </a>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
