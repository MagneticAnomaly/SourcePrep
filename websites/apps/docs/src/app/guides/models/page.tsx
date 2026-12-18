import Link from 'next/link';
import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoAIModelsSettings } from '../../../components/demos';

export const metadata = {
  title: 'AI Gateway & Models',
  description: 'Configure the 7 AI Gateway model slots, local and cloud presets, hardware sizing, and OpenAI-compatible endpoints.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <Link href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </Link>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">
          AI Gateway
        </h1>
        <p className="mt-4 text-lg text-text-muted">
          Connect SourcePrep to the LLMs that power deep enrichment, code reasoning, and large-context synthesis.
        </p>

        <div className="mt-8 prose  max-w-none">
          <p>
            SourcePrep uses a tiered architecture where different model slots handle different jobs based on their strengths.
            The AI Gateway is where you wire each slot to an endpoint (Ollama Cloud, OpenRouter, a local Ollama instance, or any OpenAI-compatible server).
            You can run everything with a single model in a pinch, but a small stack gives you the best speed / cost / quality balance.
          </p>

          <AnchorHeading id="recommended-stack" level="h2">Recommended stack (cloud-first)</AnchorHeading>
          <p>
            The simplest setup that performs well today. Ollama Cloud handles the bulk of the work; OpenRouter picks up large-context synthesis where its long context window helps.
          </p>

          <div className="my-6 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-text">
                  <th className="py-2 pr-4 font-medium">Slot</th>
                  <th className="py-2 pr-4 font-medium">Endpoint</th>
                  <th className="py-2 pr-4 font-medium">Model</th>
                  <th className="py-2 font-medium">Why</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-semibold text-text">Fast</td>
                  <td className="py-2 pr-4">Ollama Cloud</td>
                  <td className="py-2 pr-4 font-mono text-xs">gemini-3-flash-preview:cloud</td>
                  <td className="py-2">Cheap and fast for cataloguing, intent detection, and tagging.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-semibold text-text">Code</td>
                  <td className="py-2 pr-4">Ollama Cloud</td>
                  <td className="py-2 pr-4 font-mono text-xs">qwen3-coder-next:cloud</td>
                  <td className="py-2">Strong code-aware reasoning for inferred-edge discovery (local fallback: <code>qwen3-coder:30b</code>).</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-semibold text-text">Thinking</td>
                  <td className="py-2 pr-4">Ollama Cloud</td>
                  <td className="py-2 pr-4 font-mono text-xs">kimi-k2.5:cloud</td>
                  <td className="py-2">Deep file reasoning and per-file swarm workers (local fallback: <code>gemma3:27b</code>).</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-semibold text-text">Swarm Coordinator</td>
                  <td className="py-2 pr-4">Ollama Cloud</td>
                  <td className="py-2 pr-4 font-mono text-xs">gemini-3-flash-preview:cloud</td>
                  <td className="py-2">Fast, JSON-reliable cluster routing and module synthesis (or inherit Thinking).</td>
                </tr>
              </tbody>
            </table>
          </div>

          <AnchorHeading id="simpler-stack" level="h2">Simpler stack (all Ollama Cloud)</AnchorHeading>
          <p>
            One endpoint, no API keys to juggle, no OpenRouter account needed. Slightly slower on the synthesis stage; perfectly fine for day-to-day use.
          </p>

          <div className="my-6 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-text">
                  <th className="py-2 pr-4 font-medium">Slot</th>
                  <th className="py-2 pr-4 font-medium">Endpoint</th>
                  <th className="py-2 pr-4 font-medium">Model</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-semibold text-text">Fast</td>
                  <td className="py-2 pr-4">Ollama Cloud</td>
                  <td className="py-2 pr-4 font-mono text-xs">gemini-3-flash-preview:cloud</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-semibold text-text">Code</td>
                  <td className="py-2 pr-4">Ollama Cloud</td>
                  <td className="py-2 pr-4 font-mono text-xs">qwen3-coder-next:cloud</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-semibold text-text">Thinking</td>
                  <td className="py-2 pr-4">Ollama Cloud</td>
                  <td className="py-2 pr-4 font-mono text-xs">kimi-k2.5:cloud</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-semibold text-text">Swarm Coordinator</td>
                  <td className="py-2 pr-4">Ollama Cloud</td>
                  <td className="py-2 pr-4 font-mono text-xs">gemini-3-flash-preview:cloud (or inherit Thinking)</td>
                </tr>
              </tbody>
            </table>
          </div>

          <AnchorHeading id="local-only-stack" level="h2">Local-only stack (no cloud)</AnchorHeading>
          <p>
            Fully offline. <span className="font-semibold text-text">GPU strongly recommended (32 GB+ unified memory or 24 GB+ VRAM)</span> — Ollama falls back to CPU when no GPU is present, which is too slow on 12B–30B models for practical indexing. The <span className="font-semibold text-text">Gemma 3</span> and <span className="font-semibold text-text">Qwen3-Coder</span> families are the preset local baselines with reliable JSON output.
          </p>
          <ul className="mt-3 list-disc pl-6 space-y-2 text-sm">
            <li><span className="font-semibold text-text">Fast / Small:</span> <code>gemma3:12b</code> — cataloguing, intent, tagging. Acts as single-model fallback if Thinking is unset.</li>
            <li><span className="font-semibold text-text">Code:</span> <code>qwen3-coder:30b</code> — inferred-edge discovery on AST gaps. Falls back to Fast if unset.</li>
            <li><span className="font-semibold text-text">Thinking / Large:</span> <code>gemma3:27b</code> — deep enrichment, clustering, and swarm workers.</li>
            <li><span className="font-semibold text-text">Swarm Coordinator:</span> inherits Thinking (<code>gemma3:27b</code>) by default.</li>
          </ul>
          <p className="mt-3 text-sm text-text-muted">
            SourcePrep runs one stage at a time, so you only need enough VRAM for the single largest model — not all models stacked together. However, mixing different local models (<code>gemma3:12b</code>, <code>gemma3:27b</code>, <code>qwen3-coder:30b</code>) on a single GPU incurs VRAM swap latency between stages. See <a href="/how-it-works/dynamic-model-loading" className="text-primary hover:underline">Dynamic Model Loading</a> for swap behavior.
          </p>

          <hr className="my-8 border-border" />

          <AnchorHeading id="model-slots" level="h2">Model Slots Explained</AnchorHeading>
          <p>
            SourcePrep defines seven model slots in <span className="font-semibold text-text">Settings → AI Models</span>: Search embeddings, Fast &amp; parsing, and Deep reasoning under Models; Code and Swarm coordinator under More roles; and the two optional archeology roles under Reverse engineering. The stacks above call Fast &amp; parsing &quot;Fast&quot; and Deep reasoning &quot;Thinking&quot;.
          </p>

          <div className="not-prose">
            <DemoAIModelsSettings />
            <p className="text-xs text-text-subtle italic -mt-4">
              Live preview: Configure the model slots in the dashboard.
            </p>
          </div>

          <div className="space-y-6">
            <div>
              <h3 className="text-lg font-semibold">1. Search embeddings (Required)</h3>
              <p className="text-sm text-text-muted mb-2"><code>Default: nomic-ai/nomic-embed-text-v1.5 (built-in ONNX, CPU)</code></p>
              <p>
                Converts code and documentation into vectors for semantic search.
                SourcePrep supports three tiers — pick the one that fits your hardware:
              </p>
              <ul className="mt-3 space-y-2 text-sm list-disc pl-5">
                <li>
                  <span className="font-semibold text-text">nomic-embed-code via Ollama</span> — an option for GPU users.
                  Code-specialized model (7B Qwen2 backbone). When it is configured under the
                  <code className="text-xs">manutic/nomic-embed-code</code> name, SourcePrep does not yet add the model&apos;s query prefix, which lowers retrieval quality. ~4 GB download. GPU strongly recommended (Ollama silently falls back to CPU, but a 7B model is too slow on CPU for practical indexing).{' '}
                  <code className="text-xs">ollama pull manutic/nomic-embed-code</code>
                </li>
                <li>
                  <span className="font-semibold text-text">nomic-embed-text via Ollama</span> — good quality, much smaller (~274 MB).
                  Works with or without a GPU. Good for mixed text/code repos.{' '}
                  <code className="text-xs">ollama pull nomic-embed-text</code>
                </li>
                <li>
                  <span className="font-semibold text-text">Built-in ONNX (default)</span> — the same nomic-embed-text model shipped
                  as a ~132 MB quantized ONNX file. <span className="font-semibold text-text">Runs on CPU by default with automatic GPU acceleration (CoreML/CUDA/DirectML) when available</span> —
                  no Ollama, no external service. Downloads automatically on first build and is cached
                  at <code className="text-xs">~/.cache/huggingface/</code>.
                  CPU inference is perfectly fine: embedding happens at build time (not per-query),
                  and query-time embedding takes under 10 ms regardless.
                </li>
              </ul>
              <p className="mt-3 text-sm text-text-muted">
                See the <a href="/how-it-works/embeddings" className="text-primary hover:underline">Embedding Models guide</a> for
                setup instructions and a full comparison table.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">2. Fast &amp; parsing</h3>
              <p className="text-sm text-text-muted mb-2"><code>Recommended: gemini-3-flash-preview:cloud</code> (cloud) or <code>gemma3:12b</code> (local)</p>
              <p>
                A high-speed model used for background tasks like file cataloguing,
                tagging, and intent detection during indexing. If you only configure
                this one slot, it also handles Deep reasoning work as a fallback.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">3. Code</h3>
              <p className="text-sm text-text-muted mb-2"><code>Recommended: qwen3-coder-next:cloud</code> (cloud) or <code>qwen3-coder:30b</code> (local)</p>
              <p>
                A code-specialized slot used for code-aware analysis like inferred-edge
                discovery (which call edges the AST parser missed). Falls back to the
                Fast &amp; parsing model if not configured.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">4. Deep reasoning</h3>
              <p className="text-sm text-text-muted mb-2"><code>Recommended: kimi-k2.5:cloud</code> (cloud) or <code>gemma3:27b</code> (local)</p>
              <p className="text-sm text-text-muted mb-2"><code>BYOK examples: gpt-4.1-mini, claude-sonnet-4.6, gemini-2.5-flash</code></p>
              <p>
                The reasoning model used for deep enrichment, clustering, and
                deep analysis. It takes each file with its neighbor context and produces
                extended summaries and domain tags. For BYOK, any mid-tier cloud model
                works well — you don&apos;t need the most expensive option.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">5. Swarm coordinator (optional)</h3>
              <p className="text-sm text-text-muted mb-2"><code>Recommended: gemini-3-flash-preview:cloud</code> (cloud) or inherits from Deep reasoning</p>
              <p>
                Used during the Group Reasoning stage for cluster routing and
                large-context synthesis when swarm mode is enabled. Leave it inheriting
                from Thinking for simpler setups, or assign a fast JSON-reliable model.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">6. Subsystem archeologist (optional)</h3>
              <p className="text-sm text-text-muted mb-2"><code>Recommended: kimi-k2.5:cloud</code> (cloud) or <code>gemma3:27b</code> (local)</p>
              <p>
                Drives Deep Codebase Archeology workers by sending full structural subsystems
                in a single pass to produce subsystem blueprints, protocols, and invariant records.
                Assign a large-context model (200K+ tokens recommended).
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">7. Archeology coordinator (optional)</h3>
              <p className="text-sm text-text-muted mb-2"><code>Recommended: gemini-3-flash-preview:cloud</code> (cloud) or inherits Subsystem Archeologist</p>
              <p>
                Merges subsystem blueprints into cross-boundary protocols and runs verification
                checks during Tier 4 Deepening. Inherits from Subsystem Archeologist by default.
              </p>
            </div>
          </div>

          <div className="mt-6 rounded-lg border border-border bg-surface p-4 text-sm">
            <span className="font-semibold text-text">Context Compression</span> is
            not a model slot — it&apos;s a built-in feature that runs alongside
            the slots above. It uses structural Level-of-Detail rendering —
            no model needed. <a href="/how-it-works/compression" className="text-primary hover:underline">Read the compression guide →</a>
          </div>

          <div className="mt-8 rounded-lg bg-surface border border-border p-4">
            <h4 className="font-semibold flex items-center gap-2">
              <span className="text-xl">💡</span>
              Single Model Fallback
            </h4>
            <p className="mt-2 text-sm">
              If you only have resources to run one model (e.g., <code>gemma3:12b</code>), SourcePrep will use it for both &quot;Fast&quot; and &quot;Thinking&quot; tasks.
              Select the same endpoint and model for both slots in the settings.
            </p>
          </div>

          <hr className="my-12 border-border" />

          <AnchorHeading id="managing-endpoints" level="h2">Managing Endpoints</AnchorHeading>
          <p>
            SourcePrep isn't tied to one provider. The <span className="font-semibold text-text">Providers</span> section of the AI Models settings lets you connect Ollama, LM Studio, Anthropic, Google Gemini, OpenAI, Azure OpenAI, or any OpenAI-compatible API.
          </p>

          <AnchorHeading id="adding-endpoint" level="h3" className="text-xl font-semibold mt-8 mb-4">Adding a Custom Endpoint</AnchorHeading>
          <p>
            To add a local server (like LM Studio or vLLM) or a cloud provider (like Groq or OpenRouter):
          </p>
          <ol className="list-decimal pl-5 mt-2 space-y-2">
            <li>Go to <span className="font-semibold text-text">Providers</span> and click <span className="font-semibold text-text">Connect a provider</span>.</li>
            <li><span className="font-semibold text-text">Name:</span> Give it a recognizable name (e.g., "LM Studio Local").</li>
            <li><span className="font-semibold text-text">Type:</span> Select <code>OpenAI-compatible</code> for most generic servers. Ollama and LM Studio have their own types.</li>
            <li><span className="font-semibold text-text">URL:</span> Enter the base URL.
              <ul className="list-disc pl-5 mt-1 text-sm text-text-muted">
                <li>Ollama: <code>http://localhost:11434</code></li>
                <li>LM Studio: <code>http://localhost:1234</code></li>
                <li>vLLM: <code>http://localhost:8000/v1</code></li>
              </ul>
            </li>
            <li><span className="font-semibold text-text">API key:</span> Required for cloud providers; often optional ("sk-dummy") for local servers.</li>
          </ol>

          <AnchorHeading id="testing-connection" level="h3" className="text-xl font-semibold mt-8 mb-4">Testing Connections</AnchorHeading>
          <p>
            The provider sheet&apos;s <span className="font-semibold text-text">Test &amp; connect</span> button tests the connection before it saves. Later you can use Test connection in a provider&apos;s menu, or Test again in a model role&apos;s menu. This performs a lightweight "handshake" (usually a list models call or a tiny completion) to verify:
          </p>
          <ul className="list-disc pl-5 mt-2 space-y-2">
            <li>The server is reachable.</li>
            <li>The API key is valid.</li>
            <li>The specific model name you entered exists on that server.</li>
          </ul>
          <div className="mt-4 p-4 rounded-md border border-warning/20 bg-warning/5 text-sm text-warning-text">
            <span className="font-semibold text-text">Troubleshooting Tip:</span> If a test fails, check your CORS settings if the server is running on a different port, or verify the container is exposing the port to localhost.
          </div>
        </div>
      </div>
    </div>
  );
}
