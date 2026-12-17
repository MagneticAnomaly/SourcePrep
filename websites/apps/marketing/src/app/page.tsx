"use client";

import { MarketingHero } from '@prep/ui';
import { DevMarketingHero } from './DevMarketingHero';
import { YaleBroadsheet } from '@/components/broadsheet/YaleBroadsheet';

export default function Page() {
  const showDevToolbar = process.env.NODE_ENV !== 'production';

  return (
    <div className="min-h-screen bg-background text-text">
      {/* Hero Plate */}
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="broadsheet-hero-plate flex flex-col border-b border-border pt-4 pb-3 md:pt-5 md:pb-4 lg:pt-4 lg:pb-4">
          <div className="broadsheet-hero-slot my-auto w-full min-w-0">
            {showDevToolbar ? <DevMarketingHero /> : <MarketingHero variant="yale" />}
          </div>
          <nav
            aria-label="Broadsheet chapters"
            className="mt-auto border-t border-border/40 pt-4 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 font-mono text-[11px] uppercase tracking-wider text-text-muted"
          >
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
              <a href="#code-graph" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">01</span>Code Graph
              </a>
              <a href="#background-mcp" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">02</span>Background MCP
              </a>
              <a href="#dashboard-memory" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">03</span>Dashboard &amp; Memory
              </a>
              <a href="#llms-mcp-install" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">04</span>MCP &amp; Install
              </a>
            </div>
            <a
              href="#code-graph"
              className="hidden sm:inline-flex items-center gap-1.5 text-text-muted hover:text-primary transition-colors"
            >
              <span>Read broadsheet</span>
              <span aria-hidden="true">&darr;</span>
            </a>
          </nav>
        </div>
      </div>

      {/* SEO — screen-reader only, crawlers only */}
      <section className="sr-only">
        <h2>What is SourcePrep?</h2>
        <p>
          SourcePrep is an Apache-2.0 local codebase intelligence MCP server for AI coding agents.
          It builds a local code index in Rust using tree-sitter and ONNX embeddings, then pairs that graph with local/private LLMs via Ollama or cloud BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google).
          Connect one MCP server to Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code with Copilot, and any MCP-compatible tool.
        </p>
      </section>

      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <YaleBroadsheet />
      </div>
    </div>
  );
}
