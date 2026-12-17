"use client";

import { Search, Scale, Ruler, Minimize2, FileCode } from 'lucide-react';
import { AnchorHeading } from '../../../components/AnchorHeading';
import { ConceptPageShell } from '../../../components/ConceptPageShell';
import { DemoContextOutput } from '../../../components/demos';

const SECTIONS = [
  { id: 'why',         label: 'Why Assembly Matters' },
  { id: 'retrieval',   label: 'Retrieval' },
  { id: 'scoring',     label: 'Scoring & Weighting' },
  { id: 'budgeting',   label: 'Budgeting' },
  { id: 'compression', label: 'Smart Compression' },
  { id: 'formatting',  label: 'Formatting' },
  { id: 'ui-controls', label: 'Panel Controls' },
];

const STEPS = [
  {
    icon: <Search className="w-4 h-4" />,
    name: 'RETRIEVAL',
    title: 'Retrieval',
    body: (
      <>Candidates from multiple sources — semantic search (top-K vector similarity), keyword search (BM25), and the Code Graph (related definitions and call sites, when trace expansion is on).</>
    ),
  },
  {
    icon: <Scale className="w-4 h-4" />,
    name: 'SCORING',
    title: 'Scoring & Weighting',
    body: (
      <>Re-scored on relevance (vector distance), the kind of question being asked (auto-classified — see <a href="/how-it-works/smart-search" className="text-primary hover:underline">Smart Search</a> for the 7-intent taxonomy), file-type weights (docs vs code vs tests), path weights (per-directory multipliers), priming (<code>AGENTS.md</code> and primer files get a global boost), and recency.</>
    ),
  },
  {
    icon: <Ruler className="w-4 h-4" />,
    name: 'BUDGETING',
    title: 'Budgeting & Truncation',
    body: (
      <>You specify a <code>max_chars</code> or <code>max_tokens</code> budget. Chunks are sorted by final score, greedily added until near full, with class headers and function signatures preserved as &quot;glue&quot; for context.</>
    ),
  },
  {
    icon: <Minimize2 className="w-4 h-4" />,
    name: 'COMPRESSION',
    title: 'Smart Compression',
    body: (
      <>Code files are compressed structurally using Level-of-Detail (LOD) extraction based on relevance score and client context tier — see <a href="/how-it-works/compression" className="text-primary hover:underline">Context Compression</a>. Documentation files skip LOD extraction and keep their matched passages verbatim at LOD 0.</>
    ),
  },
  {
    icon: <FileCode className="w-4 h-4" />,
    name: 'FORMATTING',
    title: 'Formatting',
    body: (
      <>Final output is XML, Markdown, or JSON, with file path citations (<code>@src/file.ts:10-20</code>) that AI editors parse to render &quot;Click to Open&quot; links.</>
    ),
  },
];

function StepCard({ step, index }: { step: typeof STEPS[number]; index: number }) {
  return (
    <div className="flex items-start gap-4 rounded-lg border border-border bg-surface px-5 py-4">
      <div className="flex-shrink-0 flex items-center justify-center w-8 h-8 rounded-full border border-border bg-background text-xs font-bold font-mono text-text-muted">
        {index + 1}
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-1">
          <span className="text-primary">{step.icon}</span>
          <span className="font-mono font-bold text-sm text-text">{step.name}</span>
        </div>
        <p className="text-sm text-text-muted">{step.body}</p>
      </div>
    </div>
  );
}

export default function Page() {
  return (
    <ConceptPageShell
      subtitle="Pipeline"
      title="Context Assembly"
      description="Retrieving code is easy. Assembling it into a coherent prompt that fits the context window while maximizing information density is hard. Five steps: retrieve, score, budget, compress, format — each tunable, all running locally on your machine."
      sections={SECTIONS}
    >
      <section id="why">
        <h2 className="text-2xl font-semibold text-text mb-4">Why Assembly Matters</h2>
        <p className="text-text-muted leading-relaxed">
          Naive RAG dumps top-K chunks and hopes the model picks signal from noise. SourcePrep treats context
          as a budget to be allocated — every chunk is scored, weighted by intent, compressed by relevance,
          and formatted with citations the AI can actually navigate.
        </p>
      </section>

      <section>
        <h2 className="text-2xl font-semibold text-text mb-2">The Assembly Pipeline</h2>
        <p className="text-text-muted leading-relaxed mb-6">
          Five steps run in sequence. Each step has knobs in the dashboard&apos;s Context Assembler panel.
        </p>
        <div className="space-y-3">
          {STEPS.map((step, i) => (
            <div key={step.name} id={i === 0 ? 'retrieval' : i === 1 ? 'scoring' : i === 2 ? 'budgeting' : i === 3 ? 'compression' : 'formatting'} className="scroll-mt-24">
              <StepCard step={step} index={i} />
            </div>
          ))}
        </div>

        <pre className="mt-8 rounded-lg bg-surface border border-border p-4 font-mono text-xs text-text-muted overflow-x-auto">
{`[src/prep/core/indexer.py | @src/prep/core/indexer.py | lod=2]
def build_index(project_path: str, config: IndexConfig) -> Index:
    """Build a semantic index for the given project."""
    ...

---

[@src/prep/api/routes.py | lod=4]
from fastapi import APIRouter
@app.post("/projects/{project_id}/search")`}
        </pre>
        <p className="text-xs text-text-muted text-center italic mt-2">
          Example assembled context payload returned to an agent with per-file LOD headers.
        </p>

        <div className="not-prose mt-8">
          <DemoContextOutput />
          <p className="text-xs text-text-subtle italic -mt-4">
            Dashboard preview of an assembled payload — chunks carry source citations and LOD/compression badges.
          </p>
        </div>
      </section>

      <section>
        <AnchorHeading id="ui-controls" level="h2">Tuning Assembly Parameters</AnchorHeading>
        <p className="mt-3 text-text-muted leading-relaxed mb-6">
          Context requests accept retrieval and formatting controls through the{' '}
          <a href="/dashboard" className="text-primary hover:underline">Dashboard</a> and{' '}
          <a href="/mcp" className="text-primary hover:underline">MCP tools</a>:
        </p>

        <div className="grid gap-6 md:grid-cols-2">
          <div className="rounded-lg border border-border bg-surface p-6">
            <h3 className="font-semibold text-text mb-3">Budget &amp; Retrieval</h3>
            <ul className="space-y-3 text-sm text-text-muted">
              <li>
                <span className="font-semibold text-text">Chunks (k):</span> maximum candidate code
                blocks pulled before deduplication and compression (default: <code>5</code>).
              </li>
              <li>
                <span className="font-semibold text-text">Max chars:</span> hard character budget
                for the assembled output (default: <code>12,000</code>, automatically adjusted by
                MCP client tier when omitted).
              </li>
            </ul>
          </div>

          <div className="rounded-lg border border-border bg-surface p-6">
            <h3 className="font-semibold text-text mb-3">Output Representation</h3>
            <ul className="space-y-3 text-sm text-text-muted">
              <li>
                <span className="font-semibold text-text">Sources:</span> prepends{' '}
                <code>@path/to/file:line-line</code> citation headers so editors can open matched spans.
              </li>
              <li>
                <span className="font-semibold text-text">Scores:</span> includes normalized
                relevance scores (<code>0.0–1.0</code>) for inspecting ranking decisions.
              </li>
              <li>
                <span className="font-semibold text-text">Structured:</span> returns chunk objects,
                scores, and compression metadata in JSON for programmatic callers.
              </li>
            </ul>
          </div>
        </div>
      </section>
    </ConceptPageShell>
  );
}
