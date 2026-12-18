import Link from 'next/link';
import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoLLMStatusWidget } from '../../../components/demos';

export const metadata = {
  title: 'Cloud Concurrency Discovery',
  description: 'How SourcePrep limits parallel calls to cloud LLM endpoints, and how to reset a learned concurrency ceiling in Settings or via the REST API.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <Link href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </Link>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">
          Concurrency Discovery &amp; Locking
        </h1>
        <p className="mt-4 text-lg text-text-muted">
          How SourcePrep decides how many parallel requests to send to a cloud
          endpoint, and how to reset what it learned.
        </p>

        <div className="mt-8 prose max-w-none">
          <div className="rounded-lg bg-surface border border-border p-4 mb-8">
            <h4 className="font-semibold flex items-center gap-2">
              <span className="text-xl">🛟</span>
              Quick fix
            </h4>
            <p className="mt-2 text-sm">
              Upgraded your provider plan and SourcePrep still feels slow? On Ollama Cloud, SourcePrep uses the
              plan or concurrency you picked under Capacity on the provider, so raise it there
              (<span className="font-semibold text-text">Settings → AI Models → Providers</span>). For other cloud providers, open <span className="font-semibold text-text">Settings → AI Models</span>, expand <span className="font-semibold text-text">Safeguards</span>,
              click the wrench button in the Discovered concurrency row, then <span className="font-semibold text-text">Reset</span> next to your
              cloud node. SourcePrep drops the learned ceiling and starts discovery again.
            </p>
          </div>

          <AnchorHeading id="why-it-exists" level="h2">Why this exists</AnchorHeading>
          <p>
            When you point SourcePrep at a cloud LLM endpoint for the first time,
            the system has no idea how many parallel requests your provider will
            actually accept. Ollama Cloud, Together, OpenRouter, and most
            BYOK providers don&rsquo;t advertise their concurrency cap up front,
            and the &ldquo;real&rdquo; cap depends on your plan tier, your account
            region, and provider load.
          </p>
          <p>
            For most cloud providers, SourcePrep figures it out from real traffic. It starts conservatively,
            grows the parallel-request budget while latency stays healthy, and
            backs off the moment the provider returns a rate-limit error or
            latency spikes. The safe ceiling that emerges from this dance is
            the <span className="font-semibold text-text">discovered ceiling</span>.
          </p>
          <p>
            Once SourcePrep finds that ceiling, it{' '}
            <span className="font-semibold text-text">holds it for 60 seconds</span>, then
            probes above it again when there is demand. Each rejection that confirms the
            ceiling doubles the hold, up to 30 minutes. Ollama Cloud is the exception:
            SourcePrep does not discover its limit. The plan or concurrency you pick on the
            provider is the ceiling, and no response from the provider changes it.
          </p>

          <AnchorHeading id="what-youll-see" level="h2">What you&rsquo;ll see</AnchorHeading>
          <p>
            In the dashboard&rsquo;s pipeline queue (sidebar), each cloud endpoint
            shows its current concurrency state next to the in-flight count:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>
              <code className="text-xs">cloud:&lt;endpoint&gt; 5/52 📈</code> — five requests
              in flight, current ceiling is 52, system is still climbing (probing).
            </li>
            <li>
              <code className="text-xs">cloud:&lt;endpoint&gt; 50/52 🔒</code> — sitting at the
              discovered ceiling; the ceiling is held and the limit won&rsquo;t grow until
              the hold expires.
            </li>
            <li>
              <code className="text-xs">cloud:&lt;endpoint&gt; 8/12 ↗</code> — recent backoff
              detected; the system is recovering before trying to grow again.
            </li>
          </ul>
          <p className="text-sm text-text-muted mt-4">
            For the full timeline (every probe, every backoff, every recovery),
            query <code>GET /compute/concurrency/history?node_id=cloud:default_ollama</code>
            (in development builds of the dashboard, the <span className="font-semibold text-text">Settings → Diagnostics → Concurrency Health</span>
            view renders the same feed). Each cloud node has a live event feed
            showing why the current limit is what it is.
          </p>

          <div className="not-prose">
            <DemoLLMStatusWidget />
            <p className="text-xs text-text-subtle italic -mt-4">
              The LLM Status widget — each configured model and whether it is connected.
            </p>
          </div>

          <AnchorHeading id="when-its-wrong" level="h2">When the ceiling is wrong</AnchorHeading>
          <p>
            A held ceiling is probed again within 30 minutes at most, so a stale one
            corrects itself under demand. A reset is quicker when one of these has changed:
          </p>
          <ol className="list-decimal pl-6 space-y-2">
            <li>
              <span className="font-semibold text-text">You upgraded your plan.</span> OpenRouter
              free tier → paid and similar plan jumps usually come with higher concurrency
              limits, and SourcePrep may still be holding the old, lower ceiling. (On Ollama
              Cloud, change the plan or concurrency on the provider instead.)
            </li>
            <li>
              <span className="font-semibold text-text">Your provider changed limits.</span> Rare,
              but providers occasionally raise (or lower) per-account quotas. The
              previous discovered ceiling no longer reflects reality.
            </li>
            <li>
              <span className="font-semibold text-text">Your network path changed.</span> A new
              VPN, a different egress region, or a switch between residential
              and corporate uplink can shift effective throughput enough that
              the old ceiling becomes the wrong number.
            </li>
          </ol>

          <AnchorHeading id="how-to-reset" level="h2">How to reset it</AnchorHeading>
          <p>You have three options, in order of convenience:</p>
          <div className="space-y-4 my-6">
            <div className="border border-border rounded-lg p-5 bg-surface">
              <h3 className="text-base font-semibold mt-0">1. The dashboard Reset button (recommended)</h3>
              <p className="text-sm text-text-muted mb-3">
                Open <span className="font-semibold text-text">Settings → AI Models</span>{' '}
                and expand{' '}
                <span className="font-semibold text-text">Safeguards</span>. In the Discovered concurrency row (shown once a cloud node exists), click the wrench button{' '}
                and hit <span className="font-semibold text-text">Reset</span> next to your cloud node. Confirm.
              </p>
              <p className="text-sm text-text-muted">
                You&rsquo;ll see a <code className="text-xs">Cleared. New probe on next acquire.</code>{' '}
                confirmation. The next outbound request to that endpoint kicks off
                fresh discovery.
              </p>
            </div>

            <div className="border border-border rounded-lg p-5 bg-surface">
              <h3 className="text-base font-semibold mt-0">2. The HTTP API</h3>
              <p className="text-sm text-text-muted mb-3">
                For scripts, headless setups, or CI, call <code>POST /compute/concurrency/clear</code> — it returns <code>&#123;status, node_id, old_limit, new_limit, new_mode&#125;</code> so you can verify the updated limit immediately:
              </p>
              <pre className="bg-background border border-border rounded p-3 text-xs overflow-x-auto"><code>{`curl -X POST 'http://localhost:8400/compute/concurrency/clear?node_id=cloud:default_ollama'`}</code></pre>
              <p className="text-sm text-text-muted mt-3">
                Replace <code className="text-xs">cloud:default_ollama</code> with
                the node id of your endpoint. Run{' '}
                <code className="text-xs">GET /compute/scheduler</code> to list
                live nodes.
              </p>
            </div>

            <div className="border border-border rounded-lg p-5 bg-surface">
              <h3 className="text-base font-semibold mt-0">3. Wait it out</h3>
              <p className="text-sm text-text-muted">
                A learned ceiling is held for 60 seconds to 30 minutes, depending on how often
                it was confirmed. After that, SourcePrep probes above it again when there is demand.
                If you&rsquo;re patient, doing nothing works.
              </p>
            </div>
          </div>

          <AnchorHeading id="what-gets-reset" level="h2">What gets reset</AnchorHeading>
          <p>
            A reset only invalidates the persisted ceiling for{' '}
            <span className="font-semibold text-text">that one endpoint</span>. Specifically:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li>The learned ceiling and its hold for that <code className="text-xs">cloud:*</code> node are dropped.</li>
            <li>The in-memory slot forgets its learned limit and starts as if new.</li>
            <li>
              <span className="font-semibold text-text">Fixed-plan &amp; Ollama Cloud nodes:</span> A <code>fixed_plan</code> node (Ollama Cloud) resets straight to your configured <code>max_concurrent</code> in <code>congestion_avoidance</code> mode; <code>cloud:default_ollama</code> re-seeds from an Ollama concurrency probe only when it is not on a fixed plan; other cloud endpoints restart discovery in <code>jumpstart</code> mode at the ceiling you set, or at 5 when no ceiling is set.
            </li>
          </ul>
          <p>Nothing else is touched:</p>
          <ul className="list-disc pl-6 space-y-2">
            <li>Other cloud endpoints keep their learned ceilings.</li>
            <li>Local node concurrency (VRAM-bounded) is unaffected.</li>
            <li>In-flight requests are not interrupted.</li>
            <li>Your saved endpoint config, model selection, and pipeline state are unchanged.</li>
          </ul>

          <AnchorHeading id="what-to-expect-after" level="h2">What to expect after a reset</AnchorHeading>
          <p>
            For a few seconds to a minute, throughput may{' '}
            <span className="font-semibold text-text">briefly drop</span> while
            the system climbs back from the conservative jumpstart. This is
            expected — discovery has to start somewhere safe. If you upgraded
            your plan, the new ceiling will land higher than before within
            a few minutes of normal traffic.
          </p>
          <p>
            If you don&rsquo;t see a higher ceiling settle in, your provider may
            still be capping you at the old limit (some plan upgrades take time
            to propagate). The{' '}
            <code>GET /compute/concurrency/history</code> API shows every backoff
            event, which is the quickest way to see what&rsquo;s actually happening
            (in development builds of the dashboard, the <span className="font-semibold text-text">Concurrency Health</span>
            view in Settings → Diagnostics renders the same feed).
          </p>

          <hr className="my-12 border-border" />

          <div className="rounded-lg bg-surface border border-border p-4">
            <h4 className="font-semibold flex items-center gap-2">
              <span className="text-xl">🤖</span>
              For AI agents
            </h4>
            <p className="mt-2 text-sm">
              If you&rsquo;re working with an AI assistant connected to SourcePrep
              via MCP, ask it to{' '}
              <code className="text-xs">prep_search &ldquo;concurrency ceiling&rdquo;</code>{' '}
              — a built-in concept on this topic surfaces that the agent
              can read directly. Its text still describes an older 24-hour lock.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
