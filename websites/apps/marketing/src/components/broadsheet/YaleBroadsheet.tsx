"use client";

import { EpistemicLens } from './EpistemicLens';
import { DiagnosticWorkbench } from './DiagnosticWorkbench';
import { MemorySystemPlate } from './MemorySystemPlate';
import { ProtocolMatrix } from './ProtocolMatrix';

export function YaleBroadsheet() {
  return (
    <div className="flex flex-col">
      {/* 1. Structural Code Graph vs. raw text search */}
      <EpistemicLens />

      {/* 2. Background MCP workflow + live Claude Desktop demo */}
      <DiagnosticWorkbench />

      {/* 3. Multi-project dashboard, Graph Enrichment, Persistent Agent Memory & Concepts */}
      <MemorySystemPlate />

      {/* 4. Supported MCP clients & local install CTAs */}
      <ProtocolMatrix />
    </div>
  );
}
