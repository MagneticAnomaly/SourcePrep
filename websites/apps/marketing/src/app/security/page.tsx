"use client";

import Link from 'next/link';
import { Button } from '@prep/ui';

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-6 py-12">

        {/* Top Bar */}
        <div className="flex items-center justify-end border-b border-border pb-6 mb-12">
          <Link href="/" className="text-sm font-medium text-text-muted hover:text-primary transition-colors">
            ← Return Home
          </Link>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12">

          {/* Sidebar Nav (Sticky) */}
          <div className="lg:col-span-3">
            <div className="sticky top-20 space-y-8">
              <div>
                <h1 className="text-4xl font-bold tracking-tight text-text mb-2">Security &amp;<br/>Privacy</h1>
                <p className="text-xs text-text-subtle">Last updated: December 2026</p>
              </div>

              <nav className="space-y-1 border-l border-border-subtle">
                {['Local First', 'Telemetry', 'Network', 'Embedding', 'Licensing', 'Releases', 'Reporting', 'Bug Reports', 'Data Collection', 'Payments', 'Retention'].map((item) => (
                  <a key={item} href={`#${item.toLowerCase().replace(' ', '-')}`} className="block pl-4 py-2 text-sm text-text-muted hover:text-primary hover:border-l-2 hover:border-primary hover:bg-surface transition-all -ml-[1px]">
                    {item}
                  </a>
                ))}
              </nav>

              <div className="pt-8 border-t border-border-subtle">
                <Button asChild variant="outline" className="w-full justify-start text-xs mb-2">
                  <a href="/terms">Terms of Service</a>
                </Button>
                <Button asChild variant="outline" className="w-full justify-start text-xs">
                  <a href="mailto:security@sourceprep.io">Contact Security Team</a>
                </Button>
              </div>
            </div>
          </div>

          {/* Main Content */}
          <div className="lg:col-span-9">
            <div className="bg-surface border border-border shadow-sm rounded-sm overflow-hidden">

              <div className="p-8 md:p-12 space-y-16">

                {/* --- SECURITY SECTIONS --- */}

                <section id="local-first">
                  <h2 className="text-xl font-bold text-text mb-4 flex items-center gap-3">
                    <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">01.</span> Local-First Architecture
                  </h2>
                  <div className="max-w-none">
                    <p className="text-lg leading-relaxed border-l-4 border-success pl-6 bg-success/10 py-4 pr-4 text-text">
                      <strong>Assertion:</strong> Your source code never leaves your machine unless you explicitly connect a cloud LLM (BYOK).
                    </p>
                    <p className="mt-4 text-sm text-text-muted">
                      SourcePrep runs entirely on localhost. Indexes, embeddings, and configuration are
                      stored locally in <code className="text-xs bg-background border border-border rounded px-1 py-0.5 font-mono">~/.local/share/sourceprep</code> (or
                      in-project via embedded mode). The OSS daemon and CLI make no license or telemetry
                      calls; code context only leaves your machine when you configure a cloud LLM (BYOK).
                      Pro and Teams licenses activated via Lemon Squeezy re-validate the license key with
                      api.lemonsqueezy.com every 7 days (30-day offline grace before downgrade); no source
                      code, index data, or usage stats are ever sent.
                    </p>
                  </div>
                </section>

                <section id="telemetry">
                  <h2 className="text-xl font-bold text-text mb-6 flex items-center gap-3">
                    <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">02.</span> Product Telemetry &amp; Analytics
                  </h2>

                  <div className="border border-border bg-surface-raised p-6 rounded-sm">
                     <div className="grid grid-cols-[1fr_auto] items-center mb-2">
                       <span className="font-bold text-text">In-App Usage Analytics</span>
                       <span className="font-mono text-xs text-error font-bold uppercase">DISABLED / NONE</span>
                     </div>
                     <div className="grid grid-cols-[1fr_auto] items-center mb-2">
                       <span className="font-bold text-text">Crash Reporting</span>
                       <span className="font-mono text-xs text-error font-bold uppercase">DISABLED / NONE</span>
                     </div>
                     <div className="grid grid-cols-[1fr_auto] items-center">
                       <span className="font-bold text-text">Behavioral Tracking</span>
                       <span className="font-mono text-xs text-error font-bold uppercase">DISABLED / NONE</span>
                     </div>
                  </div>
                  <p className="text-xs text-text-subtle mt-3">
                    These guarantees describe the SourcePrep desktop app and the local <code className="text-xs bg-background border border-border rounded px-1 py-0.5 font-mono">prep</code> daemon, which ship no telemetry, crash reporting, or behavioral tracking. This marketing website uses <a href="https://plausible.io/data-policy" className="text-primary underline">Plausible</a>, a cookieless, EU-hosted, privacy-friendly analytics service that records only anonymous, aggregate page views. No cookies, no cross-site tracking, no personal profiles, and no consent banner required.
                  </p>
                </section>

                <section id="network">
                  <h2 className="text-xl font-bold text-text mb-4 flex items-center gap-3">
                    <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">03.</span> Network Isolation
                  </h2>
                  <p className="text-sm text-text-muted mb-4">
                    The SourcePrep daemon binds to <code className="text-xs bg-background border border-border rounded px-1 py-0.5 font-mono">127.0.0.1:8400</code> by default.
                    Remote access requires explicit configuration.
                  </p>
                  <div className="bg-background text-text-muted p-6 font-mono text-sm rounded-sm overflow-x-auto border border-border">
                    <div className="mb-2 text-text-subtle"># Allowed Outbound Connections</div>
                    <div className="grid grid-cols-[150px_1fr] gap-4">
                       <span className="text-success">api.lemonsqueezy.com</span>
                       <span>HTTPS / POST /licenses/validate: Pro/Teams revalidation, every 7 days (30-day offline grace)</span>

                       <span className="text-warning">localhost:*</span>
                       <span>Local Ollama API (User Controlled)</span>

                       <span className="text-warning">Cloud BYOK APIs</span>
                       <span>Ollama Cloud, Anthropic, OpenAI, or Google (User Controlled / BYOK)</span>
                    </div>
                    <div className="mt-4 text-text-subtle"># Open-source builds make zero license calls.</div>
                  </div>
                </section>

                <section id="embedding">
                  <h2 className="text-xl font-bold text-text mb-4 flex items-center gap-3">
                    <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">04.</span> LLM &amp; Embedding Usage
                  </h2>
                  <p className="text-sm text-text-muted leading-relaxed">
                    SourcePrep pairs built-in local ONNX embeddings and structural code graphs with your
                    choice of local/private LLMs (Ollama) or cloud/BYOK APIs (Ollama Cloud, Anthropic,
                    OpenAI, Google), while your code and index stay local on your machine. Your API keys
                    remain on your device: we never proxy model calls, store keys, or mark up token costs.
                  </p>
                </section>

                <section id="licensing">
                   <h2 className="text-xl font-bold text-text mb-4 flex items-center gap-3">
                    <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">05.</span> Licensing &amp; Verification
                  </h2>
                  <p className="text-sm text-text-muted leading-relaxed">
                    Open-source builds ship without licensing infrastructure and make zero license calls.
                    Current Pro and Teams licenses activated via Lemon Squeezy re-validate with{' '}
                    <code className="text-xs bg-background border border-border rounded px-1 py-0.5 font-mono">api.lemonsqueezy.com</code>{' '}
                    every 7 days with a 30-day offline grace period, and never send source code, index
                    data, or usage stats. Fully offline license verification using signed Ed25519 files is
                    planned for Enterprise and future builds.
                  </p>
                </section>

                <section id="releases">
                   <h2 className="text-xl font-bold text-text mb-4 flex items-center gap-3">
                    <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">06.</span> Supply Chain Security
                  </h2>
                  <p className="text-sm text-text-muted leading-relaxed mb-4">
                    Pro installers will be code-signed and notarized, with SHA-256 checksums accompanying
                    every release. The open-source version is built from public source under
                    Apache 2.0, so you can audit exactly what runs.
                  </p>
                  <div className="p-4 bg-background border border-border rounded-sm font-mono text-xs text-text-muted">
                    $ shasum -a 256 SourcePrep-&lt;version&gt;-mac.dmg<br/>
                    &gt; &lt;compare against the SHA-256 on the release page&gt;
                  </div>
                </section>

                 <section id="reporting" className="bg-surface-raised p-6 border border-border rounded-sm">
                  <h2 className="text-sm font-bold text-text mb-2 uppercase tracking-wide">
                    Vulnerability Reporting
                  </h2>
                  <p className="text-sm text-text-muted mb-4">
                    If you discover a security vulnerability, please report it responsibly. We acknowledge reports within 5 business days.
                  </p>
                  <a href="mailto:security@sourceprep.io" className="font-mono text-primary hover:underline">
                    security@sourceprep.io
                  </a>
                </section>

                <section id="bug-reports">
                  <h2 className="text-xl font-bold text-text mb-4 flex items-center gap-3">
                    <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">07.</span> Bug Reports &amp; Debug Logs
                  </h2>
                  <p className="text-sm text-text-muted leading-relaxed mb-4">
                    SourcePrep includes a one-click bug report feature (accessible from the dashboard log console).
                    When you submit a report, here is what is included and what stays on your machine:
                  </p>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
                    <div className="border border-border bg-surface p-6 rounded-sm">
                      <h3 className="font-mono text-xs font-bold uppercase text-success mb-4 flex items-center gap-2">
                        <span className="w-2 h-2 rounded-full bg-success"></span> Included in Reports
                      </h3>
                      <ul className="space-y-2 text-sm text-text-muted">
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">&#10003;</span> App version &amp; OS info</li>
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">&#10003;</span> Index stats (file count, chunk count)</li>
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">&#10003;</span> Pipeline stage &amp; build status</li>
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">&#10003;</span> Error messages &amp; stack traces</li>
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">&#10003;</span> Your description &amp; steps to reproduce</li>
                      </ul>
                    </div>
                    <div className="border border-border bg-surface-raised p-6 rounded-sm">
                      <h3 className="font-mono text-xs font-bold uppercase text-error mb-4 flex items-center gap-2">
                        <span className="w-2 h-2 rounded-full bg-error"></span> Never Included
                      </h3>
                      <ul className="space-y-2 text-sm text-text-muted">
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">X</span> Source code or file contents</li>
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">X</span> Index embeddings or vectors</li>
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">X</span> File paths beyond project root name</li>
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">X</span> LLM prompts or responses</li>
                        <li className="flex gap-3"><span className="text-text-subtle font-mono">X</span> License keys or credentials</li>
                      </ul>
                    </div>
                  </div>
                  <p className="text-sm text-text-muted leading-relaxed">
                    Bug reports are previewed before submission so you can review every field. If you&apos;re offline
                    or prefer not to send data, the report is saved as a local JSON file you can inspect and
                    email manually to <a href="mailto:support@sourceprep.io" className="text-primary hover:underline">support@sourceprep.io</a>.
                  </p>
                </section>

                {/* --- PRIVACY SECTIONS (merged from /privacy) --- */}

                <div className="border-t-4 border-primary pt-12">
                  <h2 className="text-2xl font-bold text-text mb-2">Privacy Policy</h2>
                  <p className="text-xs text-text-subtle mb-12">Last updated: December 2026</p>

                  <div className="space-y-16">
                    <section id="data-collection">
                      <h2 className="text-xl font-bold text-text mb-6 flex items-center gap-3">
                        <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">08.</span> Data Inventory
                      </h2>
                      <p className="text-lg leading-relaxed border-l-4 border-primary pl-6 bg-primary/10 py-4 pr-4 text-text mb-6">
                        <strong>Executive Summary:</strong> SourcePrep is a local-first desktop application. Your source code never leaves
                        your machine unless you explicitly connect a cloud LLM (BYOK). The open-source version collects nothing unless you choose to
                        send a bug report or support request. Pro adds license activation and 7-day validation via Lemon Squeezy. Future hosted tiers (Teams, Enterprise) will have
                        service-specific data terms.
                      </p>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                        <div className="border border-border bg-surface-raised p-6 rounded-sm">
                           <h3 className="font-mono text-xs font-bold uppercase text-error mb-4 flex items-center gap-2">
                             <span className="w-2 h-2 rounded-full bg-error"></span> Not Collected
                           </h3>
                           <ul className="space-y-3 text-sm text-text-muted">
                             <li className="flex gap-3"><span className="text-text-subtle font-mono">X</span> Source Code &amp; Files</li>
                             <li className="flex gap-3"><span className="text-text-subtle font-mono">X</span> Index Data / Metadata*</li>
                             <li className="flex gap-3"><span className="text-text-subtle font-mono">X</span> Telemetry / Usage Stats</li>
                             <li className="flex gap-3"><span className="text-text-subtle font-mono">X</span> AI Prompts / Responses</li>
                           </ul>
                        </div>

                        <div className="border border-border bg-surface p-6 rounded-sm">
                           <h3 className="font-mono text-xs font-bold uppercase text-success mb-4 flex items-center gap-2">
                             <span className="w-2 h-2 rounded-full bg-success"></span> Collected
                           </h3>
                           <ul className="space-y-3 text-sm text-text-muted">
                             <li className="flex gap-3"><span className="text-text-subtle font-mono">&#10003;</span> License Key (Pro activation)</li>
                             <li className="flex gap-3"><span className="text-text-subtle font-mono">&#10003;</span> Machine ID (Pro hardware lock)</li>
                             <li className="flex gap-3"><span className="text-text-subtle font-mono">&#10003;</span> Email (Support / billing)</li>
                           </ul>
                        </div>
                      </div>
                      <p className="mt-3 text-xs text-text-subtle">
                        * Future hosted Teams sync stores your shared code index and today includes source content by default. A strip-source-content mode is wired for the client path and planned for the headless CI uploader.
                      </p>
                      <p className="mt-4 text-sm text-text-muted">
                        The license key and machine ID apply to Pro and Teams only. The open-source version collects
                        nothing unless you choose to send a bug report or support request. Bug reports and
                        support emails you submit are delivered through <strong className="text-text">Resend</strong>,
                        a US-based email subprocessor, under a data-processing agreement with Standard
                        Contractual Clauses. Resend receives your message and reply-to email plus the
                        diagnostics report attached to your submission.
                      </p>
                    </section>

                    <section id="payments">
                      <h2 className="text-xl font-bold text-text mb-4 flex items-center gap-3">
                        <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">09.</span> Payments
                      </h2>
                      <p className="text-sm text-text-muted leading-relaxed">
                        The open-source version involves no payment and no account. Payments for paid
                        tiers will be processed by <strong className="text-text">Lemon Squeezy</strong> (Merchant of Record for Pro and Teams activations; paid checkout coming soon).
                        Magnetic Anomaly LLC never stores credit card numbers, banking information, or tax IDs.
                      </p>
                    </section>

                    <section id="retention">
                       <h2 className="text-xl font-bold text-text mb-4 flex items-center gap-3">
                        <span className="font-mono text-primary text-sm bg-primary/10 px-2 py-1 rounded">10.</span> Data Retention
                      </h2>
                      <table className="w-full text-sm text-left border border-border">
                        <thead className="bg-surface-raised font-mono text-xs uppercase text-text-subtle">
                          <tr>
                            <th className="px-4 py-2 border-b border-r border-border">Data Type</th>
                            <th className="px-4 py-2 border-b border-border">Retention Period</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          <tr>
                            <td className="px-4 py-3 border-r border-border font-medium text-text">License Records (Pro)</td>
                            <td className="px-4 py-3 text-text-muted">Lifetime of active license + 2 years</td>
                          </tr>
                          <tr>
                            <td className="px-4 py-3 border-r border-border font-medium text-text">Support Tickets</td>
                            <td className="px-4 py-3 text-text-muted">2 years from closure</td>
                          </tr>
                          <tr>
                            <td className="px-4 py-3 border-r border-border font-medium text-text">Hosted backend logs (Teams/Enterprise, coming soon)</td>
                            <td className="px-4 py-3 text-text-muted">30 days (rolling)</td>
                          </tr>
                        </tbody>
                      </table>
                    </section>

                    <section className="bg-surface-raised p-6 border border-border rounded-sm">
                      <h2 className="text-sm font-bold text-text mb-2 uppercase tracking-wide">
                        Compliance Officer
                      </h2>
                      <p className="text-sm text-text-muted mb-4">
                        For data deletion requests or GDPR/CCPA inquiries:
                      </p>
                      <a href="mailto:privacy@sourceprep.io" className="font-mono text-primary hover:underline">
                        privacy@sourceprep.io
                      </a>
                    </section>
                  </div>
                </div>

              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
