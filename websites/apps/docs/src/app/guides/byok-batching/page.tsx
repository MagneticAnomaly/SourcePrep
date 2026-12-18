import Link from 'next/link';
import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoEndpointManager } from '../../../components/demos';

export const metadata = {
  title: 'BYOK Batch Processing',
  description: 'How SourcePrep batches cloud BYOK API calls by output token budget, scales per-file slice caps, and retries failed batches.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <Link href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </Link>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">
          BYOK Cloud Batch Processing
        </h1>
        <p className="mt-4 text-lg text-text-muted">
          How SourcePrep optimizes API usage when you bring your own cloud model.
        </p>

        <div className="mt-8 prose max-w-none">
          <div className="rounded-lg bg-surface border border-border p-4 mb-8">
            <h4 className="font-semibold flex items-center gap-2">
              <span className="text-xl">🔒</span>
              Privacy Notice
            </h4>
            <p className="mt-2 text-sm">
              SourcePrep only sends data to external LLM providers when <span className="font-semibold text-text">you</span> configure
              a BYOK (Bring Your Own Key) endpoint and explicitly trigger a build.
              By default, all processing is local. See our{' '}
              <a href="https://sourceprep.io/security" className="text-primary hover:underline">
                Privacy &amp; Security page
              </a>{' '}
              for full details.
            </p>
          </div>

          <AnchorHeading id="what-is-batching" level="h2">What Is Batch Processing?</AnchorHeading>
          <p>
            SourcePrep&apos;s pipeline analyzes your codebase in multiple stages &mdash; cataloguing files,
            detecting cross-file relationships, enriching each file with deeper analysis, and
            grouping files into subsystem clusters. Each stage needs to process every relevant
            file in your project.
          </p>
          <p>
            When using a <span className="font-semibold text-text">local model</span> (e.g., via Ollama), SourcePrep sends one file at
            a time to the model. This is fast locally and costs nothing.
          </p>
          <p>
            When using a <span className="font-semibold text-text">cloud model</span> (BYOK), sending files one at a time would mean
            hundreds of individual API calls &mdash; each with network latency and repeated overhead.
            Instead, SourcePrep <span className="font-semibold text-text">batches multiple files into a single API call</span>, getting
            results for many files at once.
          </p>

          <AnchorHeading id="what-is-sent" level="h2">What Data Is Sent?</AnchorHeading>
          <p>
            Each batch contains the same data that would be sent in individual calls:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <span className="font-semibold text-text">Catalogue stage:</span> File names, symbol names, imports, and a source excerpt from the start
              of each file, sized by the model&apos;s context window: the first 30 lines plus the last 20 for models under 200K tokens, up to <code>600</code> lines at 200K and above, and up to <code>4000</code> lines at 1M and above.
            </li>
            <li>
              <span className="font-semibold text-text">Inferred edges stage:</span> Source code for each file, plus a list of
              known file paths in the project (for relationship detection).
            </li>
            <li>
              <span className="font-semibold text-text">Deep enrichment:</span> Dynamic source excerpts scaled by your configured model&apos;s context window (<code>150</code>, <code>600</code>, or <code>4000</code> lines for code; <code>500</code> or <code>2000</code> lines for narrative docs), plus summaries of neighboring files.
            </li>
            <li>
              <span className="font-semibold text-text">Clustering:</span> Previously-generated summaries of files in each cluster
              (not raw source code).
            </li>
          </ul>
          <p className="text-sm text-text-muted mt-4">
            No source code or analysis prompts are sent to SourcePrep servers. All BYOK API calls go directly from your
            machine to the LLM provider you configured (such as Anthropic, OpenAI, Google, or Ollama Cloud).
          </p>

          <AnchorHeading id="how-batching-works" level="h2">How Batching Works</AnchorHeading>
          <p>
            SourcePrep automatically selects a <span className="font-semibold text-text">batch profile</span> based on the model you
            configure. The profile determines how many files are processed per API call at
            each pipeline stage.
          </p>

          <div className="my-6 overflow-x-auto">
            <table className="w-full text-sm border border-border">
              <thead>
                <tr className="bg-surface">
                  <th scope="col" className="p-3 text-left border-b border-border text-text">Profile</th>
                  <th scope="col" className="p-3 text-left border-b border-border text-text">Models</th>
                  <th scope="col" className="p-3 text-left border-b border-border text-text">Typical items/call</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td className="p-3 border-b border-border font-medium text-text">Large</td>
                  <td className="p-3 border-b border-border text-text-muted">Claude Sonnet 4.6 / Opus 4.6, Gemini 3 Pro / 2.5 Pro</td>
                  <td className="p-3 border-b border-border">15&ndash;100 (by stage)</td>
                </tr>
                <tr>
                  <td className="p-3 border-b border-border font-medium text-text">Standard</td>
                  <td className="p-3 border-b border-border text-text-muted">GPT-5, GPT-4.1 / 4.1-mini, o3 / o4-mini</td>
                  <td className="p-3 border-b border-border">10&ndash;50 (by stage)</td>
                </tr>
                <tr>
                  <td className="p-3 border-b border-border font-medium text-text">Compact</td>
                  <td className="p-3 border-b border-border text-text-muted">Claude Haiku 4.5, Gemini 3 Flash / 2.5 Flash, DeepSeek, hosted Qwen</td>
                  <td className="p-3 border-b border-border">5&ndash;20 (by stage)</td>
                </tr>
                <tr>
                  <td className="p-3 border-b border-border font-medium text-text">Cloud Small</td>
                  <td className="p-3 border-b border-border text-text-muted">Ollama Cloud (16K hard cap: kimi, qwen, gemini)</td>
                  <td className="p-3 border-b border-border">3&ndash;8 (by stage)</td>
                </tr>
                <tr>
                  <td className="p-3 border-b border-border font-medium text-text">Local</td>
                  <td className="p-3 border-b border-border text-text-muted">Ollama, LM Studio</td>
                  <td className="p-3 border-b border-border">1 (no batching)</td>
                </tr>
              </tbody>
            </table>
          </div>

          <p>
            The profile is selected automatically when you configure a model. The dashboard has no setting for
            picking a profile by hand. For Ollama Cloud models, <span className="font-semibold text-text">Settings &gt; AI Models</span> has a Cloud token safety toggle (under Safeguards) that keeps batches small.
          </p>

          <div className="not-prose">
            <DemoEndpointManager />
            <p className="text-xs text-text-subtle italic -mt-4">
              Live preview: Configure BYOK endpoints for OpenAI, Anthropic, Google, and custom providers.
            </p>
          </div>

          <AnchorHeading id="benefits" level="h2">Benefits</AnchorHeading>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <span className="font-semibold text-text">Faster builds:</span> A 200-file project completes in ~8 API calls
              instead of ~200, finishing in under a minute instead of 10&ndash;15 minutes.
            </li>
            <li>
              <span className="font-semibold text-text">Lower cost:</span> Batching amortizes per-call overhead (system prompts,
              instructions) across many items, saving ~25&ndash;33% on token costs.
            </li>
            <li>
              <span className="font-semibold text-text">Same results:</span> Each file receives the same analysis whether
              processed individually or in a batch. The prompts and expected outputs are identical.
            </li>
          </ul>

          <AnchorHeading id="structured-output" level="h2">Structured Output &amp; Reliability</AnchorHeading>
          <p>
            When supported by the provider (OpenAI, Google, and Ollama for supported models), SourcePrep uses{' '}
            <span className="font-semibold text-text">structured output mode</span> &mdash; a JSON schema that guarantees the model
            returns valid, correctly-formatted results. This eliminates parse errors and ensures
            every item in the batch produces a usable result.
          </p>
          <p>
            For providers without structured output support (such as Anthropic), SourcePrep falls back to JSON
            extraction with truncation repair and automatic retry for any items that fail to parse.
          </p>

          <AnchorHeading id="error-handling" level="h2">Error Handling</AnchorHeading>
          <p>
            If a batched call fails (timeout, rate limit, etc.), SourcePrep:
          </p>
          <ol className="list-decimal pl-6 space-y-2">
            <li>Retries automatically on rate-limit (HTTP 429).</li>
            <li>In production, a failed batch falls back directly to processing items individually (no subdivision) to minimize latency and cost. A test-only exploratory mode subdivides the batch to locate exact failure boundaries.</li>
          </ol>
          <p>
            No data is lost &mdash; failed items are always retried, and partial progress is saved.
          </p>

          <hr className="my-12 border-border" />

          <div className="rounded-lg bg-surface border border-border p-4">
            <h4 className="font-semibold flex items-center gap-2">
              <span className="text-xl">💡</span>
              Cost Estimation
            </h4>
            <p className="mt-2 text-sm">
              A 200-file
              project with GPT-4.1 mini typically costs under $0.50.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
