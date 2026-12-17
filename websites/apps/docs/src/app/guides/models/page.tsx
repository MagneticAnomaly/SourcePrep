import { RECOMMENDED_MODELS, STACK_PRESETS } from '@prep/ui';
import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoAIModelsSettings } from '../../../components/demos';

export const metadata = {
  title: 'AI Gateway and Models — SourcePrep Docs',
  description: 'Configure the 7 model slots, stack presets, embedding tiers, local hardware setups, and OpenAI-compatible endpoints in SourcePrep.',
};

const SLOT_TABLE_ROWS = [
  {
    key: 'small',
    tier: 'Tier 2',
    label: 'Single / Fast Model',
    purpose: 'File cataloguing, intent routing, and tagging; acts as fallback if Thinking Model is unset.',
  },
  {
    key: 'large',
    tier: 'Tier 2',
    label: 'Thinking Model',
    purpose: 'Deep file enrichment, module clustering, and swarm workers.',
  },
  {
    key: 'code',
    tier: 'Tier 3',
    label: 'Code Model (Optional)',
    purpose: 'Code-specialized inferred-edge discovery; inherits from Fast Model if unset.',
  },
  {
    key: 'coordinator',
    tier: 'Tier 3',
    label: 'Swarm Coordinator (Optional)',
    purpose: 'Cluster routing and module synthesis; inherits from Thinking Model by default.',
  },
  {
    key: 'frontier_archeology',
    tier: 'Tier 4',
    label: 'Subsystem Archeologist (Optional)',
    purpose: 'Large-context worker analyzing full structural subsystems during Deep Codebase Archeology.',
  },
  {
    key: 'frontier_archeology_coordinator',
    tier: 'Tier 4',
    label: 'Archeology Coordinator (Optional)',
    purpose: 'Protocol synthesis and verification across subsystem blueprints; inherits from Subsystem Archeologist by default.',
  },
] as const;

