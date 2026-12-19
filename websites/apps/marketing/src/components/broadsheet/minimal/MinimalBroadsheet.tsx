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
import {
  BAND_DETAILS,
  BAND_DETAILS_COLLAPSIBLE,
  BAND_MAIN,
  BAND_SECTION,
  BAND_SECTION_RULED,
  EXHIBIT_GRID,
  EXHIBIT_STAGE,
  ExhibitRail,
} from './RefLinks';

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
      <section id={codeGraph.id} className={BAND_SECTION_RULED}>
        <div className={BAND_MAIN}>
          <ChapterHeader chapter={codeGraph} calloutTone="primary" />
        </div>
        <div className={BAND_DETAILS_COLLAPSIBLE}>
          <MobileCollapsibleDetails
            flush
            openLabel="Compare prompt size vs. grep"
            closeLabel="Hide prompt comparison"
          >
            <MinimalContextLedger />
          </MobileCollapsibleDetails>
        </div>
      </section>

      {/* 02 — Background MCP, with the live Claude Desktop demo */}
      <section id={backgroundMcp.id} className={BAND_SECTION_RULED}>
        <div className={BAND_MAIN}>
          <ChapterHeader chapter={backgroundMcp} />
        </div>
        <div className={BAND_DETAILS_COLLAPSIBLE}>
          <MobileCollapsibleDetails
            flush
            openLabel="Watch Claude Desktop demo"
            closeLabel="Hide Claude Desktop demo"
          >
            <div className={EXHIBIT_GRID}>
              <ExhibitRail rail={demoRail} />
              <div className={EXHIBIT_STAGE}>
                <AnimatedDesktop scripts={claudeDesktopFeaturedDemos} className="w-full" />
              </div>
            </div>
          </MobileCollapsibleDetails>
        </div>
      </section>

      {/* 03 — Dashboard and agent memory, with the dashboard screenshot */}
      <section id={dashboardMemory.id} className={BAND_SECTION_RULED}>
        <div className={BAND_MAIN}>
          <ChapterHeader chapter={dashboardMemory} calloutTone="primary" />
        </div>
        <div className={BAND_DETAILS_COLLAPSIBLE}>
          <MobileCollapsibleDetails
            flush
            openLabel="View the dashboard"
            closeLabel="Hide the dashboard"
          >
            <div className={EXHIBIT_GRID}>
              <ExhibitRail rail={dashboardRail} />
              <div className={EXHIBIT_STAGE}>
                <div className="border border-border overflow-hidden bg-background">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={dashboard.image} alt={dashboard.alt} className="w-full h-auto block" />
                </div>
              </div>
            </div>
          </MobileCollapsibleDetails>
        </div>
      </section>

      {/* 04 — Models, clients, license, then the ask */}
      <section id={install.id} className={BAND_SECTION}>
        <div className={BAND_MAIN}>
          <ChapterHeader chapter={install} />
        </div>

        <div
          className={`${BAND_DETAILS} grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-6 items-start`}
        >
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
