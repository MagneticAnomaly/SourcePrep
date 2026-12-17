import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoLLMStatusWidget } from '../../../components/demos';

export const metadata = {
  title: 'Concurrency Discovery and Resetting Ceilings',
  description: 'Reset stale cloud LLM concurrency ceilings in AI Gateway or via REST API, and understand how adaptive probing and fixed_plan tiers work.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">
          Resetting Cloud Concurrency Ceilings
        </h1>
        <p className="mt-4 text-lg text-text-muted">
          Clear a stale 24-hour concurrency lock after upgrading a provider plan or switching network paths.
        </p>

        <div className="mt-8 prose max-w-none">
          <AnchorHeading id="how-to-reset" level="h2">How to reset a ceiling</AnchorHeading>
          <p>
            Choose one of three ways to clear a locked concurrency limit for a cloud endpoint:
          </p>

          <div className="space-y-4 my-6">
            <div className="border border-border rounded-lg p-5 bg-surface">
              <h3 className="text-base font-semibold mt-0">1. Reset in the dashboard (recommended)</h3>
              <p className="text-sm text-text-muted mb-2">
                Open <span className="font-semibold text-text">AI Gateway</span> (or <span className="font-semibold text-text">Settings → AI Models</span>), scroll to <span className="font-semibold text-text">Pipeline Activity</span>, click the <span className="font-semibold text-text">Developer</span> wrench icon, and click <span className="font-semibold text-text">Reset</span> next to the target cloud node (for example <code>cloud:default_ollama</code>).
              </p>
              <p className="text-sm text-text-muted mb-0">
                The UI confirms <code className="text-xs">Cleared. New probe on next acquire.</code> and triggers fresh discovery or plan sizing on the next request.
              </p>
            </div>

            <div className="border border-border rounded-lg p-5 bg-surface">
              <h3 className="text-base font-semibold mt-0">2. Reset via HTTP API</h3>
              <p className="text-sm text-text-muted mb-3">
                For scripts, headless runs, or CI jobs, clear the node directly and verify <code>old_limit</code>, <code>new_limit</code>, and <code>new_mode</code> in the JSON response:
              </p>
              <pre className="bg-background border border-border rounded p-3 text-xs overflow-x-auto"><code>{`# List live compute nodes
curl http://localhost:8400/compute/scheduler

# Clear the learned ceiling for a cloud node
curl -X POST 'http://localhost:8400/compute/concurrency/clear?node_id=cloud:default_ollama'`}</code></pre>
            </div>

            <div className="border border-border rounded-lg p-5 bg-surface">
              <h3 className="text-base font-semibold mt-0">3. Wait for automatic expiry</h3>
              <p className="text-sm text-text-muted mb-0">
                Discovered ceilings expire automatically after 24 hours. On the next request after expiry, SourcePrep probes upward from the prior ceiling.
              </p>
            </div>
          </div>

          <AnchorHeading id="what-gets-reset" level="h2">What a reset changes</AnchorHeading>
          <p>
            Clearing a node invalidates only that node&apos;s concurrency lock and resets its slot state based on the provider&apos;s capacity model:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <span className="font-semibold text-text">Fixed-plan endpoints (Ollama Cloud):</span> Ollama Cloud queues excess requests silently instead of returning 429 headers, so it uses your configured plan limit (<code>Free: 1</code>, <code>Pro: 3</code>, <code>Max: 10</code>). Resetting a <code>fixed_plan</code> slot restores <code>current_limit</code> straight to your configured <code>max_concurrent</code> in <code>congestion_avoidance</code> mode without dropping down to a slow jumpstart ramp.
            </li>
            <li>
              <span className="font-semibold text-text">Adaptive cloud endpoints (OpenAI, Anthropic, Azure, OpenRouter):</span> Clears the 24-hour lock and resets learned AIMD state so the scheduler re-discovers capacity from live latency and rate-limit headers.
            </li>
            <li>
              <span className="font-semibold text-text">Fallback cloud slots:</span> Probes Ollama host concurrency for <code>cloud:default_ollama</code> or seeds <code>jumpstart = 5</code> when probing fails.
            </li>
            <li>
              <span className="font-semibold text-text">Unaffected state:</span> Other cloud endpoints, local VRAM-bounded nodes, active in-flight requests, saved endpoints, and model selections are untouched.
            </li>
          </ul>

          <AnchorHeading id="why-it-exists" level="h2">Why ceilings lock</AnchorHeading>
          <p>
            Most BYOK cloud providers do not expose real-time account concurrency caps up front. SourcePrep measures effective throughput from traffic: it scales parallel requests up while latency stays healthy, backs off on rate-limit errors or latency spikes, and locks the safe ceiling for 24 hours to avoid wasting quota on repeated probes.
          </p>
          <p>
            Three events make a locked ceiling stale:
          </p>
          <ol className="list-decimal pl-6 space-y-2">
            <li><span className="font-semibold text-text">Plan upgrade:</span> Upgrading tiers (such as Ollama Cloud <code>Free → Pro → Max</code> or OpenAI/Anthropic usage tiers) raises account concurrency while SourcePrep still holds the old lock.</li>
            <li><span className="font-semibold text-text">Provider quota adjustment:</span> Upstream rate limits changed for your organization or region.</li>
            <li><span className="font-semibold text-text">Network path change:</span> Switching VPNs, egress regions, or corporate uplinks shifts round-trip latency.</li>
          </ol>

          <AnchorHeading id="what-youll-see" level="h2">Inspect concurrency history and status</AnchorHeading>
          <p>
            Query the scheduler history endpoint or inspect endpoint health in the dashboard to confirm probe and backoff events:
          </p>
          <pre className="bg-surface-raised border border-border rounded p-3 text-xs overflow-x-auto"><code>{`curl 'http://localhost:8400/compute/concurrency/history?node_id=cloud:default_ollama'`}</code></pre>
          <p className="text-sm text-text-muted mt-3">
            When <span className="font-semibold text-text">developer_debug_mode</span> is enabled in configuration, <span className="font-semibold text-text">Settings → Diagnostics → Concurrency Health</span> renders this timeline directly in the dashboard.
          </p>

          <div className="not-prose">
            <DemoLLMStatusWidget />
            <p className="text-xs text-text-subtle italic -mt-4">
              Live preview: The LLM Status widget showing endpoint connection status and active slot models.
            </p>
          </div>

          <hr className="my-10 border-border" />

          <AnchorHeading id="for-agents" level="h2">Built-in agent lookup</AnchorHeading>
          <p className="text-sm text-text-muted">
            If you are debugging concurrency behavior with an MCP-connected AI assistant, ask it to run <code className="text-xs">prep_search &quot;concurrency ceiling&quot;</code> to inspect the indexed scheduler and reset implementation directly.
          </p>
        </div>
      </div>
    </div>
  );
}
