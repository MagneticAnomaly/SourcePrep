"use client";

import {
  QUERY_CONTEXT_META,
  QUERY_CONTEXT_ROWS,
  QUERY_CONTEXT_SCALE_MAX,
} from '@/config/contextVizData';
import { broadsheetContent } from '@/config/broadsheetContent';
import { ArrowRight } from 'lucide-react';

function toPct(tokens: number): string {
  const pct = Math.min(100, (tokens / QUERY_CONTEXT_SCALE_MAX) * 100);
  return `${pct.toFixed(2)}%`;
}

export function QueryContextLedger() {
  return (
    <div
      className="mt-2 md:mt-4 pt-2 md:pt-8 md:border-t md:border-border grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8"
      aria-label="Expected codebase context per coding query across repository sizes"
    >
      {/* Left Rail (cols 1–3) */}
      <div className="col-span-12 md:col-span-3 min-w-0 flex flex-col justify-between gap-8">
        <div>
          <span className="font-mono text-xs text-text-muted uppercase tracking-wider block mb-3 font-semibold">
            {QUERY_CONTEXT_META.kicker}
          </span>
          <p className="font-sans text-sm text-text-muted leading-relaxed">
            {QUERY_CONTEXT_META.description}
          </p>
        </div>

        <dl className="space-y-3 pt-6 border-t border-border/40 font-sans text-xs text-text-muted">
          <div className="flex items-center gap-3">
            <dt className="sr-only">Whole-file read rule</dt>
            <span aria-hidden="true" className="w-6 h-[3px] bg-text-muted/50 shrink-0 rounded-none" />
            <dd className="leading-snug">{QUERY_CONTEXT_META.legend.naive}</dd>
          </div>
          <div className="flex items-center gap-3">
            <dt className="sr-only">Direct SourcePrep context rule</dt>
            <span aria-hidden="true" className="w-6 h-1 bg-primary shrink-0 rounded-none" />
            <dd className="text-text leading-snug">{QUERY_CONTEXT_META.legend.direct}</dd>
          </div>
          <div className="flex items-center gap-3">
            <dt className="sr-only">LOD signature rule</dt>
            <span aria-hidden="true" className="w-6 h-1 bg-primary/40 shrink-0 rounded-none" />
            <dd className="leading-snug">{QUERY_CONTEXT_META.legend.signatures}</dd>
          </div>
        </dl>

        <div className="pt-4 border-t border-border/40 flex flex-wrap gap-x-4 gap-y-1 font-mono text-xs">
          {broadsheetContent.mechanism.ledgerLinks.map((link) => (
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

      {/* Right Stage (cols 4–12) */}
      <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-12">
        <div className="pb-3 mb-4 border-b border-border/40 flex items-baseline justify-between gap-4 font-mono text-[11px] uppercase tracking-wider text-text-muted">
          <span>Example codebases</span>
          <span>Prompt reduction</span>
        </div>

        <div className="divide-y divide-border/40">
          {QUERY_CONTEXT_ROWS.map((row) => (
            <div key={row.id} className="py-5 md:py-6 first:pt-0 last:pb-5">
              {/* Row Header */}
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 mb-5">
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 min-w-0">
                  <span className="font-mono text-xs text-text-muted">Example:</span>
                  <h3 className="font-heading text-xl font-medium text-text">{row.archetype}</h3>
                  <span className="font-sans text-sm text-text-muted">{row.humanScale}</span>
                </div>
                <span className="font-mono text-sm font-semibold text-primary tabular-nums whitespace-nowrap">
                  {row.compressionLabel}
                </span>
              </div>

              {/* Architectural Horizontal Data Rules */}
              <div
                className="space-y-3.5"
                role="img"
                aria-label={`Example codebase (${row.archetype}): whole-file reads ${row.naiveLabel} versus SourcePrep ${row.prepTotalLabel}, ${row.compressionLabel}`}
              >
                <div className="grid grid-cols-12 items-center gap-x-4">
                  <span className="col-span-4 sm:col-span-3 font-sans text-xs text-text-muted whitespace-nowrap">
                    Whole-file reads
                  </span>
                  <div className="col-span-5 sm:col-span-7 h-[3px] bg-border/25 rounded-none overflow-hidden">
                    <div
                      className="h-full bg-text-muted/50 rounded-none"
                      style={{ width: toPct(row.naiveTokens) }}
                    />
                  </div>
                  <span className="col-span-3 sm:col-span-2 text-right font-mono text-xs text-text-muted tabular-nums whitespace-nowrap">
                    {row.naiveLabel}
                  </span>
                </div>

                <div className="grid grid-cols-12 items-center gap-x-4">
                  <span className="col-span-4 sm:col-span-3 font-sans text-xs font-medium text-text whitespace-nowrap">
                    SourcePrep
                  </span>
                  <div className="col-span-5 sm:col-span-7 h-1 bg-border/25 rounded-none overflow-hidden flex gap-[2px]">
                    <div
                      className="h-full bg-primary min-w-[6px] rounded-none"
                      style={{ width: toPct(row.prepDirectTokens) }}
                    />
                    <div
                      className="h-full bg-primary/40 min-w-[5px] rounded-none"
                      style={{ width: toPct(row.prepSignatureTokens) }}
                    />
                  </div>
                  <span className="col-span-3 sm:col-span-2 text-right font-mono text-xs font-semibold text-primary tabular-nums whitespace-nowrap">
                    {row.prepTotalLabel}
                  </span>
                </div>
              </div>

              {/* Quiet Single-Line Caption */}
              <div className="mt-3.5 grid grid-cols-12 gap-x-4">
                <div className="col-span-12 sm:col-start-4 sm:col-span-9 font-sans text-xs text-text-muted flex flex-wrap justify-between gap-x-4 gap-y-1 leading-relaxed">
                  <span>{row.prepDetail}</span>
                  <span className="text-text-muted/80">
                    vs. {row.naiveDetail} ({row.repoTokens})
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>

        <p className="pt-5 border-t border-border/40 font-sans text-xs text-text-muted leading-relaxed">
          {QUERY_CONTEXT_META.footnote}
        </p>
      </div>
    </div>
  );
}
