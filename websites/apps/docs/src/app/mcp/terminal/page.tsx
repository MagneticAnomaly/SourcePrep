"use client";

import { AnimatedCLI, searchRetryReuseDemo } from '../../../components/cli-demos';
import { MCP_TOOLS } from '@prep/ui';
import { AnchorHeading } from '../../../components/AnchorHeading';

export default function TerminalIntegrationsPage() {
  const terminalTools = MCP_TOOLS.filter((t) => t.category === 'cli');

  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/mcp" className="text-sm text-text-muted hover:text-primary transition-colors">
          ← Back to Integrations
        </a>

        <div className="mt-6 flex items-center gap-4">
          <div className="p-3 bg-primary/10 rounded-xl border border-primary/20 text-primary">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-8 h-8" aria-hidden="true">
              <path d="M4 17l6-6-6-6M12 19h8" />
            </svg>
          </div>
          <div>
            <h1 className="text-3xl font-bold tracking-tight">
              CLI Agents
            </h1>
            <p className="mt-1 text-lg text-text-muted">
              Connect Claude Code, OpenAI Codex, Gemini CLI, and other MCP-aware command-line agents directly to your local index.
            </p>
          </div>
        </div>

        <div className="mt-8 prose max-w-none">
          <p>
            Command-line coding agents run outside an IDE, so connecting SourcePrep locally lets them run semantic searches and check blast radii from the terminal. Claude Code is the primary target; OpenAI Codex and Gemini CLI connect to the same local MCP server.
          </p>

          <AnchorHeading id="setup" level="h2">Integration Setup</AnchorHeading>
          <p>
            Start the SourcePrep daemon locally (<code>prep serve</code>) before opening a terminal chat session, then register SourcePrep using the CLI command or config block for your agent below. To run standalone without the daemon, append <code>--mode direct</code> to <code>args</code> (or generate configs with <code>prep mcp-config --mode direct</code>). Direct mode serves a subset of the tools: <code>prep_impact</code>, <code>prep_audit</code>, and <code>prep_observe</code> need the daemon.
          </p>
          <div className="not-prose my-8">
            <AnimatedCLI script={searchRetryReuseDemo} />
          </div>
          <p className="text-sm text-text-muted text-center italic -mt-4">
            Preview of a chat-style agent session calling the SourcePrep MCP tools <code>prep_search</code> and <code>prep_impact</code>.
          </p>
        </div>

        <div className="mt-12 space-y-12">
          {terminalTools.map((tool) => (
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
