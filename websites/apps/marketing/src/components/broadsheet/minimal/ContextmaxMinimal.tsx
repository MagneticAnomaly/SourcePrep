"use client";

import Link from 'next/link';
import { AnimatedDesktop, claudeDesktopDemo } from '@prep/ui';
import { ArrowRight } from 'lucide-react';
import type { ContextmaxMinimalContent } from '@/config/contextmaxMinimalContent';
import { MobileCollapsibleDetails } from '../MobileCollapsibleDetails';
import { ChapterHeader } from './ChapterHeader';
import { ContextmaxWindowChart } from './ContextmaxWindowChart';
import { EXHIBIT_GRID, EXHIBIT_STAGE, ExhibitRail } from './RefLinks';

const SECTION = 'scroll-mt-14';
const SECTION_RULED = `${SECTION} border-b border-border`;
const BAND_MAIN = 'cm-band-main';
const BAND_DETAILS = 'cm-band-details border-t border-border';

const CTA_PRIMARY =
  'inline-flex items-center justify-center gap-2 rounded-none bg-primary font-semibold text-background hover:bg-primary-hover transition-colors whitespace-nowrap';
const CTA_SECONDARY =
  'inline-flex items-center justify-center gap-2 rounded-none border border-border bg-background font-medium text-text hover:bg-surface hover:border-primary transition-colors whitespace-nowrap';
const STRIP_LINK = 'text-primary hover:underline font-medium';

const NEW_TAB = { target: '_blank', rel: 'noopener noreferrer' } as const;

/**
 * The SubQ Savant showcase (`/contextmax`).
 *
 * Four chapters under the hero plate: each is a headline, one lead, its
 * references and one figure. Two chapters keep an exhibit, the audit request
 * at three window sizes and the Claude Desktop demo.
 *
 * `ContextmaxShowcase` is the longer page this replaced, kept as legacy and
 * not routed. It has the same plate and grid, and adds a telemetry table,
 * output tabs and reproduce snippets.
 *
 * The copy arrives as a prop from the route, which builds it on the server
 * from `contextmaxData.json`, so the data file is not sent to the browser.
 */
