"use client";

import Link from 'next/link';
import { ArrowRight } from 'lucide-react';
import { GITHUB_REPO_URL } from '@/lib/links';

const isDev = process.env.NODE_ENV !== 'production';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text selection:bg-primary/20">
      <div className="mx-auto max-w-5xl px-4 sm:px-6 lg:px-8 py-14 md:py-20">
        <div className="mb-10">
          <Link
            href="/"
            className="font-mono text-xs uppercase tracking-wider text-text-muted hover:text-primary transition-colors"
          >
            &larr; Home
          </Link>
        </div>

        {/* Broadsheet Header */}
        <div className="grid grid-cols-12 gap-x-8 pb-12 border-b border-border">
          <div className="col-span-12 md:col-span-3 mb-4 md:mb-0">
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary">
              SUPPORT
            </span>
          </div>
          <div className="col-span-12 md:col-span-9">
            <h1 className="font-heading text-4xl sm:text-5xl font-medium tracking-tight text-text leading-[1.1] mb-4">
              Support
            </h1>
            <p className="font-sans text-lg text-text-muted max-w-2xl leading-relaxed">
              Community support on GitHub is open to everyone. Paid plans add direct channels with
              defined response targets.
            </p>
          </div>
        </div>

        {/* Open 2-Column Hairline Grid (No Cards) */}
        <div className="grid grid-cols-1 md:grid-cols-2 border-b border-border">
          {/* Docs */}
          <section className="py-10 md:pr-10 border-b border-border/60 flex flex-col justify-between gap-6">
            <div>
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-2">
                DOCS
              </span>
              <h2 className="font-heading text-2xl font-medium text-text mb-3">Documentation</h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                Browse installation steps, MCP editor setup, architecture guides, and parameter
                references.
              </p>
            </div>
            <div>
              <a
                href={DOCS_URL}
                className="inline-flex items-center gap-2 rounded-none border border-border px-5 py-2.5 text-sm font-medium text-text hover:bg-surface transition-colors"
              >
                View Docs <ArrowRight className="w-4 h-4" />
              </a>
            </div>
          </section>

          {/* Open Source Community */}
          <section className="py-10 md:pl-10 md:border-l md:border-border border-b border-border/60 flex flex-col justify-between gap-6">
            <div>
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-2">
                OPEN SOURCE
              </span>
              <h2 className="font-heading text-2xl font-medium text-text mb-3">
                Community Support
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                Ask setup questions in GitHub Discussions or report reproducible bugs in Issues.
                Responses are best-effort from the maintainer and community.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <a
                href={`${GITHUB_REPO_URL}/discussions`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-none border border-border px-5 py-2.5 text-sm font-medium text-text hover:bg-surface transition-colors"
              >
                Discussions
              </a>
              <a
                href={`${GITHUB_REPO_URL}/issues`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-none border border-border px-5 py-2.5 text-sm font-medium text-text hover:bg-surface transition-colors"
              >
                Issues
              </a>
            </div>
          </section>

          {/* Paid Plans */}
          <section className="py-10 md:pr-10 border-b md:border-b-0 border-border/60 flex flex-col justify-between gap-6">
            <div>
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-2">
                PAID PLANS
              </span>
              <h2 className="font-heading text-2xl font-medium text-text mb-3">
                Paid Plan Support
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-4">
                Paid plans are coming soon, each with a direct support channel:
              </p>
              <ul className="font-sans text-sm text-text-muted space-y-2 leading-relaxed">
                <li>
                  <strong className="text-text font-semibold">Pro</strong> — email support,
                  5-business-day response target
                </li>
                <li>
                  <strong className="text-text font-semibold">Teams</strong> — private channel plus
                  email, 2-business-day response target
                </li>
                <li>
                  <strong className="text-text font-semibold">Enterprise</strong> — dedicated
                  channel and monthly office hours, negotiated response target
                </li>
              </ul>
            </div>
            <div>
              <a
                href="mailto:support@sourceprep.io?subject=Paid%20plans"
                className="inline-flex items-center gap-2 rounded-none bg-primary px-5 py-2.5 text-sm font-semibold text-background hover:bg-primary-hover transition-colors"
              >
                Ask about paid plans <ArrowRight className="w-4 h-4" />
              </a>
            </div>
          </section>

          {/* Security & Billing */}
          <section className="py-10 md:pl-10 md:border-l md:border-border flex flex-col justify-between gap-6">
            <div>
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-2">
                SECURITY &amp; BILLING
              </span>
              <h2 className="font-heading text-2xl font-medium text-text mb-3">
                Security &amp; Billing
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                Direct mailboxes for vulnerability disclosures, license recovery, and legal or
                billing questions.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <a
                href="mailto:security@sourceprep.io"
                className="inline-flex items-center gap-2 rounded-none border border-border px-5 py-2.5 text-sm font-medium text-text hover:bg-surface transition-colors"
              >
                security@sourceprep.io
              </a>
              <a
                href="mailto:billing@sourceprep.io"
                className="inline-flex items-center gap-2 rounded-none border border-border px-5 py-2.5 text-sm font-medium text-text hover:bg-surface transition-colors"
              >
                billing@sourceprep.io
              </a>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
