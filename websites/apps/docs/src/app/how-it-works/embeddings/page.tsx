"use client";

import { AnchorHeading } from '../../../components/AnchorHeading';
import { ConceptPageShell } from '../../../components/ConceptPageShell';

const SECTIONS = [
  { id: 'tiers',         label: 'Three Tiers at a Glance' },
  { id: 'cpu-is-fine',   label: 'Why CPU Is Fine' },
  { id: 'configuration', label: 'Configuration & API' },
];

export default function Page() {
  return (
    <ConceptPageShell
      subtitle="How It Works"
      title="Built-in Embeddings"
      description="Three embedding tiers — from the built-in ONNX embedder (CPU by default, automatic GPU acceleration when available) to Ollama-hosted embedding models."
      sections={SECTIONS}
    >
        <section>
          <AnchorHeading id="tiers" level="h2">Three tiers at a glance</AnchorHeading>

          <div className="mt-6 space-y-4">
            {/* Tier 1 — manutic/nomic-embed-code */}
            <div className="rounded-lg border border-border bg-surface p-5">
              <div className="flex items-center gap-2 mb-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-text-muted px-2 py-0.5 rounded-full bg-surface-raised border border-border">GPU Option</span>
                <code className="text-sm font-mono font-semibold">manutic/nomic-embed-code</code>
                <span className="text-xs text-text-muted ml-auto">via Ollama · ~4 GB</span>
              </div>
              <p className="text-sm text-text-muted leading-relaxed">
                Code-specialized model built on a 7B-parameter backbone (Qwen2). Useful for very
                large code-heavy repositories where code-specific pretraining helps. In internal
                retrieval checks, the built-in ONNX model scored slightly higher, so treat this as
                a flexibility option rather than a blanket quality upgrade.{' '}
                <span className="font-semibold text-text">GPU strongly recommended:</span> Ollama
                falls back to CPU when no GPU is present, making a 7B model too slow for practical
                indexing of large repositories.
              </p>
              <div className="mt-3 flex flex-wrap gap-4 text-xs text-text-muted">
                <span>3,584-dim embeddings (Matryoshka-truncated to 768)</span>
                <span>·</span>
                <span>GPU recommended (Ollama)</span>
                <span>·</span>
                <span>~4 GB download</span>
              </div>
            </div>

            {/* Tier 2 — nomic-embed-text via Ollama */}
            <div className="rounded-lg border border-border bg-surface p-5">
              <div className="flex items-center gap-2 mb-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-text-muted px-2 py-0.5 rounded-full bg-surface-raised border border-border">GPU Optional</span>
                <code className="text-sm font-mono font-semibold">nomic-embed-text</code>
                <span className="text-xs text-text-muted ml-auto">via Ollama · ~274 MB</span>
              </div>
              <p className="text-sm text-text-muted leading-relaxed">
                General-purpose text and code embedding model with a small footprint. Works well
                when you already run Ollama without a dedicated GPU or index mixed code and
                documentation.
              </p>
              <div className="mt-3 flex flex-wrap gap-4 text-xs text-text-muted">
                <span>768-dim embeddings</span>
                <span>·</span>
                <span>Ollama required</span>
                <span>·</span>
                <span>~274 MB download</span>
              </div>
            </div>

            {/* Tier 3 — Built-in ONNX */}
            <div className="rounded-lg border border-primary/30 bg-primary/5 p-5">
              <div className="flex items-center gap-2 mb-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-primary px-2 py-0.5 rounded-full bg-primary/10 border border-primary/20">Default</span>
                <code className="text-sm font-mono font-semibold">nomic-ai/nomic-embed-text-v1.5</code>
                <span className="text-xs text-text-muted ml-auto">Built-in ONNX · ~132 MB</span>
              </div>
              <p className="text-sm text-text-muted leading-relaxed">
                Quantized ONNX build downloaded automatically from HuggingFace Hub on first build.{' '}
                <span className="font-semibold text-text">Runs on CPU by default and automatically
                enables GPU acceleration (CoreML on Apple Silicon, CUDA on NVIDIA, DirectML on
                Windows) when available</span>, with no Ollama or external service required.
              </p>
              <div className="mt-3 flex flex-wrap gap-4 text-xs text-text-muted">
                <span>768-dim embeddings</span>
                <span>·</span>
                <span>CPU default · Auto GPU when available</span>
                <span>·</span>
                <span>~132 MB one-time download</span>
                <span>·</span>
                <span>Cached at <code>~/.cache/huggingface/</code></span>
              </div>
            </div>
          </div>

          {/* Comparison table */}
          <div className="mt-8 overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className="text-left py-2 pr-4 font-medium text-text">Model</th>
                  <th scope="col" className="text-left py-2 pr-4 font-medium text-text">Size</th>
                  <th scope="col" className="text-left py-2 pr-4 font-medium text-text">GPU</th>
                  <th scope="col" className="text-right py-2 pr-4 font-medium text-text">Fixture R@1</th>
                  <th scope="col" className="text-right py-2 pr-4 font-medium text-text">Fixture p50</th>
                  <th scope="col" className="text-left py-2 font-medium text-text">Best for</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">manutic/nomic-embed-code</td>
                  <td className="py-2 pr-4 text-text-muted">~4 GB</td>
                  <td className="py-2 pr-4 text-text-muted">Recommended</td>
                  <td className="py-2 pr-4 text-right text-text-muted">82.1%</td>
                  <td className="py-2 pr-4 text-right text-text-muted">~148 ms</td>
                  <td className="py-2 text-text-muted">Large code repos, Ollama users</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">nomic-embed-text</td>
                  <td className="py-2 pr-4 text-text-muted">~274 MB</td>
                  <td className="py-2 pr-4 text-text-muted">Optional</td>
                  <td className="py-2 pr-4 text-right text-text-muted">82.1%</td>
                  <td className="py-2 pr-4 text-right text-text-muted">~25 ms</td>
                  <td className="py-2 text-text-muted">Mixed repos, Ollama users</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">nomic-ai/nomic-embed-text-v1.5</td>
                  <td className="py-2 pr-4 text-text-muted">~132 MB</td>
                  <td className="py-2 pr-4 text-text-muted">Not required (auto if available)</td>
                  <td className="py-2 pr-4 text-right font-semibold text-primary">84.6%</td>
                  <td className="py-2 pr-4 text-right text-text-muted">~7 ms</td>
                  <td className="py-2 text-text-muted">Zero-config default</td>
                </tr>
              </tbody>
            </table>
            <p className="mt-2 text-xs text-text-muted">
              Internal development fixture: 39 code-retrieval queries across 22 files (R@1 = top-1
              hit rate; p50 = median embed + search latency). Actual latency and accuracy vary by
              hardware and repository.
            </p>
          </div>
        </section>

        {/* Why CPU is fine */}
        <section>
          <AnchorHeading id="cpu-is-fine" level="h2">Why CPU inference works for the built-in model</AnchorHeading>
          <p className="mt-3 text-text-muted leading-relaxed">
            Bulk embedding runs at index build time, and subsequent incremental builds re-embed only
            changed files. When ONNX Runtime detects CoreML, CUDA, or DirectML it uses hardware
            acceleration automatically; otherwise CPU execution handles incremental updates and
            queries cleanly.
          </p>
          <p className="mt-3 text-text-muted leading-relaxed">
            At search time, only the short query string is embedded into a single 768-dimensional
            vector, so query embedding latency remains negligible on CPU.
          </p>
          <div className="mt-4 rounded-lg border border-border bg-surface p-4 text-sm text-text-muted">
            <span className="font-semibold text-text">Summary:</span> Keep the built-in ONNX model
            unless you specifically want Ollama to host embeddings;{' '}
            <code>manutic/nomic-embed-code</code> is an optional code-specialized alternative for
            GPU-equipped Ollama setups.
          </div>
        </section>

        {/* Configuration & API pointer */}
        <section>
          <AnchorHeading id="configuration" level="h2">Configuration &amp; API</AnchorHeading>
          <p className="mt-3 text-text-muted leading-relaxed">
            Step-by-step setup for all three tiers (including <code>ollama pull</code> commands,
            <code>prep models</code> pre-downloading, and full rebuild requirements) lives in{' '}
            <a href="/guides/models#embedding-model" className="text-primary hover:underline">
              AI Gateway (Models)
            </a>
            . Programmatic callers can inspect cache readiness via{' '}
            <code>GET /embedding/status</code> or trigger a blocking download via{' '}
            <code>POST /embedding/download</code> on the local daemon.
          </p>
        </section>
    </ConceptPageShell>
  );
}
