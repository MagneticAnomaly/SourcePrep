"use client";

import type { ReactNode } from 'react';
import { MarketingHero } from '@prep/ui';
import { DevMarketingHero } from '@/app/DevMarketingHero';

/**
 * The top of the homepage and its container: the hero plate, the crawler-only
 * summary, and the page container. The chapters below the hero are passed in,
 * so the homepage and the legacy `YaleBroadsheet` page share one hero.
 */
export function HomeShell({ children }: { children: ReactNode }) {
  const showDevToolbar = process.env.NODE_ENV !== 'production';

  return (
    <div className="broadsheet-page min-h-screen bg-background text-text">
      {/* Hero Plate. The space above the hero, and its centring in a tall
          window, come from the .broadsheet-hero-plate rules in globals.css. */}
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="broadsheet-hero-plate flex flex-col border-b border-border pt-4 pb-3 md:pb-4">
          <div className="broadsheet-hero-slot w-full min-w-0">
            {showDevToolbar ? <DevMarketingHero /> : <MarketingHero variant="yale" />}
          </div>
        </div>
      </div>

      {/* SEO — screen-reader only, crawlers only */}
      <section className="sr-only">
        <h2>What is SourcePrep?</h2>
        <p>
          SourcePrep is an Apache-2.0 local codebase intelligence MCP server for AI coding agents.
          It builds a code index in Rust with Tree-sitter and ONNX embeddings, and uses local Ollama models or your own cloud API keys (Ollama Cloud, Anthropic, OpenAI, Google).
          Connect one MCP server to Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code with Copilot, and any MCP-compatible tool.
        </p>
      </section>

      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {children}
      </div>
    </div>
  );
}