function splitRecommendations(models: string[] = []): { primary: string; localAlt: string } {
  const cloud = models.filter((m) => m.includes(':cloud'));
  const local = models.filter((m) => !m.includes(':cloud'));
  return {
    primary: cloud.join(', ') || models[0] || '—',
    localAlt: local.join(', ') || '—',
  };
}

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">
          AI Gateway and Models
        </h1>
        <p className="mt-4 text-lg text-text-muted">
          Choose a stack preset, configure the 7 model slots, pick an embedding tier, and connect Ollama, LM Studio, or cloud endpoints.
        </p>

        <div className="mt-8 prose max-w-none">
          <p>
            SourcePrep routes pipeline tasks across 7 model slots organized into four tiers in <span className="font-semibold text-text">Settings → AI Models</span>. Each slot can point to Ollama Cloud, OpenRouter, a local Ollama or LM Studio instance, or any OpenAI-compatible server.
          </p>

          <AnchorHeading id="stack-presets" level="h2">Choose a stack preset</AnchorHeading>
          <p>
            Use the <span className="font-semibold text-text">Apply a stack preset</span> menu at the top of <span className="font-semibold text-text">Settings → AI Models</span> to populate compatible slots automatically from your configured endpoints:
          </p>

          <div className="my-6 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-text">
                  <th scope="col" className="py-2 pr-4 font-medium">Preset</th>
                  <th scope="col" className="py-2 font-medium">Behavior</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                {STACK_PRESETS.map((preset) => (
                  <tr key={preset.value} className="border-b border-border/50">
                    <td className="py-2 pr-4 font-semibold text-text whitespace-nowrap">{preset.label}</td>
                    <td className="py-2">{preset.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p>
            When matching endpoint models, the AI Gateway selects from the recommended preset list below (rendered directly from <code>@prep/ui</code>):
          </p>

          <div className="my-6 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-text">
                  <th scope="col" className="py-2 pr-4 font-medium">Slot</th>
                  <th scope="col" className="py-2 pr-4 font-medium">Cloud preset</th>
                  <th scope="col" className="py-2 pr-4 font-medium">Local fallback</th>
                  <th scope="col" className="py-2 font-medium">Role</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                {SLOT_TABLE_ROWS.map((row) => {
                  const recs = splitRecommendations(RECOMMENDED_MODELS[row.key]);
                  return (
                    <tr key={row.key} className="border-b border-border/50">
                      <td className="py-2 pr-4 font-semibold text-text">
                        <div>{row.label}</div>
                        <div className="text-xs font-normal text-text-subtle">{row.tier}</div>
                      </td>
                      <td className="py-2 pr-4 font-mono text-xs">{recs.primary}</td>
                      <td className="py-2 pr-4 font-mono text-xs">{recs.localAlt}</td>
                      <td className="py-2 text-xs">{row.purpose}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="not-prose">
            <DemoAIModelsSettings />
            <p className="text-xs text-text-subtle italic -mt-4">
              Live preview: Configure model tiers and presets in Settings → AI Models.
            </p>
          </div>

          <hr className="my-8 border-border" />

          <AnchorHeading id="embedding-model" level="h2">Configure your embedding tier</AnchorHeading>
          <p>
            Tier 1 requires an embedding model to vectorize files for semantic search. Choose one of three options in <span className="font-semibold text-text">Settings → AI Models → Embedding Model</span>:
          </p>

          <AnchorHeading id="embedding-onnx" level="h3">Built-in ONNX (default, zero setup)</AnchorHeading>
          <p>
            Default for all new installs: SourcePrep downloads quantized <code>nomic-ai/nomic-embed-text-v1.5</code> (~132 MB) from Hugging Face on the first build and caches it at <code>~/.cache/huggingface/hub/</code>. No Ollama service is needed. To pre-download before indexing:
          </p>
          <pre className="rounded-lg bg-surface-raised border border-border p-4 text-sm"><code>prep models</code></pre>
          <p className="text-sm text-text-muted">
            You can also trigger the download in the dashboard under <span className="font-semibold text-text">Settings → AI Models → Embedding Model → Download from HF</span>.
          </p>

          <AnchorHeading id="embedding-ollama" level="h3">Ollama embedding options</AnchorHeading>
          <ol className="list-decimal pl-5 space-y-2 text-sm text-text-muted">
            <li>
              Pull a model with Ollama:
              <ul className="list-disc pl-5 mt-1 space-y-1">
                <li>
                  <span className="font-semibold text-text"><code>nomic-embed-text</code> (~274 MB, GPU optional):</span>{' '}
                  <code>ollama pull nomic-embed-text</code>
                </li>
                <li>
                  <span className="font-semibold text-text"><code>nomic-embed-code</code> (~4 GB, GPU recommended):</span>{' '}
                  <code>ollama pull manutic/nomic-embed-code</code>
                </li>
              </ul>
            </li>
            <li>In the dashboard, open <span className="font-semibold text-text">Settings → AI Models → Embedding Model → Use Endpoint</span> and pick your Ollama endpoint.</li>
            <li>Trigger a full rebuild (<code>prep build --full</code>) — embeddings from different models have incompatible vector spaces and cannot be mixed.</li>
          </ol>
          <p className="text-sm text-text-muted">
            See <a href="/how-it-works/embeddings" className="text-primary hover:underline">Built-in Embeddings</a> for benchmark and vector-dimension trade-offs.
          </p>

          <hr className="my-8 border-border" />

          <AnchorHeading id="hardware-setups" level="h2">Hardware sizing for local setups</AnchorHeading>
          <p>
            Local enrichment stages use 14B–35B+ models with long context windows. Systems with 16 GB RAM lack headroom for full local runs and work best on cloud presets or a hybrid split. Pick a local hardware profile that matches your memory budget:
          </p>

          <div className="space-y-4 my-4">
            <div className="rounded-lg border border-border bg-surface p-4 text-sm">
              <div className="font-semibold text-text">Mac with 48–64 GB unified memory</div>
              <p className="text-text-muted mt-1 mb-0">
                Run <code>qwen3.5:35b-a3b</code> (~24 GB at 256K context) or <code>gemma3:27b</code> across all slots via Ollama or LM Studio. Mark one slot <span className="font-semibold text-text">Always Available</span> to avoid cold-start reload delays.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4 text-sm">
              <div className="font-semibold text-text">Mac with 32 GB unified memory</div>
              <p className="text-text-muted mt-1 mb-0">
                Use a single <code>qwen3.5:35b-a3b</code> (~24 GB) or <code>gemma3:12b</code> model without pinning a second model resident in memory. If multitasking feels tight, switch to <span className="font-semibold text-text">Balanced Hybrid</span>.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4 text-sm">
              <div className="font-semibold text-text">Workstation with 96 GB+ unified memory or 48 GB+ NVIDIA GPU</div>
              <p className="text-text-muted mt-1 mb-0">
                Use higher-precision <code>qwen3.5:35b-a3b-q8_0</code> (~39 GB) or <code>qwen3.5:122b-a10b</code> (~81 GB) alongside a dedicated <code>qwen3-coder:30b</code> code slot.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4 text-sm">
              <div className="font-semibold text-text">Hybrid: local fast + cloud reasoning</div>
              <p className="text-text-muted mt-1 mb-0">
                Select the <span className="font-semibold text-text">Balanced Hybrid</span> preset to run high-volume fast/code stages locally (for example <code>gemma3:12b</code> and <code>qwen3-coder:30b</code>) while routing deep reasoning and archeology stages to cloud endpoints.
              </p>
            </div>
          </div>

          <div className="my-6 rounded-lg bg-surface border border-border p-4">
            <h3 className="text-base font-semibold mt-0">Why Ollama models swap, not stack</h3>
            <p className="mt-2 mb-0 text-sm text-text-muted">
              SourcePrep&apos;s pipeline runs one stage at a time. Ollama automatically loads and unloads models as needed, so you only need enough VRAM for the <span className="font-semibold text-text">single largest model</span> — not the total of all models combined.
            </p>
          </div>
          <p className="text-sm text-text-muted">
            See <a href="/how-it-works/dynamic-model-loading" className="text-primary hover:underline">Dynamic Model Loading</a> for how stage transitions, preloading, and eviction work under the hood.
          </p>

          <hr className="my-8 border-border" />

          <AnchorHeading id="model-slots" level="h2">Model slots reference</AnchorHeading>
          <p>
            Every task in the enrichment and analysis pipeline maps to one of the 7 slots below in <span className="font-semibold text-text">Settings → AI Models</span>:
          </p>

          <div className="space-y-6 mt-4">
            <div>
              <h3 className="text-lg font-semibold">1. Embedding Model (Tier 1 — Required)</h3>
              <p className="text-sm text-text-muted">
                Vectorizes files and queries for semantic search. Uses built-in ONNX (<code>nomic-ai/nomic-embed-text-v1.5</code>) by default, or an Ollama / OpenAI-compatible embedding endpoint.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">2. Single / Fast Model (Tier 2)</h3>
              <p className="text-sm text-text-muted">
                Handles cataloguing, tagging, and high-volume parsing. If you configure only this slot, it also acts as fallback for the Thinking slot (single-model setup).
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">3. Thinking Model (Tier 2)</h3>
              <p className="text-sm text-text-muted">
                Drives deep file/symbol enrichment, module clustering, and swarm workers.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">4. Code Model (Tier 3 — Optional)</h3>
              <p className="text-sm text-text-muted">
                Code-aware slot for inferring cross-file edges missed by AST parsing. Falls back to the Fast Model when unset.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">5. Swarm Coordinator (Tier 3 — Optional)</h3>
              <p className="text-sm text-text-muted">
                Routes cluster planning and synthesis during Group Reasoning. Inherits from the Thinking Model unless explicitly overridden with a fast, JSON-reliable model.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">6. Subsystem Archeologist (Tier 4 — Optional)</h3>
              <p className="text-sm text-text-muted">
                Drives Deep Codebase Archeology worker passes by sending each structural subsystem cluster to a large-context model (200K+ tokens recommended). Pre-flight checks confirm this slot is assigned before launching Archeology.
              </p>
            </div>

            <div>
              <h3 className="text-lg font-semibold">7. Archeology Coordinator (Tier 4 — Optional)</h3>
              <p className="text-sm text-text-muted">
                Merges subsystem blueprints into cross-boundary protocols and runs verification checks. Inherits from Subsystem Archeologist by default.
              </p>
            </div>
          </div>

          <div className="mt-6 rounded-lg border border-border bg-surface p-4 text-sm">
            <span className="font-semibold text-text">Context Compression</span> runs locally at query assembly time using deterministic Level-of-Detail rendering — it uses no LLM slot.{' '}
            <a href="/how-it-works/compression" className="text-primary hover:underline">Read the Context Compression guide →</a>
          </div>

          <hr className="my-10 border-border" />

          <AnchorHeading id="managing-endpoints" level="h2">Manage custom endpoints</AnchorHeading>
          <p>
            Use the <span className="font-semibold text-text">Endpoint Manager</span> in <span className="font-semibold text-text">Settings → AI Models</span> to connect Ollama, LM Studio, vLLM, OpenRouter, Groq, or any OpenAI-compatible API.
          </p>

          <AnchorHeading id="adding-endpoint" level="h3" className="mt-6">Add a custom endpoint</AnchorHeading>
          <ol className="list-decimal pl-5 mt-2 space-y-2 text-sm text-text-muted">
            <li>Open <span className="font-semibold text-text">Saved Endpoints</span> and click <span className="font-semibold text-text">Add New Endpoint</span>.</li>
            <li>Enter a display name (for example, &quot;LM Studio Local&quot;).</li>
            <li>Select the matching provider type (choose <code>OpenAI Compatible</code> for generic servers).</li>
            <li>
              Enter the server base URL:
              <ul className="list-disc pl-5 mt-1 space-y-1">
                <li>Ollama: <code>http://localhost:11434</code></li>
                <li>LM Studio: <code>http://localhost:1234/v1</code></li>
                <li>vLLM: <code>http://localhost:8000/v1</code></li>
              </ul>
            </li>
            <li>Add your API key for cloud providers (local servers typically accept any placeholder or empty key).</li>
          </ol>

          <AnchorHeading id="testing-connection" level="h3" className="mt-6">Test a connection</AnchorHeading>
          <p className="text-sm text-text-muted">
            Click <span className="font-semibold text-text">Test Connection</span> on a slot card to run a lightweight handshake verifying server reachability, credentials, and model availability. If the check fails, verify the server process is listening on localhost, check CORS settings when running on a non-default port, and confirm the model identifier matches the endpoint&apos;s model list.
          </p>
        </div>
      </div>
    </div>
  );
}