export function ContextmaxMinimal({ content }: { content: ContextmaxMinimalContent }) {
  const { hero, wholeCodebase, windowChart, mcp, demoRail, pipeline, runIt, closing } = content;

  return (
    <div className="contextmax-page min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Hero Plate */}
        <section
          aria-labelledby="contextmax-hero-title"
          className="cm-hero border-b border-border"
        >
          <div className="cm-hero-eyebrow flex flex-wrap items-center justify-between gap-4">
            <Link
              href="/"
              className="font-mono text-xs uppercase tracking-wider text-text-muted hover:text-primary transition-colors"
            >
              &larr; {hero.backLabel}
            </Link>
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary">
              {hero.tag}
            </span>
          </div>

          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-10 items-start">
            <div className="col-span-12 lg:col-span-7 min-w-0">
              <h1
                id="contextmax-hero-title"
                className="font-heading text-[1.6rem] sm:text-3xl lg:text-[2.4rem] font-medium tracking-tight text-text leading-[1.16] max-w-[34ch] [text-wrap:balance] mb-5"
              >
                {hero.headline}
              </h1>
              <p className="font-sans text-base md:text-lg text-text-muted leading-relaxed max-w-2xl mb-7">
                {hero.lead.beforeModel}
                {/* nowrap: the model id has hyphens, and a line break at one
                    would split its box in two. */}
                <code className="whitespace-nowrap font-mono text-[0.9em] text-text bg-surface px-1.5 py-0.5 border border-border">
                  {hero.lead.model}
                </code>
                {hero.lead.afterModel}
              </p>

              <div className="flex flex-wrap items-center gap-3">
                <a href={hero.primaryCta.href} className={`${CTA_PRIMARY} px-4 py-2.5 text-sm`}>
                  {hero.primaryCta.label} <ArrowRight aria-hidden="true" className="w-4 h-4" />
                </a>
                <a
                  href={hero.secondaryCta.href}
                  className={`${CTA_SECONDARY} px-4 py-2.5 text-sm`}
                  {...NEW_TAB}
                >
                  {hero.secondaryCta.label}
                </a>
              </div>
            </div>

            <aside
              aria-label="Measured run ledger"
              className="col-span-12 lg:col-span-5 min-w-0 lg:border-l lg:border-border lg:pl-8"
            >
              <div className="border border-border bg-surface p-6">
                <h2 className="font-heading text-xl font-medium text-text mb-1">
                  {hero.ledger.title}
                </h2>
                <p className="font-mono text-xs text-text-muted mb-5">{hero.ledger.caption}</p>

                <dl className="divide-y divide-border border-t border-border">
                  {hero.ledger.rows.map((row) => (
                    <div
                      key={row.label}
                      className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3"
                    >
                      <dt className="text-xs text-text-muted">{row.label}</dt>
                      <dd className="font-mono text-sm font-bold text-primary tabular-nums">
                        {row.value}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            </aside>
          </div>
        </section>

        {/* 01 — the whole codebase in one request, with the three-window chart */}
        <section id={wholeCodebase.id} className={SECTION_RULED}>
          <div className={BAND_MAIN}>
            <ChapterHeader
              chapter={wholeCodebase}
              calloutTone="primary"
              headlineSize="section"
              padBottom={false}
            />
          </div>
          <div className={BAND_DETAILS}>
            <ContextmaxWindowChart chart={windowChart} />
          </div>
        </section>

        {/* 02 — the local index over MCP, with the Claude Desktop demo */}
        <section id={mcp.id} className={SECTION_RULED}>
          <div className={BAND_MAIN}>
            <ChapterHeader chapter={mcp} headlineSize="section" padBottom={false} />
          </div>
          <div className={`${BAND_DETAILS} cm-band-details-collapsible`}>
            <MobileCollapsibleDetails
              flush
              openLabel="Watch Claude Desktop demo"
              closeLabel="Hide Claude Desktop demo"
            >
              <div className={EXHIBIT_GRID}>
                <ExhibitRail rail={demoRail} />
                <div className={EXHIBIT_STAGE}>
                  <AnimatedDesktop script={claudeDesktopDemo} className="w-full" />
                </div>
              </div>
            </MobileCollapsibleDetails>
          </div>
        </section>

        {/* 03 — the 15-stage build and how it is run against SubQ's limits */}
        <section id={pipeline.id} className={SECTION_RULED}>
          <div className={BAND_MAIN}>
            <ChapterHeader
              chapter={pipeline}
              calloutTone="primary"
              headlineSize="section"
              padBottom={false}
            />
          </div>
        </section>

        {/* 04 — run it yourself, then where to go next */}
        <section id={runIt.id} className={SECTION}>
          <div className={BAND_MAIN}>
            <ChapterHeader chapter={runIt} headlineSize="section" padBottom={false} />
          </div>

          <div
            className={`${BAND_DETAILS} grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-6 items-start`}
          >
            <div className="col-span-12 md:col-span-3">
              <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary block mb-1.5">
                {closing.label}
              </span>
              <p className="font-sans text-xs text-text-muted leading-relaxed">{closing.note}</p>
            </div>

            <div className="col-span-12 md:col-span-9 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
              <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-4">
                <a
                  href={closing.primaryCta.href}
                  className={`${CTA_PRIMARY} px-7 py-3.5 text-sm`}
                  {...NEW_TAB}
                >
                  {closing.primaryCta.label} <ArrowRight aria-hidden="true" className="w-4 h-4" />
                </a>
                <a
                  href={closing.secondaryCta.href}
                  className={`${CTA_SECONDARY} px-7 py-3.5 text-sm`}
                  {...NEW_TAB}
                >
                  {closing.secondaryCta.label} <ArrowRight aria-hidden="true" className="w-4 h-4" />
                </a>
              </div>

              <div className="font-sans text-xs flex flex-wrap gap-x-6 gap-y-2">
                {closing.links.map((link) =>
                  link.href.startsWith('/') ? (
                    <Link key={link.label} href={link.href} className={STRIP_LINK}>
                      {link.label} &rarr;
                    </Link>
                  ) : (
                    <a key={link.label} href={link.href} className={STRIP_LINK}>
                      {link.label} &rarr;
                    </a>
                  ),
                )}
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
