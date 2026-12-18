"use client";

import { broadsheetContent } from '@/config/broadsheetContent';
import { AnimatedDesktop, claudeDesktopDemo } from '@prep/ui';
import { ArrowRight } from 'lucide-react';
import { MobileCollapsibleDetails } from './MobileCollapsibleDetails';

export function DiagnosticWorkbench() {
  const { diagnosticSuite } = broadsheetContent;

  return (
    <section id="background-mcp" className="scroll-mt-14 border-b border-border pt-20 pb-24 md:py-24 lg:py-28">
      {/* 12-Column Architectural Header */}
      <div className="w-full min-w-0 grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 pb-2 md:pb-8">
        <div className="col-span-12 md:col-span-3 flex items-baseline justify-between md:block mb-2.5 md:mb-0">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary flex items-center">
            <span className="text-primary/60 mr-1.5">02</span>
            <span>{diagnosticSuite.kicker}</span>
          </span>
          <span className="md:hidden font-mono text-xs text-text-muted">{diagnosticSuite.calloutValue}</span>
        </div>
        <div className="col-span-12 md:col-span-7 md:pr-8">
          <h2 className="font-heading text-3xl sm:text-4xl lg:text-5xl font-medium text-text tracking-tight leading-[1.1] mb-3 md:mb-4">
            {diagnosticSuite.headline}
          </h2>
          <p className="font-sans text-base md:text-lg text-text-muted leading-relaxed font-normal max-w-2xl">
            {diagnosticSuite.lead}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-muted">
            <span>{diagnosticSuite.techNote}</span>
            {diagnosticSuite.techLinks.map((link) => (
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
          <span className="font-mono text-xs text-text-muted uppercase tracking-wider">{diagnosticSuite.calloutLabel}</span>
          <div className="font-mono text-2xl font-bold text-text mt-3 leading-none">
            {diagnosticSuite.calloutValue}
          </div>
          <span className="font-mono text-xs text-text-muted mt-3 leading-snug">
            {diagnosticSuite.calloutNote}
          </span>
        </div>
      </div>

      {/* The 12-Column Workbench: Tight 3-Step Rail + Live Claude Desktop Stage */}
      <MobileCollapsibleDetails
        openLabel="Watch Claude Desktop demo"
        closeLabel="Hide Claude Desktop demo"
      >
        <div className="w-full min-w-0 mt-2 md:mt-4 pt-2 md:pt-8 md:border-t md:border-border grid grid-cols-12 gap-x-0 lg:gap-x-14 gap-y-8 items-start">
          {/* Left Column (cols 1–4) */}
          <div className="col-span-12 lg:col-span-4 flex flex-col">
            <div className="pb-3 border-b border-border text-xs font-mono text-text-muted">
              <span className="uppercase tracking-wider font-semibold">{diagnosticSuite.railHeader}</span>
            </div>

            <div className="flex flex-col divide-y divide-border/40 mb-5">
              {diagnosticSuite.beats.map((beat) => (
                <div key={beat.title} className="py-3.5 flex flex-col gap-1">
                  <h3 className="font-heading text-lg font-medium text-text">
                    {beat.title}
                  </h3>
                  <p className="font-sans text-sm text-text-muted leading-relaxed">
                    {beat.body}
                  </p>
                </div>
              ))}
            </div>

            <div className="pt-4 border-t border-border font-mono text-xs">
              <a
                href={diagnosticSuite.railLink.href}
                className="inline-flex items-center gap-1.5 text-primary hover:underline underline-offset-4"
              >
                {diagnosticSuite.railLink.label} <ArrowRight className="w-3 h-3" />
              </a>
            </div>
          </div>

          {/* Right Column: Live Claude Desktop Animation (cols 5–12) */}
          <div className="col-span-12 lg:col-span-8">
            <AnimatedDesktop script={claudeDesktopDemo} className="w-full" />
          </div>
        </div>
      </MobileCollapsibleDetails>
    </section>
  );
}
