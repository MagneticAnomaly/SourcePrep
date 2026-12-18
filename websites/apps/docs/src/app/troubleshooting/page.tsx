import type { Metadata } from 'next';
import Link from 'next/link';
import { AnimatedIDE, ideDoubleSubmitFixDemo } from '../../components/cli-demos';
import { AnchorHeading } from '../../components/AnchorHeading';
import { DemoLogConsolePipeline } from '../../components/demos';

export const metadata: Metadata = {
  title: 'Troubleshooting',
  description:
    'Resolve common issues with the SourcePrep daemon, MCP clients, local ONNX and Ollama embeddings, search coverage, pipeline logs, and file limits.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <Link href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </Link>

        <h1 className="mt-6 text-4xl font-bold tracking-tight">Troubleshooting</h1>
        <p className="mt-4 text-xl text-text-muted">
          Common issues and how to resolve them.
        </p>

        <div className="mt-12 prose  max-w-none">
          
          <AnchorHeading id="daemon" level="h2">Daemon & Connection</AnchorHeading>
          
          <div className="space-y-6">
            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">Connection Refused (Port 8400)</h3>
              <p className="text-sm text-text-muted mb-4">
                If your editor or the CLI says it cannot connect to the server:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>Ensure SourcePrep is running at <code>http://127.0.0.1:8400</code> (the desktop app starts the daemon automatically, or run <code>prep serve</code>).</li>
                <li>Check if port 8400 is blocked by a firewall or another process.</li>
                <li>On Windows, allow SourcePrep through the firewall when prompted.</li>
              </ul>
            </div>

            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">MCP Client Disconnected</h3>
              <p className="text-sm text-text-muted mb-4">
                If Cursor or Devin Desktop (Windsurf) loses connection:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>Restart the SourcePrep desktop app (or the <code>prep serve</code> process if running manually).</li>
                <li>In Cursor: Go to Settings &gt; MCP and click the &quot;Refresh&quot; icon next to prep.</li>
                <li>In Devin Desktop (Windsurf): Restart the window (Cmd+R).</li>
              </ul>
            </div>
          </div>

          <AnchorHeading id="embeddings" level="h2" className="mt-12">Embeddings & Models</AnchorHeading>

          <div className="space-y-6">
            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">&quot;Ollama not found&quot; / Connection Error</h3>
              <p className="text-sm text-text-muted mb-4">
                <span className="font-semibold text-text">Good news:</span> You probably don&apos;t need Ollama.
              </p>
              <p className="text-sm mb-4">
                SourcePrep uses <span className="font-semibold text-text">Native Embeddings</span> (ONNX) by default, which run inside the SourcePrep process without any external dependencies.
              </p>
              <p className="text-sm mb-4">
                If you selected an Ollama embedding model in <strong>Settings → AI Models</strong> (<code>llm_config.embedding.source: &quot;endpoint&quot;</code> with an Ollama endpoint and model):
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>Ensure Ollama is running (<code>ollama serve</code>).</li>
                <li>Verify the URL in your config (default: <code>http://localhost:11434</code>).</li>
                <li>Check that the model you selected (for example, <code>nomic-embed-text</code> or <code>manutic/nomic-embed-code</code>) is pulled (<code>ollama pull nomic-embed-text</code>).</li>
              </ul>
            </div>

            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">Model Download Stuck</h3>
              <p className="text-sm text-text-muted mb-4">
                When using built-in ONNX embeddings, SourcePrep downloads <code>nomic-embed-text-v1.5</code> (~132 MB) from HuggingFace on first run. Under <strong>Settings → AI Models</strong>, <code>llm_config.embedding.source</code> is <code>&quot;huggingface&quot;</code> for built-in ONNX or <code>&quot;endpoint&quot;</code> for an Ollama endpoint and model.
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>Check your internet connection and run <code>prep models</code> to pre-download the built-in ONNX model (or <code>ollama pull nomic-embed-text</code> if using Ollama).</li>
                <li>The built-in ONNX model is cached in <code>~/.cache/huggingface/hub</code>. Delete that folder to force a fresh download.</li>
                <li>Run <code>prep mcp --mode direct --debug</code> to inspect embedder logs directly (when running in default server mode, check daemon terminal output or <strong>Process Logs</strong> in the Project Header).</li>
              </ul>
            </div>
          </div>

          <AnchorHeading id="search" level="h2" className="mt-12">Search Results</AnchorHeading>

          <div className="space-y-6">
            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">No Results Found</h3>
              <p className="text-sm text-text-muted mb-4">
                If search returns nothing for a query you expect to match:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li><span className="font-semibold text-text">Check coverage:</span> Do the project&apos;s include and exclude patterns select the file? With <code>prep serve</code> running, run <code>prep coverage</code>, which lists files matched by the include patterns and marks those matched by an exclude pattern. It is computed from the patterns, not from the built index (note: <code>prep coverage</code> falls back to sample data if the daemon is offline). Or check the dashboard. If needed, rebuild with <code>prep build</code>.</li>
                <li><span className="font-semibold text-text">Lower threshold:</span> The default <code>min_score</code> is 0.15. Try <code>prep search &quot;query&quot; --min-score 0.01</code> to see if it&apos;s just a ranking issue.</li>
                <li><span className="font-semibold text-text">Broaden query:</span> Semantic search works best with natural language sentences, not just keywords.</li>
              </ul>
            </div>
          </div>

          <AnchorHeading id="indexing" level="h2" className="mt-12">Indexing & Build</AnchorHeading>

          <div className="space-y-6">
            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">Index Stuck or &quot;Hanging&quot;</h3>
              <p className="text-sm text-text-muted mb-4">
                If indexing seems to stop:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>Open <span className="font-semibold text-text">Process Logs</span> in the Project Header (right pane) to inspect stage-level errors. From the terminal, <code>prep status</code> shows whether a build is in progress.</li>
                <li>Large binary files or minified JS bundles can slow down indexing. Add them under <span className="font-semibold text-text">Settings → Sources &amp; Scope → Exclude Patterns</span>.</li>
                <li>Restart the daemon to clear any stuck locks.</li>
              </ul>
            </div>
          </div>

          <AnchorHeading id="mcp" level="h2" className="mt-12">MCP & Projects</AnchorHeading>

          <div className="space-y-6">
            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">Project Selection Ambiguous</h3>
              <p className="text-sm text-text-muted mb-4">
                If the MCP server returns <code>PROJECT_SELECTION_AMBIGUOUS</code>:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>You have multiple projects registered and are not inside a specific project directory.</li>
                <li><span className="font-semibold text-text">Fix:</span> Pin the project ID in your MCP config (<code>&quot;args&quot;: [&quot;mcp&quot;, &quot;--project&quot;, &quot;proj_xyz&quot;]</code>).</li>
                <li><span className="font-semibold text-text">Fix:</span> Or run the stdio MCP server (<code>prep mcp</code>) from inside the project directory, so it can detect the project from its working directory.</li>
              </ul>
            </div>

            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">Tools Not Appearing</h3>
              <p className="text-sm text-text-muted mb-4">
                If <code>prep_search</code> and other tools don&apos;t show up in your editor:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>Check if the <code>prep</code> executable is in your PATH, or test standalone direct mode with <code>prep mcp --mode direct --debug</code>.</li>
                <li>Verify the config file path for your client: <code>~/.codeium/windsurf/mcp_config.json</code> for Devin Desktop (Windsurf), <code>.mcp.json</code> or <code>claude mcp add</code> for Claude Code, <code>~/.codex/config.toml</code> for OpenAI Codex, or run <code>prep mcp-config --ide &lt;ide&gt;</code>.</li>
                <li>Restart the editor to reload the MCP connection.</li>
              </ul>
            </div>
          </div>

          <AnchorHeading id="performance" level="h2" className="mt-12">Performance</AnchorHeading>

          <DemoLogConsolePipeline />
          <p className="text-xs text-text-subtle italic -mt-2 mb-4">
            Process Logs (Project Header / Right Auxiliary Pane, shortcut <code>g l</code>) — stage progress and errors surface here first.
          </p>

          <div className="space-y-6">
            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">High Memory Usage</h3>
              <p className="text-sm text-text-muted mb-4">
                If the daemon consumes too much RAM:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>Reduce the number of indexed files by excluding large folders (<code>vendor/</code>, <code>node_modules/</code>) via your <code>.gitignore</code> or per-project <span className="font-semibold text-text">Exclude Patterns</span> under <span className="font-semibold text-text">Settings → Sources &amp; Scope</span>.</li>
                <li>Lower the file size threshold under <span className="font-semibold text-text">Settings → Sources &amp; Scope → Size Limits</span>.</li>
                <li>Context compression adds negligible memory overhead — structural LOD compression needs no model inference.</li>
              </ul>
            </div>
          </div>

          <AnchorHeading id="files" level="h2" className="mt-12">File Issues</AnchorHeading>

          <div className="space-y-6">
            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">File Not Included</h3>
              <p className="text-sm text-text-muted mb-4">
                If a specific file isn&apos;t showing up in search:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>Check <span className="font-semibold text-text">Knowledge Scope</span> and <span className="font-semibold text-text">Settings → Sources &amp; Scope → Include Patterns</span>.</li>
                <li>Ensure the file extension is supported.</li>
                <li>Verify the file is not hidden or in a dot-folder (unless explicitly included).</li>
              </ul>
            </div>

            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">File Excluded</h3>
              <p className="text-sm text-text-muted mb-4">
                If a file is being ignored against your wishes:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>Check <span className="font-semibold text-text">Knowledge Scope</span> and <span className="font-semibold text-text">Settings → Sources &amp; Scope → Exclude Patterns</span>.</li>
                <li>Check your project&apos;s <code>.gitignore</code> (SourcePrep respects it by default).</li>
              </ul>
            </div>

            <div className="border border-border rounded-lg p-6 bg-surface">
              <h3 className="text-lg font-semibold mt-0">File Too Large</h3>
              <p className="text-sm text-text-muted mb-4">
                If a large file is summarized or skipped during indexing, or a file content request returns <code>FILE_TOO_LARGE</code>:
              </p>
              <ul className="list-disc pl-5 space-y-2 text-sm">
                <li>By default, <span className="font-semibold text-text">Settings → Sources &amp; Scope → Size Limits</span> caps indexed/summarized files at <code>500,000</code> bytes (~500 KB) and hard-ignores files over <code>100,000,000</code> bytes (~100 MB).</li>
                <li>Adjust these per-project limits under <span className="font-semibold text-text">Settings → Sources &amp; Scope → Size Limits</span> or via the project scope/config endpoints.</li>
                <li>Or exclude the file under <span className="font-semibold text-text">Exclude Patterns</span> if it is not useful for context.</li>
              </ul>
            </div>
          </div>

          <hr className="my-12 border-border" />

          <AnchorHeading id="ai-handoff" level="h2">Handing a problem to your agent</AnchorHeading>
          <p className="text-text-muted">
            When something genuinely breaks and you want your editor agent to investigate, give it a
            single <code>prep</code> call first so it has structural context, then describe the
            problem. With SourcePrep&apos;s blast-radius graph in hand, the agent isolates
            the bug faster than working from logs alone.
          </p>
          <div className="not-prose my-6">
            <AnimatedIDE script={ideDoubleSubmitFixDemo} />
          </div>
          <p className="text-xs text-text-muted text-center italic -mt-2">
            What it looks like when an agent diagnoses and patches a bug with SourcePrep context loaded alongside the IDE.
          </p>

        </div>
      </div>
    </div>
  );
}
