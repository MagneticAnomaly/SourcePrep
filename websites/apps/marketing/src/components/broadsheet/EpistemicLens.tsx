"use client";

import { broadsheetContent } from '@/config/broadsheetContent';
import { ArrowRight, Check, X } from 'lucide-react';
import { QueryContextLedger } from './QueryContextLedger';

export function EpistemicLens() {
  const { mechanism } = broadsheetContent;
  const { comparison } = mechanism;

  return (
    <section id="code-graph" className="scroll-mt-14 border-b border-border pt-16 md:pt-24 pb-20 md:pb-28">
      {/* 12-Column Architectural Header */}
      <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 pb-12">
        <div className="col-span-12 md:col-span-3">
          <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary flex items-center gap-2">
            {mechanism.kicker}
          </span>
        </div>
        <div className="col-span-12 md:col-span-7 md:pr-8">
          <h2 className="font-heading text-4xl sm:text-5xl lg:text-6xl font-medium text-text tracking-tight leading-[1.1] mb-6">
            {mechanism.headline}
          </h2>
          <p className="font-sans text-lg md:text-xl text-text-muted leading-relaxed font-normal max-w-2xl">
            {mechanism.lead}
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-muted">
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
        <div className="col-span-12 md:col-span-2 mt-8 md:mt-0 md:pl-8 md:border-l md:border-border flex flex-col justify-between">
          <span className="font-mono text-xs text-text-muted uppercase tracking-wider">{mechanism.calloutLabel}</span>
          <div className="font-mono text-3xl sm:text-4xl font-bold text-primary mt-3 leading-none">
            {mechanism.calloutValue}
          </div>
          <span className="font-mono text-xs text-text-muted mt-3 leading-snug">
            {mechanism.calloutNote}
          </span>
        </div>
      </div>

      {/* The Epistemic Contrast: Open Architectural Columns (No Card Boxes, No Bullet Walls) */}
      <div className="mt-8 pt-10 border-t border-border">
        <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-12">
          {/* Column 1: Editorial Context (cols 1–3) */}
          <div className="col-span-12 md:col-span-3">
            <span className="font-mono text-xs text-text-muted uppercase tracking-wider block mb-3 font-semibold">
              {mechanism.contrastHeading}
            </span>
            <p className="font-sans text-sm text-text-muted leading-relaxed">
              {mechanism.contrastNote}
            </p>
          </div>

          {/* Column 2: Naive Grep */}
          <div className="col-span-12 md:col-span-4 md:border-l md:border-border md:pl-8 lg:pl-10">
            <div className="pb-3 border-b border-border/50 font-mono text-xs">
              <span className="text-text-muted uppercase tracking-wider flex items-center gap-1.5">
                <X className="w-3.5 h-3.5 text-error" /> {comparison.naive.badge}
              </span>
            </div>

            <h3 className="font-heading text-xl font-medium text-text mt-5 mb-4">
              {comparison.naive.title}
            </h3>

            <div className="grid grid-cols-2 gap-4 py-3 mb-5 border-y border-border/30 font-mono text-xs">
              <div>
                <span className="text-text-muted block text-[10px] uppercase tracking-wider mb-0.5">{comparison.naive.statA.label}</span>
                <span className="text-text font-semibold">{comparison.naive.statA.value}</span>
              </div>
              <div>
                <span className="text-text-muted block text-[10px] uppercase tracking-wider mb-0.5">{comparison.naive.statB.label}</span>
                <span className="text-error font-bold">{comparison.naive.statB.value}</span>
              </div>
            </div>

            <p className="font-sans text-sm text-text-muted leading-relaxed">
              {comparison.naive.summary}
            </p>
          </div>

          {/* Column 3: SourcePrep Structural Code Graph */}
          <div className="col-span-12 md:col-span-5 md:border-l md:border-border md:pl-8 lg:pl-10">
            <div className="pb-3 border-b border-primary/40 font-mono text-xs">
              <span className="text-primary font-semibold uppercase tracking-wider flex items-center gap-1.5">
                <Check className="w-3.5 h-3.5 text-primary" /> {comparison.epistemic.badge}
              </span>
            </div>

            <h3 className="font-heading text-xl font-medium text-text mt-5 mb-4">
              {comparison.epistemic.title}
            </h3>

            <div className="grid grid-cols-2 gap-4 py-3 mb-5 border-y border-primary/20 font-mono text-xs">
              <div>
                <span className="text-text-muted block text-[10px] uppercase tracking-wider mb-0.5">{comparison.epistemic.statA.label}</span>
                <span className="text-primary font-bold">{comparison.epistemic.statA.value}</span>
              </div>
              <div>
                <span className="text-text-muted block text-[10px] uppercase tracking-wider mb-0.5">{comparison.epistemic.statB.label}</span>
                <span className="text-primary font-bold">{comparison.epistemic.statB.value}</span>
              </div>
            </div>

            <p className="font-sans text-sm text-text leading-relaxed mb-4">
              {comparison.epistemic.summary}
            </p>

            <div className="flex flex-wrap gap-x-5 gap-y-1 font-mono text-xs">
              {comparison.epistemic.links.map((link) => (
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
        </div>
      </div>

      {/* Expected Query Context Comparison across Repo Scales */}
      <QueryContextLedger />
    </section>
  );
}
