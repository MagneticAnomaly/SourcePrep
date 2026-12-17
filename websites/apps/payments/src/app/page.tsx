"use client";

import { Button } from '@prep/ui';
import { RefreshCw, Mail, HelpCircle, Zap, Users } from 'lucide-react';

const isDev = process.env.NODE_ENV !== 'production';
const MARKETING_URL = isDev ? 'http://localhost:3000' : 'https://sourceprep.io';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

const CHECKOUT_PRO  = process.env.NEXT_PUBLIC_LS_CHECKOUT_PERPETUAL ?? '';
const CHECKOUT_TEAM = process.env.NEXT_PUBLIC_LS_CHECKOUT_TEAM      ?? '';

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-16">
        <div className="text-center mb-16">
          <h1 className="text-4xl font-bold tracking-tight mb-4">Payments &amp; Licensing</h1>
          <p className="text-xl text-text-muted max-w-2xl mx-auto">
            Purchase a SourcePrep license, manage your subscription, or recover an existing key.
            Open-source builds make zero license calls. Pro and Teams licenses activated via Lemon Squeezy re-validate with api.lemonsqueezy.com every 7 days, with a 30-day offline grace period before downgrade to Free.
          </p>
        </div>

        {/* Product checkout cards */}
        <div className="grid gap-6 sm:grid-cols-2 max-w-3xl mx-auto">
          <div className="rounded-xl border-2 border-primary bg-gradient-to-br from-primary/5 to-transparent p-6 flex flex-col items-center text-center relative">
            <Zap className="w-8 h-8 text-primary mb-3" />
            <h2 className="text-lg font-semibold">Pro</h2>
            <p className="mt-1 text-sm text-text-muted">$29 one-time (Coming Soon). Signed installers, auto-updates, and email support.</p>
            <Button asChild className="mt-4 w-full">
              <a href={CHECKOUT_PRO || `${MARKETING_URL}/pricing`}>
                {CHECKOUT_PRO ? 'Get Pro' : 'View Pricing'}
              </a>
            </Button>
          </div>

          <div className="rounded-xl border border-border bg-surface p-6 flex flex-col items-center text-center">
            <Users className="w-8 h-8 text-primary mb-3" />
            <h2 className="text-lg font-semibold">Team (Coming Soon)</h2>
            <p className="mt-1 text-sm text-text-muted">$9/seat/mo (3-seat minimum) &middot; $97/seat/yr annual. Shared repository index and priority support. SSO, RBAC, and audit logs are on Enterprise ($24/seat/mo).</p>
            <Button asChild variant="outline" className="mt-4 w-full">
              <a href={CHECKOUT_TEAM || `${MARKETING_URL}/pricing`}>
                {CHECKOUT_TEAM ? 'Start Team' : 'View Pricing'}
              </a>
            </Button>
          </div>
        </div>

        {/* Manage + support cards */}
        <div className="mt-12 grid gap-6 sm:grid-cols-3 max-w-4xl mx-auto">
          <a href="/recover" className="rounded-xl border border-border bg-surface p-6 flex flex-col items-center text-center hover:border-primary/50 transition-colors">
            <RefreshCw className="w-6 h-6 text-text-muted mb-2" />
            <h3 className="font-medium">Recover a License</h3>
            <p className="mt-1 text-xs text-text-muted">Lost your key? We'll resend it.</p>
          </a>

          <a href="mailto:support@sourceprep.io" className="rounded-xl border border-border bg-surface p-6 flex flex-col items-center text-center hover:border-primary/50 transition-colors">
            <Mail className="w-6 h-6 text-text-muted mb-2" />
            <h3 className="font-medium">Licensing Support</h3>
            <p className="mt-1 text-xs text-text-muted">support@sourceprep.io</p>
          </a>

          <a href={`${MARKETING_URL}/support`} className="rounded-xl border border-border bg-surface p-6 flex flex-col items-center text-center hover:border-primary/50 transition-colors">
            <HelpCircle className="w-6 h-6 text-text-muted mb-2" />
            <h3 className="font-medium">General Support</h3>
            <p className="mt-1 text-xs text-text-muted">Bugs, questions, troubleshooting.</p>
          </a>
        </div>

        <div className="mt-16 flex justify-center gap-4">
          <Button asChild variant="outline">
            <a href={`${MARKETING_URL}/pricing`}>View Full Pricing</a>
          </Button>
          <Button asChild variant="outline">
            <a href={DOCS_URL}>Documentation</a>
          </Button>
        </div>
      </div>
    </div>
  );
}
