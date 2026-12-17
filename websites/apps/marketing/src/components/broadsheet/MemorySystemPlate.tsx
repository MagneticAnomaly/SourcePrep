"use client";

import { broadsheetContent } from '@/config/broadsheetContent';
import { ArrowRight, Bookmark, ShieldAlert, GitCommit } from 'lucide-react';
import { EnrichmentScalingLedger } from './EnrichmentScalingLedger';

export function MemorySystemPlate() {
  const { immuneSystem } = broadsheetContent;

  return (
    <section id="dashboard-memory" className="scroll-mt-14 border-b border-border">
      <div className="broadsheet-beat-plate min-w-0 flex flex-col justify-center py-20 md:py-24">
        {/* 12-Column Architectural Header */}
      <div className="w-full min-w-0 grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 pb-12">
        <div className="col-span-12 md:col-span-3">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary flex items-center gap-2">
            {immuneSystem.kicker}
          </span>
        </div>
        <div className="col-span-12 md:col-span-7 md:pr-8">
          <h2 className="font-heading text-4xl sm:text-5xl lg:text-6xl font-medium text-text tracking-tight leading-[1.1] mb-6">
            {immuneSystem.headline}
          </h2>
          <p className="font-sans text-lg md:text-xl text-text-muted leading-relaxed font-normal max-w-2xl">
            {immuneSystem.lead}
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-muted">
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
        <div className="col-span-12 md:col-span-2 mt-8 md:mt-0 md:pl-8 md:border-l md:border-border flex flex-col justify-between">
          <span className="font-mono text-xs text-text-muted uppercase tracking-wider">{immuneSystem.calloutLabel}</span>
          <div className="font-mono text-2xl font-bold text-primary mt-3 leading-none">
            {immuneSystem.calloutValue}
          </div>
          <span className="font-mono text-xs text-text-muted mt-3 leading-snug">
            {immuneSystem.calloutNote}
          </span>
        </div>
      </div>

      {/* Two-Column Deep-Dive: Open Architecture Narrative & Unboxed Dashboard UI */}
      <div className="w-full min-w-0 mt-8 pt-10 border-t border-border grid grid-cols-12 gap-x-0 lg:gap-x-16 gap-y-12 items-start">
        {/* Left Column (cols 1–6) */}
        <div className="col-span-12 lg:col-span-6 min-w-0 flex flex-col gap-7">
          <div className="space-y-2.5">
            <div className="flex items-center gap-2 text-xs font-mono text-primary font-bold uppercase tracking-wider">
              <Bookmark className="w-3.5 h-3.5" /> {immuneSystem.narrative[0].heading}
            </div>
            <p className="font-sans text-sm text-text leading-relaxed">
              {immuneSystem.narrative[0].body}
            </p>
          </div>

          {/* Open Code Specimen (No Card Container) */}
          <div className="border-l-2 border-primary/60 pl-6 py-2 font-mono text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-border/40 text-[11px] text-text-muted mb-3">
              <span className="flex items-center gap-1.5 text-text font-semibold">
                <GitCommit className="w-3.5 h-3.5 text-primary" /> Persistent Agent Memory :: Observation
              </span>
              <span className="text-warning font-semibold">[STALE]</span>
            </div>
            <pre className="text-xs text-text-muted leading-relaxed overflow-x-auto font-mono">
              <code>{`// Observation linked to scheduler.py:L142
[OBSERVATION] "Cloud Ollama worker backoff limit set to 8 concurrent slots."
[STATUS] STALE (scheduler.py modified in commit a060b64)
[PROMPT] Agent warned to re-evaluate scheduler.py before relying on this observation.`}</code>
            </pre>
          </div>

          <div className="space-y-2.5 pt-5 border-t border-border/50">
            <div className="flex items-center gap-2 text-xs font-mono text-primary font-bold uppercase tracking-wider">
              <ShieldAlert className="w-3.5 h-3.5" /> {immuneSystem.narrative[1].heading}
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

        {/* Right Column: Dashboard UI (cols 7–12) */}
        <div className="col-span-12 lg:col-span-6 min-w-0">
          <div className="pb-3 mb-3 border-b border-border font-mono text-xs text-text font-semibold">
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

          <div className="pt-3 font-mono text-[11px] text-text-muted">
            <span>{immuneSystem.dashboardCaption}</span>
          </div>
        </div>
      </div>
      </div>

      {/* Context Scaling (1M vs. 4M) & Swarm Partitioning */}
      <EnrichmentScalingLedger />
    </section>
  );
}
