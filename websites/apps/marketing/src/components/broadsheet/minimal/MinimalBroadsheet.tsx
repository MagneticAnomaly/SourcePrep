"use client";

import Link from 'next/link';
import { AnimatedDesktop, claudeDesktopFeaturedDemos } from '@prep/ui';
import { ArrowRight } from 'lucide-react';
import { DOCS_URL } from '@/config/broadsheetContent';
import { minimalContent } from '@/config/minimalContent';
import { IS_BETA_MODE } from '@/lib/beta';
import { MobileCollapsibleDetails } from '../MobileCollapsibleDetails';
import { ChapterHeader } from './ChapterHeader';
import { MinimalContextLedger } from './MinimalContextLedger';
import { ExhibitRail } from './RefLinks';

const SECTION = 'scroll-mt-14 py-14 md:py-24 lg:py-28';
const SECTION_RULED = `${SECTION} border-b border-border`;

/**
 * A chapter's one exhibit: a narrow rail (cols 1–3) with a note and its
 * references, and the exhibit itself in the stage (cols 4–12), divided by the
 * same hairline as the prompt-size chart. Below `lg` the rail stacks on top.
 */
const EXHIBIT_ROW =
  'w-full min-w-0 md:mt-4 md:pt-8 md:border-t md:border-border grid grid-cols-12 gap-x-0 lg:gap-x-12 gap-y-6';
const EXHIBIT_STAGE = 'col-span-12 lg:col-span-9 min-w-0 lg:border-l lg:border-border lg:pl-12';

const STRIP_LINK = 'text-primary hover:underline font-medium';

/**
 * The minimalist homepage body: the four chapters of `YaleBroadsheet`, each
 * reduced to its header and one piece of evidence (the prompt-size chart, the
 * Claude Desktop demo, the dashboard screenshot, then the install strip).
 */
export function MinimalBroadsheet() {
  const {
    codeGraph,
    backgroundMcp,
    dashboardMemory,
    install,
    demoRail,
    dashboardRail,
    dashboard,
    getStarted,
  } = minimalContent;

  return (
    <div className="flex flex-col">
      {/* 01 — Code graph vs. text search, with the prompt-size chart */}
      <section id={codeGraph.id} className={SECTION_RULED}>
        <ChapterHeader chapter={codeGraph} calloutTone="primary" />
        <MobileCollapsibleDetails
          openLabel="Compare prompt size vs. grep"
          closeLabel="Hide prompt comparison"
        >
          <MinimalContextLedger />
        </MobileCollapsibleDetails>
      </section>

      {/* 02 — Background MCP, with the live Claude Desktop demo */}
      <section id={backgroundMcp.id} className={SECTION_RULED}>
        <ChapterHeader chapter={backgroundMcp} />
        <MobileCollapsibleDetails
          openLabel="Watch Claude Desktop demo"
          closeLabel="Hide Claude Desktop demo"
        >
          <div className={EXHIBIT_ROW}>
            <ExhibitRail rail={demoRail} />
            <div className={EXHIBIT_STAGE}>
              <AnimatedDesktop scripts={claudeDesktopFeaturedDemos} className="w-full" />
            </div>
          </div>
        </MobileCollapsibleDetails>
      </section>

      {/* 03 — Dashboard and agent memory, with the dashboard screenshot */}
      <section id={dashboardMemory.id} className={SECTION_RULED}>
        <ChapterHeader chapter={dashboardMemory} calloutTone="primary" />
        <MobileCollapsibleDetails openLabel="View the dashboard" closeLabel="Hide the dashboard">
          <div className={EXHIBIT_ROW}>
            <ExhibitRail rail={dashboardRail} />
            <div className={EXHIBIT_STAGE}>
              <div className="border border-border overflow-hidden bg-background">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={dashboard.image} alt={dashboard.alt} className="w-full h-auto block" />
              </div>
            </div>
          </div>
        </MobileCollapsibleDetails>
      </section>

      {/* 04 — Models, clients, license, then the ask */}
      <section id={install.id} className={SECTION}>
        <ChapterHeader chapter={install} />

        <div className="mt-8 pt-8 md:mt-4 md:pt-10 border-t border-border grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-6 items-start">
          <div className="col-span-12 md:col-span-3">
            <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary block mb-1.5">
              {getStarted.label}
            </span>
            <p className="font-sans text-xs text-text-muted leading-relaxed">{getStarted.note}</p>
          </div>

          <div className="col-span-12 md:col-span-9 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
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

            <div className="font-sans text-xs flex flex-wrap gap-x-6 gap-y-2">
              {getStarted.links.map((link) =>
                link.href.startsWith('/') ? (
                  <Link key={link.label} href={link.href} className={STRIP_LINK}>
                    {link.label} &rarr;
                  </Link>
                ) : (
                  <a
                    key={link.label}
                    href={link.href}
                    className={STRIP_LINK}
                    {...(link.newTab ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
                  >
                    {link.label} &rarr;
                  </a>
                ),
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
