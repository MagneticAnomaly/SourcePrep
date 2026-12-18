"use client";

import Link from 'next/link';
import { broadsheetContent, DOCS_URL, HOW_IT_WORKS_URL } from '@/config/broadsheetContent';
import { IS_BETA_MODE } from '@/lib/beta';
import { GITHUB_REPO_URL } from '@/lib/links';
import { ArrowRight } from 'lucide-react';
import { MobileCollapsibleDetails } from './MobileCollapsibleDetails';

export function ProtocolMatrix() {
  const { ecosystem } = broadsheetContent;

  return (
    <section id="llms-mcp-install" className="scroll-mt-14 pt-20 pb-20 md:py-24 lg:py-28">
      {/* 12-Column Architectural Header */}
      <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 pb-2 md:pb-8">
        <div className="col-span-12 md:col-span-3 flex items-baseline justify-between md:block mb-2.5 md:mb-0">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary flex items-center">
            <span className="text-primary/60 mr-1.5">04</span>
            <span>{ecosystem.kicker}</span>
          </span>
          <span className="md:hidden font-mono text-xs text-text-muted">{ecosystem.calloutValue}</span>
        </div>
        <div className="col-span-12 md:col-span-7 md:pr-8">
          <h2 className="font-heading text-3xl sm:text-4xl lg:text-5xl font-medium text-text tracking-tight leading-[1.1] mb-3 md:mb-4">
            {ecosystem.headline}
          </h2>
          <p className="font-sans text-base md:text-lg text-text-muted leading-relaxed font-normal max-w-2xl">
            {ecosystem.lead}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-muted">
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
        <div className="hidden md:flex md:col-span-2 md:pl-8 md:border-l md:border-border flex-col justify-between">
          <span className="font-mono text-xs text-text-muted uppercase tracking-wider">{ecosystem.calloutLabel}</span>
          <div className="font-mono text-2xl sm:text-3xl font-bold text-text mt-3 leading-none">
            {ecosystem.calloutValue}
          </div>
          <span className="font-mono text-xs text-text-muted mt-3 leading-snug">
            {ecosystem.calloutNote}
          </span>
        </div>
      </div>

      {/* Open Architectural Columns: LLM Choice & MCP Clients (Collapsible on Mobile, No Card Boxes) */}
      <MobileCollapsibleDetails
        openLabel="See LLM options & supported editors"
        closeLabel="Hide LLM & editor details"
      >
        <div className="mt-2 md:mt-4 pt-2 md:pt-8 md:border-t md:border-border grid grid-cols-1 md:grid-cols-2 gap-8 md:gap-12">
          <div>
            <div className="pb-2.5 border-b border-border/50 font-mono text-xs">
              <span className="text-text-muted uppercase tracking-wider">
                {ecosystem.llmChoice.badge}
              </span>
            </div>
            <h3 className="font-heading text-xl font-medium text-text mt-4 mb-2.5">
              {ecosystem.llmChoice.title}
            </h3>
            <p className="font-sans text-sm text-text-muted leading-relaxed">
              {ecosystem.llmChoice.summary}
            </p>
          </div>

          <div className="md:border-l md:border-border md:pl-10">
            <div className="pb-2.5 border-b border-primary/40 font-mono text-xs">
              <span className="text-primary font-semibold uppercase tracking-wider">
                {ecosystem.mcpClients.badge}
              </span>
            </div>
            <h3 className="font-heading text-xl font-medium text-text mt-4 mb-2.5">
              {ecosystem.mcpClients.title}
            </h3>
            <p className="font-sans text-sm text-text leading-relaxed mb-3">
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
      </MobileCollapsibleDetails>

      {/* Combined Get Started Strip — Always Visible */}
      <div className="mt-16 md:mt-16 pt-12 border-t border-border grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-6 items-start">
        <div className="col-span-12 md:col-span-3">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary block mb-1.5">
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
