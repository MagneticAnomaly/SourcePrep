import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoEndpointManager } from '../../../components/demos';

export const metadata = {
  title: 'BYOK Cloud Batch Processing',
  description: 'How SourcePrep selects batch profiles, bounds excerpts per stage, and sends direct BYOK requests with structured output and retries.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">
          BYOK Cloud Batch Processing
        </h1>
        <p className="mt-4 text-lg text-text-muted">
          How SourcePrep packs multiple files into each API call when you configure your own cloud LLM endpoint.
        </p>

        <div className="mt-8 prose max-w-none">
          <AnchorHeading id="privacy-notice" level="h2">Direct-to-provider data flow</AnchorHeading>
          <div className="rounded-lg bg-surface border border-border p-4 mb-6">
            <p className="m-0 text-sm text-text-muted">
              SourcePrep never routes BYOK data through SourcePrep servers. When you configure an external provider key and run enrichment, all code excerpts and prompts travel directly from your machine to the LLM provider you configured (for example OpenAI, Anthropic, Google, or Ollama Cloud). By default, indexing and graph builds stay local. See{' '}
              <a href="https://sourceprep.io/security" className="text-primary hover:underline">
                sourceprep.io/security
              </a>{' '}
              for details.
            </p>
          </div>

          <AnchorHeading id="what-is-batching" level="h2">What batch processing does</AnchorHeading>
          <p>
            SourcePrep&apos;s enrichment pipeline runs multiple stages — cataloguing files, inferring cross-file edges, enriching individual files, and clustering subsystem modules.
          </p>
          <p>
            Against a <span className="font-semibold text-text">local model</span> (Ollama or LM Studio), SourcePrep sends one item per call. Against a <span className="font-semibold text-text">cloud BYOK model</span>, sending files one by one adds network round-trips and repeated system-prompt tokens, so SourcePrep packs multiple files into a single request per stage.
          </p>

          <AnchorHeading id="what-is-sent" level="h2">What data each stage sends</AnchorHeading>
          <p>
            Each batched request carries the same inputs used in single-item calls, scaled to your model&apos;s context window:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <span className="font-semibold text-text">Catalogue stage:</span> File paths, symbol signatures, imports, and the opening ~30 lines per file.
            </li>
            <li>
              <span className="font-semibold text-text">Inferred edges stage:</span> Source code for the target file plus known project file paths for call/import resolution.
            </li>
            <li>
              <span className="font-semibold text-text">Deep file enrichment:</span> Source excerpts capped dynamically by model context window (<code>150</code> lines below 200K context, <code>600</code> lines at 200K+, and <code>4000</code> lines at 1M+ context for code; <code>500</code> or <code>2000</code> lines for narrative documentation), plus neighbor file summaries.
            </li>
            <li>
              <span className="font-semibold text-text">Clustering stage:</span> File summaries for each cluster rather than full source text.
            </li>
          </ul>

          <AnchorHeading id="how-batching-works" level="h2">Batch profiles and item limits</AnchorHeading>
          <p>
            SourcePrep picks a <span className="font-semibold text-text">batch profile</span> from the configured model&apos;s output token budget and sets stage-specific caps (for example, documentation enrichment batches fewer items per call than cataloguing):
          </p>

          <div className="my-6 overflow-x-auto">
            <table className="w-full text-sm border border-border">
              <thead>
                <tr className="bg-surface">
                  <th scope="col" className="p-3 text-left border-b border-border text-text">Profile</th>
                  <th scope="col" className="p-3 text-left border-b border-border text-text">Output class / models</th>
                  <th scope="col" className="p-3 text-left border-b border-border text-text">Items per call (by stage)</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr>
                  <td className="p-3 border-b border-border font-medium text-text">Large</td>
                  <td className="p-3 border-b border-border">64K output (Claude Sonnet 4+, Gemini 2.5 Pro)</td>
                  <td className="p-3 border-b border-border text-xs">100 catalogue · 50 edges/code · 30 cluster · 15 docs</td>
                </tr>
                <tr>
                  <td className="p-3 border-b border-border font-medium text-text">Standard</td>
                  <td className="p-3 border-b border-border">32K output (GPT-4.1, Claude Opus 4)</td>
                  <td className="p-3 border-b border-border text-xs">50 catalogue · 30 edges · 25 code · 20 cluster · 10 docs</td>
                </tr>
                <tr>
                  <td className="p-3 border-b border-border font-medium text-text">Compact</td>
                  <td className="p-3 border-b border-border">16K output (GPT-4o, DeepSeek, Gemini Flash)</td>
                  <td className="p-3 border-b border-border text-xs">20 catalogue · 15 edges · 10 code/cluster · 5 docs</td>
                </tr>
                <tr>
                  <td className="p-3 border-b border-border font-medium text-text">Cloud Small</td>
                  <td className="p-3 border-b border-border">16K hard cap (Ollama Cloud: <code>kimi</code>, <code>qwen</code>, <code>gemini</code>)</td>
                  <td className="p-3 border-b border-border text-xs">8 edges · 5 catalogue/code/cluster · 3 docs</td>
                </tr>
                <tr>
                  <td className="p-3 font-medium text-text">Off (Local)</td>
                  <td className="p-3">Local endpoints (Ollama, LM Studio)</td>
                  <td className="p-3 text-xs">1 item/call across all stages</td>
                </tr>
              </tbody>
            </table>
          </div>

          <p>
            Batch profiles are selected automatically per model and can be overridden in <span className="font-semibold text-text">Settings → AI Models</span>.
          </p>

          <div className="not-prose">
            <DemoEndpointManager />
            <p className="text-xs text-text-subtle italic -mt-4">
              Live preview: Configure BYOK endpoints for OpenAI, Anthropic, Google, Ollama Cloud, and custom providers.
            </p>
          </div>

          <AnchorHeading id="benefits" level="h2">Benefits</AnchorHeading>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <span className="font-semibold text-text">Fewer round-trips:</span> Grouping files reduces hundreds of sequential HTTP requests to a fraction as many calls.
            </li>
            <li>
              <span className="font-semibold text-text">Lower token overhead:</span> System instructions and schema definitions are amortized across every item in the batch.
            </li>
            <li>
              <span className="font-semibold text-text">Consistent schema:</span> Batched items use the same prompt instructions and JSON schema as single-item calls.
            </li>
          </ul>

          <AnchorHeading id="structured-output" level="h2">Structured output and reliability</AnchorHeading>
          <p>
            When the configured provider supports schema-constrained JSON (OpenAI, Google, and supported Ollama models), SourcePrep enforces a JSON schema so responses parse cleanly across every item in the batch.
          </p>
          <p>
            For providers without schema enforcement, SourcePrep extracts JSON payloads with truncation repair and retries any individual items that fail to parse.
          </p>

          <AnchorHeading id="error-handling" level="h2">Error handling</AnchorHeading>
          <p>
            If a batched request hits a timeout or rate limit, SourcePrep handles recovery in two steps:
          </p>
          <ol className="list-decimal pl-6 space-y-2">
            <li>Retries automatically with backoff on HTTP 429 rate-limit responses.</li>
            <li>Falls back directly to single-item calls in production so partial progress is preserved without wasting retries on large batches.</li>
          </ol>

          <hr className="my-12 border-border" />

          <AnchorHeading id="cost-estimation" level="h2">Cost estimation</AnchorHeading>
          <p className="text-sm text-text-muted">
            Before starting a build, the dashboard estimates API call count and token cost for your configured models and batch profile so you can review spend before launching cloud enrichment.
          </p>
        </div>
      </div>
    </div>
  );
}
