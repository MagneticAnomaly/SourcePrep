import { getRecentDiscussions } from '../lib/github';
import { DiscussionList } from '../components/DiscussionList';
import { SupportFeatures } from '../components/SupportFeatures';

// Revalidate GitHub data every 60 seconds
export const revalidate = 60;

export default async function Page() {
  const discussions = await getRecentDiscussions(5);

  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-16">
        <div className="text-center mb-12">
          <h1 className="text-4xl font-bold tracking-tight mb-4">Support Center</h1>
          <p className="text-xl text-text-muted max-w-2xl mx-auto">
            Get help with setup, troubleshoot builds, report issues, or reach the team directly.
          </p>
        </div>

        {/* Feature Grid */}
        <div className="mb-10">
          <SupportFeatures />
        </div>

        {/* Bug Report Privacy Notice */}
        <p className="mb-12 text-center text-sm text-text-muted max-w-2xl mx-auto">
          Submitted bug reports and diagnostic bundles are stored only for troubleshooting and delivered via Resend. Review the include/exclude inventory in our{' '}
          <a
            href="https://sourceprep.io/security#bug-reports"
            className="text-primary hover:underline"
          >
            Security &amp; Privacy policy
          </a>
          .
        </p>

        {/* Community Discussions Section */}
        <div className="max-w-4xl mx-auto">
          <DiscussionList discussions={discussions} />
        </div>
      </div>
    </div>
  );
}
