"use client";

import { broadsheetContent } from '@/config/broadsheetContent';
import { AnimatedDesktop, claudeDesktopDemo } from '@prep/ui';
import { ArrowRight } from 'lucide-react';

export function DiagnosticWorkbench() {
  const { diagnosticSuite } = broadsheetContent;

  return (
    <section id="background-mcp" className="scroll-mt-14 broadsheet-exhibit-plate flex flex-col justify-center border-b border-border py-12 md:py-16">
      {/* 12-Column Architectural Header */}
      <div className="w-full min-w-0 grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 pb-12">
        <div className="col-span-12 md:col-span-3">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary flex items-center gap-2">
            {diagnosticSuite.kicker}
          </span>
        </div>
        <div className="col-span-12 md:col-span-7 md:pr-8">
          <h2 className="font-heading text-4xl sm:text-5xl lg:text-6xl font-medium text-text tracking-tight leading-[1.1] mb-6">
            {diagnosticSuite.headline}
          </h2>
          <p className="font-sans text-lg md:text-xl text-text-muted leading-relaxed font-normal max-w-2xl">
            {diagnosticSuite.lead}
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-muted">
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
        <div className="col-span-12 md:col-span-2 mt-8 md:mt-0 md:pl-8 md:border-l md:border-border flex flex-col justify-between">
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
      <div className="w-full min-w-0 mt-8 pt-10 border-t border-border grid grid-cols-12 gap-x-0 lg:gap-x-14 gap-y-12 items-start">
        {/* Left Column (cols 1–4) */}
        <div className="col-span-12 lg:col-span-4 flex flex-col">
          <div className="pb-4 border-b border-border text-xs font-mono text-text-muted">
            <span className="uppercase tracking-wider font-semibold">{diagnosticSuite.railHeader}</span>
          </div>

          <div className="flex flex-col divide-y divide-border/40 mb-6">
            {diagnosticSuite.beats.map((beat) => (
              <div key={beat.title} className="py-5 flex flex-col gap-1.5">
                <h3 className="font-heading text-lg font-medium text-text">
                  {beat.title}
                </h3>
                <p className="font-sans text-sm text-text-muted leading-relaxed">
                  {beat.body}
                </p>
              </div>
            ))}
          </div>

          <div className="pt-5 border-t border-border font-mono text-xs">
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
    </section>
  );
}
