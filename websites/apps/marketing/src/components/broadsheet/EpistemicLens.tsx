"use client";

import { broadsheetContent } from '@/config/broadsheetContent';
import { ArrowRight } from 'lucide-react';
import { QueryContextLedger } from './QueryContextLedger';
import { MobileCollapsibleDetails } from './MobileCollapsibleDetails';

export function EpistemicLens() {
  const { mechanism } = broadsheetContent;

  return (
    <section id="code-graph" className="scroll-mt-14 border-b border-border pt-20 pb-24 md:py-24 lg:py-28">
      {/* 12-Column Architectural Header */}
      <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 pb-2 md:pb-8">
        <div className="col-span-12 md:col-span-3 flex items-baseline justify-between md:block mb-2.5 md:mb-0">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary flex items-center">
            <span className="text-primary/60 mr-1.5">01</span>
            <span>{mechanism.kicker}</span>
          </span>
          <span className="md:hidden font-mono text-xs text-text-muted">{mechanism.calloutValue}</span>
        </div>
        <div className="col-span-12 md:col-span-7 md:pr-8">
          <h2 className="font-heading text-3xl sm:text-4xl lg:text-5xl font-medium text-text tracking-tight leading-[1.1] mb-3 md:mb-4">
            {mechanism.headline}
          </h2>
          <p className="font-sans text-base md:text-lg text-text-muted leading-relaxed font-normal max-w-2xl">
            {mechanism.lead}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-muted">
            <span>{mechanism.techNote}</span>
            {mechanism.techLinks.map((link) => (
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
          <span className="font-mono text-xs text-text-muted uppercase tracking-wider">{mechanism.calloutLabel}</span>
          <div className="font-mono text-3xl font-bold text-primary mt-3 leading-none">
            {mechanism.calloutValue}
          </div>
          <span className="font-mono text-xs text-text-muted mt-3 leading-snug">
            {mechanism.calloutNote}
          </span>
        </div>
      </div>

      {/* Expected Query Context Comparison across Repo Scales (Collapsible on Mobile) */}
      <MobileCollapsibleDetails
        openLabel="Compare prompt size vs. grep"
        closeLabel="Hide prompt comparison"
      >
        <QueryContextLedger />
      </MobileCollapsibleDetails>
    </section>
  );
}
