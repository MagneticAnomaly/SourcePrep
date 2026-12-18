"use client";

import { AnimatedIDE, ideAddCsvExportDemo } from '../../../components/cli-demos';
import { MCP_TOOLS } from '@prep/ui';
import { AnchorHeading } from '../../../components/AnchorHeading';

export default function IdeIntegrationsPage() {
  const ideTools = MCP_TOOLS.filter((t) => t.category === 'ide');

  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/mcp" className="text-sm text-text-muted hover:text-primary transition-colors">
          ← Back to Integrations
        </a>

        <div className="mt-6">
          <h1 className="text-3xl font-bold tracking-tight">
            Agentic IDEs
          </h1>
          <p className="mt-4 text-lg text-text-muted">
            Connect Cursor (primary), Devin Desktop (Windsurf), Antigravity, VS Code + GitHub Copilot, Zed, and Cline to your local SourcePrep index over stdio MCP.
          </p>
        </div>

        <div className="mt-8 prose max-w-none">
          <p>
            When an editor supports the Model Context Protocol (MCP), its coding assistant queries SourcePrep tools (<code>prep</code>, <code>prep_search</code>, <code>prep_impact</code>, <code>prep_audit</code>, <code>prep_observe</code>, <code>prep_concepts</code>, and <code>prep_projects</code>) directly before proposing edits.
          </p>

          <div className="not-prose my-8">
            <AnimatedIDE script={ideAddCsvExportDemo} />
            <p className="text-xs text-text-muted text-center italic mt-2">
              Preview of a chat-style assistant session calling the SourcePrep MCP tools <code>prep_search</code> and <code>prep_impact</code>.
            </p>
          </div>

          <AnchorHeading id="setup" level="h2">Integration Setup</AnchorHeading>
          <p>
            Start the SourcePrep daemon locally (<code>prep serve</code>) before sending requests from your editor, then add the configuration snippet below and reload your window. For standalone single-process execution without a running daemon, pass <code>--mode direct</code> in <code>args</code> (or run <code>prep mcp-config --mode direct</code>). Direct mode serves a subset of the tools: <code>prep_impact</code>, <code>prep_audit</code>, and <code>prep_observe</code> need the daemon. If your editor cannot find <code>prep</code>, use its absolute path as the <code>command</code> value; <code>prep mcp-config</code> prints it.
          </p>
        </div>

        <div className="mt-12 space-y-12">
          {ideTools.map((tool) => (
            <section
              key={tool.id}
              id={tool.id}
              className="scroll-mt-24 border border-border bg-surface p-6 rounded-2xl"
            >
              <h3 className="text-2xl font-bold mb-1 group flex items-center gap-2">
                {tool.name}
              </h3>
              <p className="text-sm text-text-subtle mb-4 font-mono break-all">
                {tool.file} <span className="text-text-subtle/60">({tool.fileHint})</span>
              </p>
              {tool.cliCommand && (
                <pre className="mb-3 bg-surface-raised border border-border rounded-xl px-4 py-3 text-xs font-mono overflow-x-auto">
                  {tool.cliCommand}
                </pre>
              )}
              <pre className="bg-background border border-border-subtle rounded-xl p-5 text-sm font-mono overflow-x-auto whitespace-pre">
                {tool.snippet ?? JSON.stringify(tool.config, null, 2)}
              </pre>
              {tool.notes && (
                <p className="text-sm text-text-muted mt-4 border-l-2 border-primary/50 pl-3 break-words">
                  {tool.notes}
                </p>
              )}
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
