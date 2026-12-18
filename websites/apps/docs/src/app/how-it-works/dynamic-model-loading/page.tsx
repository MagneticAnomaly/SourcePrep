import { AnchorHeading } from '../../../components/AnchorHeading';
import { ConceptPageShell } from '../../../components/ConceptPageShell';
import { DemoAdvancedLLMSettings } from '../../../components/demos';

const SECTIONS = [
  { id: 'should-you',         label: 'Should You Run Local?' },
  { id: 'recommended-models', label: 'Recommended Models' },
  { id: 'how-it-works',       label: 'How Dynamic Loading Works' },
  { id: 'provider-support',   label: 'Provider Support' },
  { id: 'always-available',   label: 'Persistent Models' },
  { id: 'recommended-setups', label: 'Recommended Setups' },
  { id: 'mlx-vs-gguf',        label: 'MLX vs GGUF' },
  { id: 'pipeline-safety',    label: 'Pipeline Safety' },
];

export default function Page() {
  return (
    <ConceptPageShell
      subtitle="How It Works"
      title="Dynamic Model Loading"
      description="Running SourcePrep's pipeline against models on your own hardware — when it's worth it, what to run, and how SourcePrep handles model swapping for you."
      sections={SECTIONS}
    >
        <div className="prose max-w-none">

          {/* ── Should you even run local? ── */}
          <AnchorHeading id="should-you" level="h2">Should you run local LLMs at all?</AnchorHeading>
          <p>
            For most users, no. While SourcePrep is designed local-first architecturally, for most
            users a cloud service like Ollama&apos;s cloud will provide faster and better intelligence
            and — importantly — the concurrency needed for swarm aggregation.
          </p>
          <p>Running local makes sense when:</p>
          <ul>
            <li>You have a hard requirement that no codebase data leaves your machine.</li>
            <li>You&apos;re on a low-/no-connectivity setup and need to keep working.</li>
            <li>You already own a Mac with 32GB+ unified memory or a 24GB+ NVIDIA GPU, and want to use it.</li>
          </ul>

          <div className="my-6 rounded-lg border border-warning/30 bg-warning/5 p-4">
            <p className="text-sm">
              <span className="font-semibold text-warning">Hardware floor:</span>{' '}
              Don&apos;t try to run SourcePrep&apos;s pipeline against local LLMs on a 16GB Mac
              (or anything similar). The pipeline drives 12B+ parameter models with long context
              windows; 16GB just doesn&apos;t have the headroom. Use cloud LLMs at that scale —
              they&apos;ll be faster, more reliable, and won&apos;t lock up your machine.
            </p>
          </div>

          {/* ── Recommended models ── */}
          <AnchorHeading id="recommended-models" level="h2">Recommended models</AnchorHeading>
          <p>
            SourcePrep&apos;s pipeline runs reasoning and code-generation tasks that benefit from
            capable instruction-tuned models. For local runs, our current presets use{' '}
            <strong>Gemma 3</strong> (<code>gemma3:12b</code> and <code>gemma3:27b</code>) and{' '}
            <strong>Qwen3 Coder 30B</strong> (<code>qwen3-coder:30b</code>), or custom Ollama/LM Studio
            models of matching size.
          </p>

          <div className="my-6 overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="border-b border-border text-left text-text">
                  <th scope="col" className="py-2 pr-4 font-medium">Model</th>
                  <th scope="col" className="py-2 pr-4 font-medium">Slot</th>
                  <th scope="col" className="py-2 font-medium">When to pick it</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-primary whitespace-nowrap">gemma3:12b</td>
                  <td className="py-2 pr-4">Fast / Small</td>
                  <td className="py-2">Local cataloguing and fast-sync passes on 24GB–32GB machines.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono whitespace-nowrap">gemma3:27b</td>
                  <td className="py-2 pr-4">Large / Thinking / Coordinator</td>
                  <td className="py-2">Local deep enrichment, clustering, and synthesis on 32GB+ unified memory or 24GB+ GPUs.</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono whitespace-nowrap">qwen3-coder:30b</td>
                  <td className="py-2 pr-4">Code</td>
                  <td className="py-2">Local code-aware inferred-edge and refactor analysis on 32GB+ machines or workstations.</td>
                </tr>
              </tbody>
            </table>
          </div>

          <p className="text-sm text-text-muted">
            SourcePrep auto-scales context windows and output token budgets per task and available
            host VRAM before loading each slot. Smaller context windows save memory but cap how much
            surrounding code the agent can inspect in a single pass.
          </p>

          {/* ── How dynamic loading works ── */}
          <AnchorHeading id="how-it-works" level="h2">How dynamic loading works</AnchorHeading>
          <p>
            SourcePrep&apos;s pipeline runs several different LLM tasks per project — fast file
            cataloguing, deeper reasoning passes, code-aware refactor planning, etc. On a single
            machine you can&apos;t keep every model resident, so SourcePrep loads, unloads, and
            re-warms models between stages on your behalf.
          </p>

          <ol className="space-y-2">
            <li><strong>Stage starts</strong> — the orchestrator picks the model for the upcoming task.</li>
            <li><strong>Room check</strong> — if a different model is currently loaded and the next task uses a different one, the loaded model is unloaded first.</li>
            <li><strong>Preload</strong> — the new model is loaded into memory, with the right context length, before the stage executes.</li>
            <li><strong>Ready</strong> — the stage runs.</li>
            <li><strong>Next stage</strong> — if the same model is needed again, it stays put. Otherwise the cycle repeats.</li>
          </ol>

          <p>
            None of this requires manual intervention — you configure your endpoints and models
            once and SourcePrep handles the choreography per run.
          </p>

          <div className="not-prose">
            <DemoAdvancedLLMSettings />
            <p className="text-xs text-text-subtle italic -mt-4">
              The Advanced LLM Settings panel — cloud token-safety limits and the max thinking budget live here. Per-slot &quot;Always Available&quot; toggles (which keep a model resident in VRAM) live on each model slot in the AI Gateway, not here.
            </p>
          </div>

          {/* ── Provider support ── */}
          <AnchorHeading id="provider-support" level="h2">Provider support</AnchorHeading>
          <p>
            Both Ollama and LM Studio are fully supported peers — SourcePrep&apos;s pipeline calls
            the same load/unload/ensure-ready logic against either backend.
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
                  <td className="py-2 pr-4 text-success font-semibold">Supported</td>
                  <td className="py-2 pr-4 text-success font-semibold">Supported</td>
                  <td className="py-2">Cross-platform (macOS, Windows, Linux). Ollama&apos;s MLX support brings Apple Silicon performance close to LM Studio on equivalent models.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-primary">LM Studio</td>
                  <td className="py-2 pr-4 text-success font-semibold">Supported</td>
                  <td className="py-2 pr-4 text-success font-semibold">Built-in (Apple Silicon)</td>
                  <td className="py-2">Cross-platform (macOS, Windows, and Linux — MLX on Apple Silicon; llama.cpp/GGUF across macOS, Windows, and Linux). SourcePrep auto-sets context length on load; no manual UI fiddling required.</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-primary">Cloud APIs</td>
                  <td className="py-2 pr-4 text-text-muted">Automatic (always ready)</td>
                  <td className="py-2 pr-4 text-text-muted">Not supported</td>
                  <td className="py-2">No VRAM management needed. Recommended for most users.</td>
                </tr>
              </tbody>
            </table>
          </div>

          <p className="text-sm text-text-muted">
            On Apple Silicon, both backends now run MLX-quantized models. Pick whichever you&apos;re
            already comfortable with; the SourcePrep integration is the same either way.
          </p>

          {/* ── Always available ── */}
          <AnchorHeading id="always-available" level="h2">Persistent models</AnchorHeading>
          <p>
            Each model slot can be marked <strong>Always Available</strong> in the AI Models settings.
            SourcePrep then skips unloading that model after it is used, which avoids a cold
            start when stages cycle.
          </p>
          <p>
            SourcePrep does not measure VRAM yet. When a different local model has to load and no
            other loaded model can be unloaded instead, SourcePrep will:
          </p>
          <ul>
            <li>Temporarily unload the persistent model to make room.</li>
            <li>Try to reload it once the other model is released.</li>
            <li>Flag the eviction in its internal model status. The dashboard does not show this warning yet.</li>
          </ul>

          {/* ── Recommended setups ── */}
          <AnchorHeading id="recommended-setups" level="h2">Recommended setups</AnchorHeading>

          <AnchorHeading id="setup-mac-48gb" level="h3">Mac with 48–64GB unified memory</AnchorHeading>
          <div className="my-4 rounded-lg border border-border bg-surface p-4 space-y-2 text-sm">
            <div><span className="font-semibold text-primary">Slots:</span> <code>gemma3:12b</code> (Fast), <code>gemma3:27b</code> (Large), <code>qwen3-coder:30b</code> (Code) via Ollama or LM Studio</div>
            <p className="text-text-muted pt-2">
              These models fit with comfortable headroom. Pick either backend — both support MLX
              on Apple Silicon. You can mark the smaller model Always Available, but SourcePrep does
              not size VRAM yet, so it may still be unloaded while another local model loads and
              reloaded afterwards.
            </p>
          </div>

          <AnchorHeading id="setup-mac-32gb" level="h3">Mac with 32GB unified memory</AnchorHeading>
          <div className="my-4 rounded-lg border border-border bg-surface p-4 space-y-2 text-sm">
            <div><span className="font-semibold text-primary">Primary model:</span> <code>gemma3:12b</code> or <code>gemma3:27b</code> (or custom Ollama/LM Studio model of matching size)</div>
            <p className="text-text-muted pt-2">
              Workable when SourcePrep cycles one model at a time across stages rather than keeping
              multiple large models resident. If 32 GB feels constrained under long context windows,
              switch to the hybrid setup and route thinking/code slots to a cloud endpoint.
            </p>
          </div>

          <AnchorHeading id="setup-workstation" level="h3">Workstation with 96GB+ memory or a 48GB+ NVIDIA GPU</AnchorHeading>
          <div className="my-4 rounded-lg border border-border bg-surface p-4 space-y-2 text-sm">
            <div><span className="font-semibold text-primary">Slots:</span> <code>gemma3:27b</code> (Large/Coordinator) + <code>qwen3-coder:30b</code> (Code)</div>
            <p className="text-text-muted pt-2">
              At this scale you can run both the 27B reasoning model and the 30B code model with
              generous context budgets. Dynamic loading swaps cleanly between specialized reasoning
              and code models between stages.
            </p>
          </div>

          <AnchorHeading id="setup-hybrid" level="h3">Hybrid: local fast + cloud heavy</AnchorHeading>
          <div className="my-4 rounded-lg border border-border bg-surface p-4 space-y-2 text-sm">
            <div><span className="font-semibold text-primary">Fast / Local:</span> <code>gemma3:12b</code> (or <code>gemini-3-flash-preview:cloud</code> for Fast + Coordinator)</div>
            <div><span className="font-semibold text-primary">Thinking / Code / Archeology:</span> <code>kimi-k2.5:cloud</code> + <code>qwen3-coder-next:cloud</code></div>
            <p className="text-text-muted pt-2">
              Often the most pragmatic setup: keep a local model for high-volume fast-sync work (or
              use <code>gemini-3-flash-preview:cloud</code> for Fast + Coordinator) and route heavy
              reasoning and code stages to <code>kimi-k2.5:cloud</code> and{' '}
              <code>qwen3-coder-next:cloud</code>. No VRAM pressure, frontier-quality results where
              they matter, and your code index, AST graph, and embeddings stay local.
            </p>
          </div>

          {/* ── MLX backends ── */}
          <AnchorHeading id="mlx-vs-gguf" level="h2">MLX vs GGUF (Apple Silicon)</AnchorHeading>
          <p>
            On Apple Silicon both backends now offer MLX runtimes — Apple&apos;s ML framework
            optimised for unified memory. The performance gap that historically favored LM Studio
            has largely closed now that Ollama ships MLX support.
          </p>
          <p>
            Practically: pick whichever you already have installed. If neither, Ollama&apos;s CLI +
            REST API is easier to script and works the same on Mac, Linux, and Windows; LM Studio
            is the better choice if you prefer a GUI for browsing and downloading models. Both
            give SourcePrep the same dynamic-loading behaviour.
          </p>

          {/* ── Pipeline safety ── */}
          <AnchorHeading id="pipeline-safety" level="h2">Pipeline safety</AnchorHeading>
          <p>
            You can change your model configuration while a pipeline is running. A change saved
            in the dashboard does <strong>not pause</strong> the pipeline:
          </p>
          <ol className="space-y-2">
            <li>When you save a configuration change, the dashboard writes the new configuration without pausing or resuming the pipeline.</li>
            <li>Workers resolve their model from the saved configuration when a stage starts.</li>
            <li>The change takes effect at the next stage transition.</li>
          </ol>
          <p>
            This means you can switch endpoints or swap models mid-pipeline, and the new
            settings apply from the next stage.
          </p>

        </div>
    </ConceptPageShell>
  );
}
