const isDev = process.env.NODE_ENV !== 'production';
const MARKETING_URL = isDev ? 'http://localhost:3000' : 'https://sourceprep.io';
const DOCS_URL = isDev ? 'http://localhost:3001' : 'https://docs.sourceprep.io';

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 py-16">
        <h1 className="text-3xl font-bold tracking-tight">Purchase complete</h1>
        <p className="mt-4 text-lg text-text-muted">
          Thanks for supporting SourcePrep. Your receipt and license details should
          arrive by email.
        </p>

        <div className="mt-8 space-y-2 rounded-lg border border-border bg-surface p-6 text-sm text-text-muted">
          <div>- Check your inbox (and spam folder) for your receipt.</div>
          <div>- Save your license key somewhere secure.</div>
          <div>
            - If you lose it later, use{' '}
            <a className="underline" href="/recover">
              license recovery
            </a>
            .
          </div>
        </div>

        <div className="mt-10 flex flex-wrap gap-3">
          <a
            href={DOCS_URL}
            className="inline-flex items-center rounded-md border border-border px-4 py-2 text-sm font-medium text-text"
          >
            Read docs
          </a>
          <a
            href={`${MARKETING_URL}/support`}
            className="inline-flex items-center rounded-md border border-border px-4 py-2 text-sm font-medium text-text"
          >
            Support
          </a>
          <a
            href={MARKETING_URL}
            className="inline-flex items-center rounded-md border border-border px-4 py-2 text-sm font-medium text-text"
          >
            Back to sourceprep.io
          </a>
        </div>
      </div>
    </div>
  );
}
