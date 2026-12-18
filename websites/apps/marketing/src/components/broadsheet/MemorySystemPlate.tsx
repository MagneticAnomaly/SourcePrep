"use client";

import { broadsheetContent } from '@/config/broadsheetContent';
import { ArrowRight, Bookmark, ShieldAlert } from 'lucide-react';
import { MobileCollapsibleDetails } from './MobileCollapsibleDetails';

export function MemorySystemPlate() {
  const { immuneSystem } = broadsheetContent;

  return (
    <section id="dashboard-memory" className="scroll-mt-14 border-b border-border pt-20 pb-24 md:py-24 lg:py-28">
      {/* 12-Column Architectural Header */}
      <div className="w-full min-w-0 grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 pb-2 md:pb-8">
        <div className="col-span-12 md:col-span-3 flex items-baseline justify-between md:block mb-2.5 md:mb-0">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary flex items-center">
            <span className="text-primary/60 mr-1.5">03</span>
            <span>{immuneSystem.kicker}</span>
          </span>
          <span className="md:hidden font-mono text-xs font-semibold text-primary">
            {immuneSystem.calloutValue}
          </span>
        </div>
        <div className="col-span-12 md:col-span-7 md:pr-8">
          <h2 className="font-heading text-3xl sm:text-4xl lg:text-5xl font-medium text-text tracking-tight leading-[1.1] mb-3 md:mb-4">
            {immuneSystem.headline}
          </h2>
          <p className="font-sans text-base md:text-lg text-text-muted leading-relaxed font-normal max-w-2xl">
            {immuneSystem.lead}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-muted">
            <span>{immuneSystem.techNote}</span>
            {immuneSystem.techLinks.map((link) => (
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
          <span className="font-mono text-xs text-text-muted uppercase tracking-wider">{immuneSystem.calloutLabel}</span>
          <div className="font-mono text-2xl font-bold text-primary mt-3 leading-none">
            {immuneSystem.calloutValue}
          </div>
          <span className="font-mono text-xs text-text-muted mt-3 leading-snug">
            {immuneSystem.calloutNote}
          </span>
        </div>
      </div>

      {/* Two-Column Deep-Dive: Open Architecture Narrative & Unboxed Dashboard UI (Collapsible on Mobile) */}
      <MobileCollapsibleDetails
        openLabel="View dashboard & memory details"
        closeLabel="Hide dashboard & memory"
      >
        <div className="w-full min-w-0 mt-2 md:mt-4 pt-2 md:pt-8 md:border-t md:border-border grid grid-cols-12 gap-x-0 lg:gap-x-14 gap-y-8 items-start">
          {/* Left Column (cols 1–5) */}
          <div className="col-span-12 lg:col-span-5 min-w-0 flex flex-col gap-6">
            <div className="space-y-2">
              <div className="flex items-center gap-2 text-xs font-mono text-primary font-bold uppercase tracking-wider">
                <Bookmark aria-hidden="true" className="w-3.5 h-3.5" /> {immuneSystem.narrative[0].heading}
              </div>
              <p className="font-sans text-sm text-text leading-relaxed">
                {immuneSystem.narrative[0].body}
              </p>
            </div>

            <div className="space-y-2 pt-5 border-t border-border/50">
              <div className="flex items-center gap-2 text-xs font-mono text-primary font-bold uppercase tracking-wider">
                <ShieldAlert aria-hidden="true" className="w-3.5 h-3.5" /> {immuneSystem.narrative[1].heading}
              </div>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                {immuneSystem.narrative[1].body}
              </p>
              <div className="pt-2 flex flex-wrap gap-x-5 gap-y-1 font-mono text-xs">
                {immuneSystem.deepDiveLinks.map((link) => (
                  <a
                    key={link.label}
                    href={link.href}
                    className="inline-flex items-center gap-1 text-primary hover:underline underline-offset-4"
                  >
                    {link.label} <ArrowRight className="w-3 h-3" />
                  </a>
                ))}
              </div>
            </div>
          </div>

          {/* Right Column: Dashboard UI (cols 6–12) */}
          <div className="col-span-12 lg:col-span-7 min-w-0">
            <div className="pb-2.5 mb-2.5 border-b border-border font-mono text-xs text-text font-semibold">
              {immuneSystem.dashboardTitle}
            </div>

            <div className="border border-border overflow-hidden bg-background">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={immuneSystem.dashboardImage}
                alt={immuneSystem.dashboardAlt}
                className="w-full h-auto block"
              />
            </div>

            <div className="pt-2.5 font-mono text-[11px] text-text-muted">
              <span>{immuneSystem.dashboardCaption}</span>
            </div>
          </div>
        </div>
      </MobileCollapsibleDetails>
    </section>
  );
}
