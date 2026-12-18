"use client";

import Link from 'next/link';
import { Button } from '@prep/ui';
import { GITHUB_REPO_URL } from "@/lib/links";
import { IS_BETA_MODE } from '@/lib/beta';

const isDev = process.env.NODE_ENV !== 'production';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-6 py-16">
        <Link href="/" className="text-sm text-text-muted hover:text-text transition-colors">
          ← Home
        </Link>

        <div className="mt-12 text-center max-w-3xl mx-auto">
          {IS_BETA_MODE && (
            <div className="mb-6 inline-flex items-center rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-sm font-medium text-primary">
              <span className="relative flex h-2 w-2 mr-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-primary opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2 w-2 bg-primary"></span>
              </span>
              SourcePrep is in closed beta.
            </div>
          )}
          <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">
            Pricing
          </h1>
          <p className="mt-6 text-xl text-text-muted leading-relaxed">
            SourcePrep is free and open source under Apache 2.0. Paid tiers add
            signed desktop installers, team sync, and support. Indexing runs locally
            on your machine unless you connect a cloud model.
          </p>
        </div>

        {/* Pricing grid */}
        <div className="mt-12 grid gap-6 sm:grid-cols-2">
          {/* Open Source */}
          <div className="rounded-xl border border-border bg-surface p-6 flex flex-col">
            <div className="text-sm font-semibold text-text-muted uppercase tracking-wide">Open Source</div>
            <div className="mt-3">
              <span className="text-4xl font-bold">$0</span>
              <span className="text-text-muted ml-1">forever</span>
            </div>
            <p className="mt-3 text-sm text-text-muted">
              The full single-user product under Apache 2.0.
            </p>
            <ul className="mt-6 space-y-3 text-sm flex-1">
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Engine, daemon, CLI, MCP server, dashboard, and VS Code extension</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Unlimited projects</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Local Ollama or BYOK cloud APIs</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Build from source on GitHub</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Community support on GitHub</span>
              </li>
            </ul>
            <Button asChild variant="outline" className="mt-6 w-full">
              {IS_BETA_MODE ? (
                <a href="mailto:support@sourceprep.io?subject=SourcePrep%20Beta%20Access%20Request%20-%20Open%20Source">Request Beta Access</a>
              ) : (
                <a href={GITHUB_REPO_URL}>View on GitHub</a>
              )}
            </Button>
          </div>

          {/* Pro — highlighted */}
          <div className="rounded-xl border-2 border-primary bg-gradient-to-br from-primary/5 to-transparent p-6 flex flex-col relative">
            <div className="absolute -top-3 right-4 bg-primary text-background text-xs font-bold px-3 py-1 rounded-full">
              Coming Soon
            </div>
            <div className="text-sm font-semibold text-primary uppercase tracking-wide">Pro</div>
            <div className="mt-3">
              <span className="text-4xl font-bold">$29</span>
              <span className="text-text-muted ml-1">one-time</span>
            </div>
            <p className="mt-3 text-sm text-text-muted">
              Signed desktop installers, automatic updates, and email support.
            </p>
            <ul className="mt-6 space-y-3 text-sm flex-1">
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Signed, notarized installers for macOS and Windows</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>12 months of automatic updates included (~$15/yr optional after)</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Pay what you want above $29</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Email support (5-business-day response)</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-text-subtle mt-0.5">&#8594;</span>
                <span className="text-text-muted">Building from source stays free.</span>
              </li>
            </ul>
            <Button asChild className="mt-6 w-full">
              <a href="mailto:support@sourceprep.io?subject=Pro%20notify">Get notified</a>
            </Button>
          </div>
        </div>

        {/* Team + Enterprise row */}
        <div className="mt-8 grid gap-6 sm:grid-cols-2">
          <div className="rounded-xl border border-border bg-surface p-6">
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold text-text-muted uppercase tracking-wide">Teams</div>
              <div className="text-lg font-semibold text-text-muted">Coming soon</div>
            </div>
            <p className="mt-3 text-sm text-text-muted">
              Build the index once in CI/CD so every developer starts with fresh context and only enriches local edits.
            </p>
            <ul className="mt-4 space-y-2 text-sm">
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span><strong>Everything in Pro</strong></span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Shared, always-fresh index per repo via CI/CD</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>S3-compatible storage (Cloudflare R2, AWS S3, MinIO)</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Local delta sync for uncommitted changes</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Priority support</span>
              </li>
            </ul>
            <div className="mt-4 flex items-center gap-3">
              <Button asChild variant="outline">
                <a href="mailto:support@sourceprep.io?subject=Teams%20waitlist">Join the waitlist</a>
              </Button>
              <a href={`${DOCS_URL}/guides/team-sync`} className="text-xs text-primary hover:underline">
                Setup guide &rarr;
              </a>
            </div>
          </div>

          <div className="rounded-xl border border-border bg-surface p-6">
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold text-text-muted uppercase tracking-wide">Enterprise</div>
              <div className="text-lg font-semibold text-text-muted">Coming soon</div>
            </div>
            <p className="mt-3 text-sm text-text-muted">
              Deploy inside your own VPC or air-gapped network with centralized access controls.
            </p>
            <ul className="mt-4 space-y-2 text-sm">
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span><strong>Everything in Teams</strong></span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>SSO (Google, Okta, Microsoft Entra)</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Role-based access and audit logs</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Air-gapped deployment</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Dedicated contact, rollout assistance, and monthly office hours</span>
              </li>
            </ul>
            <div className="mt-4 flex items-center gap-3">
              <Button asChild variant="outline">
                <a href="mailto:support@sourceprep.io?subject=Enterprise">Talk to us</a>
              </Button>
              <a href={`${DOCS_URL}/guides/enterprise-deploy`} className="text-xs text-primary hover:underline">
                Deployment guide &rarr;
              </a>
            </div>
          </div>
        </div>

        {/* How Team Sync Works */}
        <div className="mt-16 max-w-3xl mx-auto">
          <h2 className="text-2xl font-bold text-center">How Team Sync Works</h2>
          <p className="mt-4 text-text-muted text-center">
            Planned for Teams and Enterprise. Build the index once in CI/CD and sync it to every developer.
          </p>
          <div className="mt-8 grid gap-6 sm:grid-cols-3">
            <div className="text-center">
              <div className="text-3xl">1</div>
              <p className="mt-2 font-semibold">Build once</p>
              <p className="mt-1 text-sm text-text-muted">
                A headless CI/CD job runs after merges to <code className="text-xs bg-surface-raised px-1 py-0.5 rounded">main</code> and builds the graph, embeddings, and summaries.
              </p>
            </div>
            <div className="text-center">
              <div className="text-3xl">2</div>
              <p className="mt-2 font-semibold">Store centrally</p>
              <p className="mt-1 text-sm text-text-muted">
                Artifacts upload to your S3-compatible bucket (Cloudflare R2, AWS S3, or MinIO).
              </p>
            </div>
            <div className="text-center">
              <div className="text-3xl">3</div>
              <p className="mt-2 font-semibold">Sync locally</p>
              <p className="mt-1 text-sm text-text-muted">
                Each developer downloads the latest baseline on startup and only enriches local edits.
              </p>
            </div>
          </div>
          <p className="mt-6 text-center text-xs text-text-muted">
            Synced index artifacts include source content by default; strip-source-content mode for headless CI is planned.
          </p>
        </div>

        <hr className="mt-16 border-border" />

        {/* Trust strip */}
        <div className="mt-16 text-center space-y-4">
          <h2 className="text-xl font-semibold">Every plan includes</h2>
          <div className="flex flex-wrap justify-center gap-x-8 gap-y-2 text-sm text-text-muted">
            <span>Local-first indexing</span>
            <span>Local Ollama or BYOK cloud APIs</span>
            <span>macOS, Windows &amp; Linux</span>
            <span>MCP integration</span>
          </div>
        </div>

        <div className="mt-10 flex flex-wrap justify-center gap-3">
          <Button asChild variant="outline">
            <a href="/security">Security &amp; Privacy</a>
          </Button>
          <Button asChild variant="outline">
            <a href="/support">Contact</a>
          </Button>
        </div>

        <p className="mt-8 text-center text-xs text-text-muted max-w-lg mx-auto">
          All prices in USD.
        </p>
      </div>
    </div>
  );
}
