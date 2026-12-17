"use client";

import { Button } from '@prep/ui';
import { GITHUB_REPO_URL } from "@/lib/links";
import { IS_BETA_MODE } from '@/lib/beta';

const isDev = process.env.NODE_ENV !== 'production';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-6 py-16">
        <a href="/" className="text-sm text-text-muted hover:text-text transition-colors">
          ← Home
        </a>

        <div className="mt-12 text-center max-w-3xl mx-auto">
          {IS_BETA_MODE && (
            <div className="mb-6 inline-flex items-center rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-sm font-medium text-primary">
              <span className="relative flex h-2 w-2 mr-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-primary opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2 w-2 bg-primary"></span>
              </span>
              SourcePrep is currently in closed beta. Prices below reflect our upcoming structure.
            </div>
          )}
          <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">
            Simple, honest pricing
          </h1>
          <p className="mt-6 text-xl text-text-muted leading-relaxed">
            The full product is free and open source under Apache 2.0. Paid tiers add
            signed installers, hosted team infrastructure, and support while keeping every
            core capability open source. Indexing runs locally, so your source code stays on
            your machine unless you connect a cloud model.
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
              The full single-user product under Apache 2.0. Unlimited projects, no capability gates.
            </p>
            <ul className="mt-6 space-y-3 text-sm flex-1">
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Full engine, daemon, CLI, MCP server, dashboard, and VS Code extension</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Unlimited projects with full open-source capabilities</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Local-first indexing with local Ollama or BYOK cloud APIs</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Clone from GitHub and build from source</span>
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
            <div className="text-sm font-semibold text-primary uppercase tracking-wide">Pro <span className="font-normal normal-case">— one-time</span></div>
            <div className="mt-3">
              <span className="text-4xl font-bold">$29</span>
              <span className="text-text-muted ml-1">one-time</span>
            </div>
            <p className="mt-3 text-sm text-text-muted">
              Same open-source engine with signed desktop installers, auto-updates, and email support.
            </p>
            <ul className="mt-6 space-y-3 text-sm flex-1">
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Signed, notarized installers for macOS and Windows</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Automatic updates: 12 months included, and the app is yours to keep</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Optional update renewal for ~$15/yr after the first year</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Pay what you want above the $29 floor</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Email support (5-business-day response target)</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-text-subtle mt-0.5">&#8594;</span>
                <span className="text-text-muted">Prefer to build from source? That stays free.</span>
              </li>
            </ul>
            <Button asChild className="mt-6 w-full">
              <a href="mailto:support@sourceprep.io?subject=Pro%20notify">Coming soon — get notified</a>
            </Button>
          </div>
        </div>

        {/* Team + Enterprise row */}
        <div className="mt-8 grid gap-6 sm:grid-cols-2">
          <div className="rounded-xl border border-border bg-surface p-6">
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold text-text-muted uppercase tracking-wide">Teams</div>
              <div>
                <span className="text-2xl font-bold">$9</span>
                <span className="text-text-muted text-sm ml-1">/ seat / month</span>
              </div>
            </div>
            <p className="mt-3 text-sm text-text-muted">
              Coming soon. 3-seat minimum ($97/seat/yr annual, 10% off). Build the index once in CI/CD
              so your whole team starts with fresh repository context and only re-enriches local edits.
            </p>
            <ul className="mt-4 space-y-2 text-sm">
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span><strong>Everything in Pro</strong>, plus shared team infrastructure</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>One shared, always-fresh index per repo via CI/CD sync</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Shared index storage on S3-compatible buckets (Cloudflare R2, AWS S3, MinIO)</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Local delta sync so developers only enrich uncommitted changes</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Priority support channel</span>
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
              <div>
                <span className="text-2xl font-bold">$24</span>
                <span className="text-text-muted text-sm ml-1">/ seat / month</span>
              </div>
            </div>
            <p className="mt-3 text-sm text-text-muted">
              Coming soon. Annual billing, 15-seat minimum. Deploy inside your own VPC or air-gapped
              network with centralized access controls and dedicated rollout support.
            </p>
            <ul className="mt-4 space-y-2 text-sm">
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span><strong>Everything in Teams</strong>, plus enterprise controls</span>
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
                <span>Air-gapped deployment inside your own infrastructure</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Named contact and monthly office hours</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-success mt-0.5">&#10003;</span>
                <span>Setup: remote included · on-site from $3,500 · air-gapped quoted</span>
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
            Planned for Teams and Enterprise: your CI/CD pipeline builds the code index once, and every developer syncs it locally.
          </p>
          <div className="mt-8 grid gap-6 sm:grid-cols-3">
            <div className="text-center">
              <div className="text-3xl">1</div>
              <p className="mt-2 font-semibold">Build once</p>
              <p className="mt-1 text-sm text-text-muted">
                A headless CI/CD job runs after merges to <code className="text-xs bg-surface-raised px-1 py-0.5 rounded">main</code> and builds the structural graph, embeddings, and module summaries.
              </p>
            </div>
            <div className="text-center">
              <div className="text-3xl">2</div>
              <p className="mt-2 font-semibold">Store centrally</p>
              <p className="mt-1 text-sm text-text-muted">
                Index artifacts upload to your S3-compatible bucket. Cloudflare R2 (zero egress), AWS S3, and MinIO all work.
              </p>
            </div>
            <div className="text-center">
              <div className="text-3xl">3</div>
              <p className="mt-2 font-semibold">Sync locally</p>
              <p className="mt-1 text-sm text-text-muted">
                Each developer&apos;s SourcePrep downloads the latest baseline on startup. Only uncommitted local edits are re-enriched on the machine.
              </p>
            </div>
          </div>
          <p className="mt-6 text-center text-xs text-text-muted">
            Today, synced index artifacts include source content by default; a strip-source-content mode is wired for the client path and planned for the headless CI uploader.
          </p>
        </div>

        <hr className="mt-16 border-border" />

        {/* Trust strip */}
        <div className="mt-16 text-center space-y-4">
          <h2 className="text-xl font-semibold">Every plan includes</h2>
          <div className="flex flex-wrap justify-center gap-x-8 gap-y-2 text-sm text-text-muted">
            <span>Private by Design: your context index stays under your control</span>
            <span>Runs on local/private LLMs (Ollama) or cloud/BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google)</span>
            <span>macOS &amp; Windows (Linux planned)</span>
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
