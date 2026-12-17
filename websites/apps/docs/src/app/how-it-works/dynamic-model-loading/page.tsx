import type { Metadata } from 'next';
import { AnchorHeading } from '../../../components/AnchorHeading';
import { ConceptPageShell } from '../../../components/ConceptPageShell';
import { DemoAdvancedLLMSettings } from '../../../components/demos';

export const metadata: Metadata = {
  title: 'Dynamic Model Loading',
  description:
    'How SourcePrep loads, swaps, and manages local LLM slots across Ollama and LM Studio without overflowing VRAM.',
};

const SECTIONS = [
  { id: 'how-it-works',     label: 'How Dynamic Loading Works' },
  { id: 'provider-support', label: 'Provider Support' },
  { id: 'always-available', label: 'Persistent Models' },
  { id: 'mlx-vs-gguf',      label: 'MLX vs GGUF' },
  { id: 'pipeline-safety',  label: 'Pipeline Safety' },
];

export default function Page() {
  return (
    <ConceptPageShell
      subtitle="How It Works"
      title="Dynamic Model Loading"
      description="How SourcePrep loads, unloads, and pins local LLM slots across Ollama and LM Studio during multi-stage enrichment, and how local slots fit alongside BYOK cloud endpoints."
      sections={SECTIONS}
    >
        <div className="prose max-w-none">

          {/* ── How dynamic loading works ── */}
          <AnchorHeading id="how-it-works" level="h2">How dynamic loading works</AnchorHeading>
          <p>
            Your code index, AST graph, embeddings, compression, and SQLite memory always stay
            local. For the enrichment and reasoning stages, you can route slots to local/private
            models (Ollama or LM Studio) or bring-your-own-key cloud APIs (Ollama Cloud, Anthropic,
            OpenAI, Google).
          </p>
          <p>
            When running multiple local models on a single machine, you cannot always keep every
            model resident in VRAM at once. Because SourcePrep&apos;s pipeline executes one stage at
            a time, it loads, unloads, and pre-warms models between stages automatically:
          </p>

          <ol className="space-y-2">
            <li><strong>Stage starts</strong> — the orchestrator resolves the configured model slot for the upcoming task.</li>
            <li><strong>Room check</strong> — if a different local model is resident and the next stage needs another one, the loaded model is unloaded first.</li>
            <li><strong>Preload</strong> — the target model is loaded into memory with the stage&apos;s provisioned context window (up to 256K tokens on supported models) before execution begins.</li>
            <li><strong>Ready</strong> — the stage runs.</li>
            <li><strong>Next stage</strong> — if the next stage uses the same model, it stays loaded; otherwise SourcePrep swaps cleanly.</li>
          </ol>

          <p>
            For hardware sizing, model recommendations, and local-vs-cloud stack presets, see{' '}
            <a href="/guides/models" className="text-primary hover:underline">AI Gateway (Models)</a>.
          </p>

          <div className="not-prose">
            <DemoAdvancedLLMSettings />
            <p className="text-xs text-text-subtle italic -mt-4">
              The Advanced LLM Settings panel controls cloud token-safety limits and max thinking budget. Per-slot &quot;Always Available&quot; toggles live on each slot card in Settings → AI Models.
            </p>
          </div>

          {/* ── Provider support ── */}
          <AnchorHeading id="provider-support" level="h2">Provider support</AnchorHeading>
          <p>
            Both Ollama and LM Studio support dynamic load, unload, and readiness probing through the
            same orchestrator lifecycle. Cloud/BYOK endpoints require no VRAM management and remain
            ready across every stage.
          </p>

          <div className="my-6 overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="border-b border-border text-left text-text">
                  <th scope="col" className="py-2 pr-4 font-medium">Provider</th>
                  <th scope="col" className="py-2 pr-4 font-medium">Dynamic Loading</th>
                  <th scope="col" className="py-2 pr-4 font-medium">MLX Backend</th>
                  <th scope="col" className="py-2 font-medium">Notes</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-primary">Ollama</td>
                  <td className="py-2 pr-4 text-success font-semibold">Full</td>
                  <td className="py-2 pr-4 text-success font-semibold">Supported</td>
                  <td className="py-2">Runs on macOS, Windows, and Linux; MLX support on Apple Silicon provides fast unified-memory inference.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-primary">LM Studio</td>
                  <td className="py-2 pr-4 text-success font-semibold">Full</td>
                  <td className="py-2 pr-4 text-success font-semibold">Built-in (macOS)</td>
                  <td className="py-2">Cross-platform (macOS, Windows, and Linux). SourcePrep manages context length on load through LM Studio&apos;s HTTP API (<code>/api/v1/*</code>).</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-primary">BYOK Cloud APIs</td>
                  <td className="py-2 pr-4 text-text-muted">N/A (always ready)</td>
                  <td className="py-2 pr-4 text-text-muted">N/A</td>
                  <td className="py-2">Ollama Cloud, Anthropic, OpenAI, and Google via your own keys; no local VRAM swapping needed.</td>
                </tr>
              </tbody>
            </table>
          </div>

          <p className="text-sm text-text-muted">
            On Apple Silicon, both Ollama and LM Studio run MLX-quantized models with identical
            SourcePrep lifecycle handling.
          </p>

          {/* ── Always available ── */}
          <AnchorHeading id="always-available" level="h2">Persistent models</AnchorHeading>
          <p>
            One model slot can be marked <strong>Always Available</strong> in Settings → AI Models
            to stay resident between stages and skip cold-start reloads.
          </p>
          <p>If VRAM pressure forces an eviction, SourcePrep will:</p>
          <ul>
            <li>Temporarily unload the persistent model to make room for a larger task.</li>
            <li>Automatically reload it once the heavy task finishes.</li>
            <li>Show an eviction warning in the AI Gateway so you know it happened.</li>
          </ul>

          {/* ── MLX backends ── */}
          <AnchorHeading id="mlx-vs-gguf" level="h2">MLX vs GGUF (Apple Silicon)</AnchorHeading>
          <p>
            On Apple Silicon both backends offer MLX runtimes optimised for unified memory, closing
            the historical performance gap between LM Studio and Ollama.
          </p>
          <p>
            SourcePrep itself ships for macOS and Windows (with Linux planned) and talks to either
            backend over HTTP. Pick whichever runtime you prefer: Ollama&apos;s CLI and REST API are
            easy to script, while LM Studio provides a GUI for browsing and downloading weights.
          </p>

          {/* ── Pipeline safety ── */}
          <AnchorHeading id="pipeline-safety" level="h2">Pipeline safety</AnchorHeading>
          <p>
            Changing your model configuration while a pipeline is running could cause the next
            stage to resolve to a different (or missing) model. SourcePrep handles this with a
            <strong> pipeline-safe mode switch</strong>:
          </p>
          <ol className="space-y-2">
            <li>When you save a configuration change, SourcePrep <strong>pauses</strong> any active pipeline stages.</li>
            <li>The new configuration is written atomically.</li>
            <li>SourcePrep verifies the next stage&apos;s model is available under the new config.</li>
            <li>The pipeline <strong>resumes</strong> from where it left off.</li>
          </ol>
          <p>
            This means you can safely switch endpoints, swap models, or move between Structured
            and Assigned mode — even mid-pipeline — without data loss or crashes.
          </p>

        </div>
    </ConceptPageShell>
  );
}
