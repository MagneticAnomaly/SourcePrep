import type { Metadata } from 'next';
import { AnchorHeading } from '../../../components/AnchorHeading';

export const metadata: Metadata = {
  title: 'CLI Commands',
  description: 'Complete reference for all prep CLI commands, subcommands, flags, and defaults.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/cli" className="text-sm text-text-muted">
          ← CLI Reference
        </a>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">Commands</h1>
        <p className="mt-4 text-lg text-text-muted">
          Complete reference for the <code>prep</code> command-line interface.
          Daemon-backed commands accept <code>--host</code> (default <code>127.0.0.1</code>) and{' '}
          <code>--port</code> (default <code>8400</code>).
        </p>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="daemon-projects" level="h2">Daemon &amp; Projects</AnchorHeading>

          <AnchorHeading id="serve" level="h3" className="mt-6 text-xl font-semibold">prep serve</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep serve [--host &lt;host&gt;] [--port &lt;port&gt;] [--reload]</code></pre>
          <p className="text-sm text-text-muted">
            Starts the SourcePrep daemon and HTTP API server required for the dashboard and server-mode MCP.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--host</code>, <code>-h</code>: Address to bind (default: <code>127.0.0.1</code>). For non-loopback hosts, list client hostnames in <code>PREP_ALLOWED_HOSTS</code>.</li>
            <li><code>--port</code>, <code>-p</code>: Port to listen on (default: <code>8400</code>).</li>
            <li><code>--reload</code>: Enable auto-reload for development.</li>
          </ul>

          <AnchorHeading id="add" level="h3" className="mt-6 text-xl font-semibold">prep add</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep add &lt;path&gt; [--name &lt;name&gt;] [--mode &lt;mode&gt;] [--index-path &lt;path&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Registers a project directory with the daemon. Run <code>prep build</code> to create the index.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--name</code>, <code>-n</code>: Project name (defaults to folder name).</li>
            <li><code>--mode</code>, <code>-m</code>: Index location — <code>standalone</code> (default, app data dir), <code>embedded</code> (<code>.sourceprep/</code> in repo), or <code>custom</code>.</li>
            <li><code>--index-path</code>: Custom index database directory (required when <code>--mode custom</code>).</li>
          </ul>

          <AnchorHeading id="list" level="h3" className="mt-6 text-xl font-semibold">prep list</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep list</code></pre>
          <p className="text-sm text-text-muted">
            Lists all registered projects with their IDs, names, paths, modes, and creation timestamps.
          </p>

          <AnchorHeading id="remove" level="h3" className="mt-6 text-xl font-semibold">prep remove</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep remove &lt;project_id&gt; [--purge]</code></pre>
          <p className="text-sm text-text-muted">
            Unregisters a project from the daemon. Pass <code>--purge</code> to also delete persistent index files from disk.
          </p>

          <AnchorHeading id="delete" level="h3" className="mt-6 text-xl font-semibold">prep delete</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep delete &lt;project_id&gt; [--purge]</code></pre>
          <p className="text-sm text-text-muted">
            Alias for <code>prep remove</code>. Unregisters a project and optionally wipes index files with <code>--purge</code>.
          </p>

          <AnchorHeading id="relink" level="h3" className="mt-6 text-xl font-semibold">prep relink</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep relink &lt;path&gt; [--project &lt;id&gt;] [--yes]</code></pre>
          <p className="text-sm text-text-muted">
            Updates a registered project&apos;s path after its directory moves on disk.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--project</code>, <code>-p</code>: Project ID to relink (auto-resolved from <code>.sourceprep/project.json</code> if omitted).</li>
            <li><code>--yes</code>, <code>-y</code>: Confirm relinking without a <code>.sourceprep/project.json</code> marker.</li>
          </ul>

          <AnchorHeading id="prune" level="h3" className="mt-6 text-xl font-semibold">prep prune</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep prune [--project &lt;id&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Removes orphan entries in enrichment files that reference nodes no longer present in the code graph.
          </p>

          <AnchorHeading id="reset" level="h3" className="mt-6 text-xl font-semibold">prep reset</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep reset [--project &lt;id&gt;] [--yes]</code></pre>
          <p className="text-sm text-text-muted">
            Deletes all embeddings, search indexes, code graph data, and enrichment artifacts for a project. Pass <code>--yes</code> (<code>-y</code>) to skip the confirmation prompt.
          </p>

          <AnchorHeading id="status" level="h3" className="mt-6 text-xl font-semibold">prep status</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep status [&lt;project_id&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Shows Embeddings Index readiness (chunks, model, last build) and Code Graph counts (nodes, edges) for a project.
          </p>

          <AnchorHeading id="build" level="h3" className="mt-6 text-xl font-semibold">prep build</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep build [&lt;project_id&gt;] [--full]</code></pre>
          <p className="text-sm text-text-muted">
            Triggers an asynchronous index build. The <code>--full</code> flag is accepted but currently has no effect: the daemon runs the same build with or without it.
          </p>

          <AnchorHeading id="ui" level="h3" className="mt-6 text-xl font-semibold">prep ui</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep ui [--port &lt;port&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Opens the SourcePrep web dashboard (<code>http://localhost:8400/ui</code> by default; override port with <code>--port</code> / <code>-p</code>).
          </p>

          <AnchorHeading id="version" level="h3" className="mt-6 text-xl font-semibold">prep version</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep version</code></pre>
          <p className="text-sm text-text-muted">
            Prints the installed SourcePrep version.
          </p>

          <AnchorHeading id="search-context" level="h2" className="mt-12">Search &amp; Context</AnchorHeading>

          <AnchorHeading id="search" level="h3" className="mt-6 text-xl font-semibold">prep search</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep search &lt;query&gt; [--project &lt;id&gt;] [--limit &lt;k&gt;] [--min-score &lt;s&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Runs semantic search against the indexed codebase and prints matching chunks with line spans and scores.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--project</code>, <code>-p</code>: Project ID (auto-resolved from CWD if omitted).</li>
            <li><code>--limit</code>, <code>-k</code>: Maximum results to return (default: <code>10</code>).</li>
            <li><code>--min-score</code>, <code>-s</code>: Minimum similarity score from 0 to 1 (default: <code>0.15</code>).</li>
          </ul>

          <AnchorHeading id="context" level="h3" className="mt-6 text-xl font-semibold">prep context</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep context &lt;query&gt; [--project &lt;id&gt;] [--limit &lt;k&gt;] [--max-chars &lt;n&gt;] [--role &lt;role&gt;] [--raw]</code></pre>
          <p className="text-sm text-text-muted">
            Assembles source-cited LLM context for a query, with optional role-filtered atlas output.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--project</code>, <code>-p</code>: Project ID (auto-resolved from CWD if omitted).</li>
            <li><code>--limit</code>, <code>-k</code>: Number of chunks to include (default: <code>5</code>).</li>
            <li><code>--max-chars</code>, <code>-c</code>: Maximum characters in context (default: <code>8000</code>).</li>
            <li><code>--role</code>: Role filter for the appended codebase atlas (e.g. <code>ceo</code>, <code>security</code>, <code>design engineer</code>).</li>
            <li><code>--raw</code>, <code>-r</code>: Print raw context without formatting panels (for piping).</li>
          </ul>

          <AnchorHeading id="mcp-rules" level="h2" className="mt-12">MCP &amp; IDE Rules</AnchorHeading>

          <AnchorHeading id="mcp" level="h3" className="mt-6 text-xl font-semibold">prep mcp</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep mcp [--project &lt;id&gt;] [--auto] [--mode &lt;mode&gt;] [--daemon &lt;url&gt;] [--repo-root &lt;path&gt;] [--debug] [--log-file &lt;path&gt;] [--transport &lt;t&gt;] [--host &lt;host&gt;] [--port &lt;port&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Runs the SourcePrep MCP server for editors and terminal coding agents.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--project</code>, <code>-p</code>: Pinned project ID (server mode).</li>
            <li><code>--auto</code>, <code>-a</code>: Auto-detect project from CWD in server mode (default: <code>True</code>).</li>
            <li><code>--mode</code>, <code>-m</code>: <code>server</code> (default, connects to daemon) or <code>direct</code> (in-process engine, stdio only).</li>
            <li><code>--daemon</code>, <code>-d</code>: Daemon URL in server mode (default: <code>http://127.0.0.1:8400</code>).</li>
            <li><code>--repo-root</code>, <code>-r</code>: Repository root for direct mode (defaults to CWD).</li>
            <li><code>--debug</code>: Enable debug logging to stderr.</li>
            <li><code>--log-file</code>: Write rotating MCP debug logs to a file.</li>
            <li><code>--transport</code>, <code>-t</code>: <code>stdio</code> (default) or <code>http</code> (SSE).</li>
            <li><code>--host</code> / <code>--port</code>: Host and port for HTTP transport (defaults: <code>127.0.0.1</code> / <code>8401</code>).</li>
          </ul>

          <AnchorHeading id="mcp-config" level="h3" className="mt-6 text-xl font-semibold">prep mcp-config</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep mcp-config [--ide &lt;ide&gt;] [--mode &lt;mode&gt;] [--daemon &lt;url&gt;] [--project &lt;id&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Generates MCP configuration snippets (JSON, or TOML for OpenAI Codex) for supported editors and CLI agents.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--ide</code>, <code>-i</code>: Target client (default: <code>all</code>) — <code>claude</code> (Claude Desktop; alias <code>claude-desktop</code>), <code>claude-code</code>, <code>codex</code>, <code>cursor</code>, <code>windsurf</code> (Devin Desktop (Windsurf)), <code>vscode</code>, <code>jetbrains</code>, <code>gemini</code>, <code>antigravity</code>, <code>zed</code>, or <code>all</code>.</li>
            <li><code>--mode</code>, <code>-m</code>: <code>auto</code> (default), <code>project</code>, or <code>direct</code>.</li>
            <li><code>--daemon</code>, <code>-d</code>: Daemon URL (default: <code>http://127.0.0.1:8400</code>).</li>
            <li><code>--project</code>, <code>-p</code>: Pinned project ID (sets <code>mode=project</code> when passed with default <code>auto</code>).</li>
          </ul>

          <AnchorHeading id="rules-regenerate" level="h3" className="mt-6 text-xl font-semibold">prep rules-regenerate</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep rules-regenerate [--ide &lt;target&gt;] [--path &lt;dir&gt;] [--project &lt;id&gt;] [--dry-run]</code></pre>
          <p className="text-sm text-text-muted">
            Regenerates SourcePrep-managed sections inside <code>AGENTS.md</code>, <code>CLAUDE.md</code>, and IDE rule files while preserving content outside managed markers.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--ide</code>, <code>-i</code>: <code>auto</code> (default, all detected), <code>all</code>, or one of <code>agents_md</code>, <code>cursor</code>, <code>windsurf</code>, <code>claude</code>, <code>claude_skill</code>, <code>gemini</code>, <code>copilot</code>, <code>cline</code>, <code>roo_code</code>.</li>
            <li><code>--path</code>: Project root directory (defaults to CWD).</li>
            <li><code>--project</code>, <code>-p</code>: Project ID (defaults to <code>&lt;path&gt;/.sourceprep/project.json</code>).</li>
            <li><code>--dry-run</code>: Preview files that would be updated without writing.</li>
          </ul>

          <AnchorHeading id="config-models-trust" level="h2" className="mt-12">Configuration, Models &amp; Trust</AnchorHeading>

          <AnchorHeading id="config" level="h3" className="mt-6 text-xl font-semibold">prep config</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep config [&lt;key&gt;] [&lt;value&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Views or updates daemon-wide configuration. Omit arguments to print full JSON config, pass a dot-notation key (such as <code>llm_config.embedding.source</code>) to read one field, or pass both key and value to update it.
          </p>

          <AnchorHeading id="models" level="h3" className="mt-6 text-xl font-semibold">prep models</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep models</code></pre>
          <p className="text-sm text-text-muted">
            Pre-downloads the built-in quantized ONNX CPU embedding model (<code>nomic-ai/nomic-embed-text-v1.5</code>, ~132 MB) to the HuggingFace cache for offline use.
          </p>

          <AnchorHeading id="trust" level="h3" className="mt-6 text-xl font-semibold">prep trust</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep trust list
prep trust status [--project &lt;id&gt;]
prep trust approve [--project &lt;id&gt;]
prep trust revoke [--project &lt;id&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Inspects, approves, or revokes digest-gated trust entries for project-local <code>.sourceprep/team_config.json</code> files.
          </p>

          <AnchorHeading id="diagnostics" level="h2" className="mt-12">Diagnostics &amp; Visualizations</AnchorHeading>

          <AnchorHeading id="activity" level="h3" className="mt-6 text-xl font-semibold">prep activity</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep activity [--project &lt;id&gt;] [--weeks &lt;n&gt;] [--no-legend] [--no-labels] [--json]</code></pre>
          <p className="text-sm text-text-muted">
            Displays a terminal indexing activity heatmap (<code>--weeks</code> / <code>-w</code>, default <code>12</code>; pass <code>--json</code> / <code>-j</code> for raw JSON). Falls back to sample data when the daemon is offline or the activity endpoint is unavailable.
          </p>

          <AnchorHeading id="coverage" level="h3" className="mt-6 text-xl font-semibold">prep coverage</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep coverage [--project &lt;id&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Prints a file-tree coverage view showing indexed and excluded files. Falls back to sample demo data when the daemon is offline or the coverage endpoint is unavailable.
          </p>

          <AnchorHeading id="overview" level="h3" className="mt-6 text-xl font-semibold">prep overview</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep overview [--project &lt;id&gt;] [--weeks &lt;n&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Renders an overview of index stats, activity heatmap (<code>--weeks</code> / <code>-w</code>, default <code>12</code>), and graph metrics in the terminal. Falls back to demo data when the daemon is offline.
          </p>

          <AnchorHeading id="drift" level="h3" className="mt-6 text-xl font-semibold">prep drift</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep drift [--project &lt;id&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Intended to print stale file counts and freshness scores relative to the last build. It currently prints zero counts while the daemon is running and sample data when it is not.
          </p>

          <AnchorHeading id="flow" level="h3" className="mt-6 text-xl font-semibold">prep flow</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep flow [--project &lt;id&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Displays a sample retrieval-flow breakdown (query → embedding → search → context assembly).
          </p>

          <AnchorHeading id="opportunities" level="h3" className="mt-6 text-xl font-semibold">prep opportunities</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep opportunities [--project &lt;id&gt;] [--refresh] [--format &lt;fmt&gt;] [--priority &lt;P0..P3&gt;] [--category &lt;c&gt;] [--source &lt;s&gt;] [--dismissed] [--limit &lt;n&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Lists or exports codebase audit findings.
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--project</code>, <code>-p</code>: Project ID (auto-resolved from CWD if omitted).</li>
            <li><code>--refresh</code>, <code>-r</code>: Run a fresh scan before displaying findings.</li>
            <li><code>--format</code>, <code>-f</code>: Output format — <code>table</code> (default), <code>json</code>, <code>sarif</code>, <code>csv</code>, <code>md</code>, or <code>ai_prompt</code>.</li>
            <li><code>--priority</code>: Minimum priority filter (<code>P0</code>, <code>P1</code>, <code>P2</code>, <code>P3</code>).</li>
            <li><code>--category</code>, <code>-c</code> / <code>--source</code>, <code>-s</code>: Filter findings by category or source.</li>
            <li><code>--dismissed</code>: Include dismissed items in table output.</li>
            <li><code>--limit</code>, <code>-k</code>: Maximum items to show (default: <code>50</code>).</li>
          </ul>

          <AnchorHeading id="ci-team-sync" level="h2" className="mt-12">CI &amp; Team Sync (Planned)</AnchorHeading>

          <AnchorHeading id="sync-headless" level="h3" className="mt-6 text-xl font-semibold">prep sync-headless</AnchorHeading>
          <pre className="overflow-x-auto text-sm"><code>prep sync-headless [--repo-url &lt;url&gt; | --repo-path &lt;dir&gt;] [--branch &lt;branch&gt;] [--model-provider &lt;p&gt;] [--model-name &lt;m&gt;] [--embedder &lt;e&gt;] [--full] [--s3-endpoint &lt;url&gt;] [--s3-bucket &lt;name&gt;] [--s3-prefix &lt;prefix&gt;]</code></pre>
          <p className="text-sm text-text-muted">
            Runs the headless indexing pipeline for CI/CD and, when a storage bucket is configured, uploads index artifacts to S3-compatible object storage (requires Team or Enterprise tier; container images and hosted team sync are planned).
          </p>
          <ul className="list-disc pl-5 text-sm text-text-muted">
            <li><code>--repo-url</code> / <code>--repo-path</code>: Source repository URL or local checkout path (one required).</li>
            <li><code>--branch</code>, <code>-b</code>: Branch to index (default: <code>main</code>).</li>
            <li><code>--model-provider</code> / <code>--model-name</code>: <code>local</code> (default), <code>openai</code>, <code>anthropic</code>, or <code>google</code>; default model <code>qwen3:4b</code>.</li>
            <li><code>--embedder</code>: <code>native</code> (ONNX CPU, default) or <code>ollama</code>.</li>
            <li><code>--full</code>: Force a full rebuild instead of incremental diffing.</li>
            <li><code>--s3-endpoint</code> / <code>--s3-bucket</code> / <code>--s3-prefix</code>: Object storage coordinates (or set <code>PREP_S3_*</code> env vars). Passing <code>--api-key</code>, <code>--s3-access-key</code>, or <code>--s3-secret-key</code> as CLI flags is deprecated in favor of environment variables.</li>
          </ul>

          <AnchorHeading id="agent-commands" level="h2" className="mt-12">Agent &amp; Paperclip Commands (Alpha)</AnchorHeading>
          <p className="text-sm text-text-muted">
            Experimental commands for role generation, researcher/custodian workflows, and Paperclip integration. Run <code>prep &lt;command&gt; --help</code> for full options.
          </p>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left">
                  <th scope="col" className="py-2 pr-4 font-medium text-text">Command</th>
                  <th scope="col" className="py-2 font-medium text-text">Purpose</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep agents</td><td className="py-2">Show status overview and command list for HR, Researcher, and Custodian agents.</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep agents-discover</td><td className="py-2">Probe for a running Paperclip instance (<code>--url</code> overrides config).</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep hr-readiness</td><td className="py-2">Check codebase readiness score for HR role generation.</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep hr-generate</td><td className="py-2">Generate AI agent role definitions (<code>--mode list|auto|hybrid</code>, <code>--dry-run</code>).</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep hr-roster</td><td className="py-2">List all generated agent roles and files.</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep hr-audit</td><td className="py-2">Run drift detection on the generated agent roster.</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep hr-sync</td><td className="py-2">Sync generated roles to Paperclip as managed agents.</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep hr-adopt</td><td className="py-2">Import existing agent directories (default <code>.agents</code>) and enrich with SourcePrep context.</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep research-run</td><td className="py-2">Run the researcher agent to select topics and draft plans (<code>--max-topics</code> / <code>-n</code>, default <code>3</code>).</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep research-history</td><td className="py-2">Show past researcher run history.</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep research-push</td><td className="py-2">Push latest research plans to Paperclip.</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep custodian-run</td><td className="py-2">Scan for dead code cleanup candidates (<code>--dry-run/--live</code>, default dry-run; <code>--max-files</code> / <code>-n</code>, default <code>20</code>).</td></tr>
                <tr className="border-b border-border/50"><td className="py-2 pr-4 font-mono text-xs">prep custodian-manifest</td><td className="py-2">Show the custodian archive manifest.</td></tr>
                <tr><td className="py-2 pr-4 font-mono text-xs">prep custodian-push</td><td className="py-2">Push the latest cleanup plan to Paperclip.</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
