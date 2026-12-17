"use client";

import Link from 'next/link';
import { broadsheetContent, DOCS_URL, HOW_IT_WORKS_URL } from '@/config/broadsheetContent';
import { IS_BETA_MODE } from '@/lib/beta';
import { GITHUB_REPO_URL } from '@/lib/links';
import { ArrowRight } from 'lucide-react';

export function ProtocolMatrix() {
  const { ecosystem } = broadsheetContent;

  return (
    <section id="llms-mcp-install" className="scroll-mt-14 pt-20 md:pt-24 pb-16 md:pb-24">
      {/* 12-Column Architectural Header */}
      <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 pb-12">
        <div className="col-span-12 md:col-span-3">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary flex items-center gap-2">
            {ecosystem.kicker}
          </span>
        </div>
        <div className="col-span-12 md:col-span-7 md:pr-8">
          <h2 className="font-heading text-4xl sm:text-5xl lg:text-6xl font-medium text-text tracking-tight leading-[1.1] mb-6">
            {ecosystem.headline}
          </h2>
          <p className="font-sans text-lg md:text-xl text-text-muted leading-relaxed font-normal max-w-2xl">
            {ecosystem.lead}
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-muted">
            <span>{ecosystem.techNote}</span>
            {ecosystem.techLinks.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="inline-flex items-center gap-1 text-primary hover:underline underline-offset-4"
              >
                {link.label} <ArrowRight className="w-3 h-3" />
              </a>
            ))}
          </div>
        </div>
        <div className="col-span-12 md:col-span-2 mt-8 md:mt-0 md:pl-8 md:border-l md:border-border flex flex-col justify-between">
          <span className="font-mono text-xs text-text-muted uppercase tracking-wider">{ecosystem.calloutLabel}</span>
          <div className="font-mono text-2xl sm:text-3xl font-bold text-text mt-3 leading-none">
            {ecosystem.calloutValue}
          </div>
          <span className="font-mono text-xs text-text-muted mt-3 leading-snug">
            {ecosystem.calloutNote}
          </span>
        </div>
      </div>

      {/* Open Architectural Columns: LLM Choice & MCP Clients (No Card Boxes) */}
      <div className="mt-8 pt-10 border-t border-border">
        <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-12">
          {/* Column 1: Editorial Rail (cols 1–3) */}
          <div className="col-span-12 md:col-span-3">
            <span className="font-mono text-xs text-text-muted uppercase tracking-wider block mb-3 font-semibold">
              {ecosystem.railHeading}
            </span>
            <p className="font-sans text-sm text-text-muted leading-relaxed">
              {ecosystem.railNote}
            </p>
          </div>

          {/* Column 2: Local/private or cloud/BYOK LLMs (cols 4–7) */}
          <div className="col-span-12 md:col-span-4 md:border-l md:border-border md:pl-8 lg:pl-10">
            <div className="pb-3 border-b border-border/50 font-mono text-xs">
              <span className="text-text-muted uppercase tracking-wider">
                {ecosystem.llmChoice.badge}
              </span>
            </div>
            <h3 className="font-heading text-xl font-medium text-text mt-5 mb-3">
              {ecosystem.llmChoice.title}
            </h3>
            <p className="font-sans text-sm text-text-muted leading-relaxed">
              {ecosystem.llmChoice.summary}
            </p>
          </div>

          {/* Column 3: One MCP Server Across Editors & CLIs (cols 8–12) */}
          <div className="col-span-12 md:col-span-5 md:border-l md:border-border md:pl-8 lg:pl-10">
            <div className="pb-3 border-b border-primary/40 font-mono text-xs">
              <span className="text-primary font-semibold uppercase tracking-wider">
                {ecosystem.mcpClients.badge}
              </span>
            </div>
            <h3 className="font-heading text-xl font-medium text-text mt-5 mb-3">
              {ecosystem.mcpClients.title}
            </h3>
            <p className="font-sans text-sm text-text leading-relaxed mb-4">
              {ecosystem.mcpClients.summary}
            </p>
            <a
              href={ecosystem.mcpClients.link.href}
              className="inline-flex items-center gap-1 font-mono text-xs text-primary hover:underline underline-offset-4"
            >
              {ecosystem.mcpClients.link.label} <ArrowRight className="w-3 h-3" />
            </a>
          </div>
        </div>
      </div>

      {/* Combined Get Started Strip — 12-Column Yale Footer Band */}
      <div className="mt-14 pt-12 border-t border-border grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
        <div className="col-span-12 md:col-span-3">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary block mb-2">
            {ecosystem.dispatchLabel}
          </span>
          <p className="font-sans text-xs text-text-muted leading-relaxed">
            {ecosystem.dispatchNote}
          </p>
        </div>

        <div className="col-span-12 md:col-span-9 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-6">
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-4">
            {IS_BETA_MODE ? (
              <a
                href="mailto:support@sourceprep.io?subject=SourcePrep%20Beta%20Access%20Request"
                className="inline-flex items-center justify-center gap-2 rounded-none bg-primary px-7 py-3.5 text-sm font-semibold text-background hover:bg-primary-hover transition-colors"
              >
                Request Beta Access <ArrowRight className="w-4 h-4" />
              </a>
            ) : (
              <Link
                href="/download"
                className="inline-flex items-center justify-center gap-2 rounded-none bg-primary px-7 py-3.5 text-sm font-semibold text-background hover:bg-primary-hover transition-colors"
              >
                Download SourcePrep <ArrowRight className="w-4 h-4" />
              </Link>
            )}
            <a
              href={`${DOCS_URL}/mcp`}
              className="inline-flex items-center justify-center gap-2 rounded-none border border-border px-7 py-3.5 text-sm font-medium text-text hover:bg-surface transition-colors"
            >
              MCP Setup Docs <ArrowRight className="w-4 h-4" />
            </a>
          </div>

          <div className="font-sans text-xs text-text-muted flex flex-wrap gap-x-6 gap-y-2">
            <Link href="/faq" className="text-primary hover:underline font-medium">
              FAQ &rarr;
            </Link>
            <a href={HOW_IT_WORKS_URL} className="text-primary hover:underline font-medium">
              How it works &rarr;
            </a>
            <Link href="/compare" className="text-primary hover:underline font-medium">
              Compare &rarr;
            </Link>
            <a
              href={`${GITHUB_REPO_URL}/discussions`}
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary hover:underline font-medium"
            >
              GitHub Discussions &rarr;
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
