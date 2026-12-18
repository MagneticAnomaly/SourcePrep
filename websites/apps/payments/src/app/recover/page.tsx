import Link from 'next/link';
import { ArrowLeft, Mail } from 'lucide-react';

export default function Page() {
  return (
    <div className="mx-auto max-w-lg px-4 py-16">
      <Link
        href="/"
        className="inline-flex items-center text-sm text-text-muted hover:text-primary transition-colors mb-8"
      >
        <ArrowLeft className="w-4 h-4 mr-1" />
        Back to payments
      </Link>

      <div className="bg-surface border border-border rounded-xl p-8 shadow-sm space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-text">Recover License</h1>
          <p className="mt-2 text-text-muted">
            Self-serve automated key lookup is not enabled yet. Use one of the options below to
            retrieve your license key.
          </p>
        </div>

        <div className="space-y-4 text-sm text-text-muted">
          <div className="p-4 rounded-lg border border-border bg-background space-y-1.5">
            <p className="font-medium text-text">1. Check your purchase receipt</p>
            <p>
              Search your inbox for your Lemon Squeezy order confirmation email, which includes your
              license key and a link to manage your order.
            </p>
          </div>

          <div className="p-4 rounded-lg border border-border bg-background space-y-1.5">
            <p className="font-medium text-text">2. Email licensing support</p>
            <p>
              Send an email from the address used at checkout to{' '}
              <a href="mailto:licenses@sourceprep.io" className="text-primary hover:underline">
                licenses@sourceprep.io
              </a>{' '}
              and we will resend your key.
            </p>
          </div>
        </div>

        <a
          href="mailto:licenses@sourceprep.io?subject=License%20Key%20Recovery"
          className="w-full h-10 bg-primary text-white font-medium rounded-md hover:bg-primary-hover transition-colors flex items-center justify-center gap-2"
        >
          <Mail className="w-4 h-4" />
          Email licenses@sourceprep.io
        </a>
      </div>
    </div>
  );
}
