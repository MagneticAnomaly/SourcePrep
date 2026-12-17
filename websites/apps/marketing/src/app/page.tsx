"use client";

import { MarketingHero } from '@prep/ui';
import { DevMarketingHero } from './DevMarketingHero';
import { YaleBroadsheet } from '@/components/broadsheet/YaleBroadsheet';

export default function Page() {
  const showDevToolbar = process.env.NODE_ENV !== 'production';

  return (
    <main className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-12 md:py-16 space-y-16 md:space-y-24">
        {/* Hero */}
        {showDevToolbar ? <DevMarketingHero /> : <MarketingHero variant="yale" />}

        {/* SEO — screen-reader only, crawlers only */}
        <section className="sr-only">
          <h2>What is SourcePrep?</h2>
          <p>
            SourcePrep is an Apache-2.0 local codebase intelligence MCP server for AI coding agents.
            It builds a local code index in Rust using tree-sitter and ONNX embeddings, then pairs that graph with local/private LLMs via Ollama or cloud BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google).
            Connect one MCP server to Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code with Copilot, and any MCP-compatible tool.
          </p>
        </section>

        <YaleBroadsheet />
      </div>
    </main>
  );
}
