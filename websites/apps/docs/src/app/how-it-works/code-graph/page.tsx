"use client";

import { Cpu, Network, Eye, Zap, Code2, FileSearch } from 'lucide-react';
import { AnimatedCLI, impactExtractServiceDemo } from '../../../components/cli-demos';
import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoTraceGraph, DemoNodeDetailPanel } from '../../../components/demos';
import { ConceptPageShell } from '../../../components/ConceptPageShell';

const SECTIONS = [
  { id: 'why',           label: 'Why a Graph' },
  { id: 'rust-engine',   label: 'Rust Engine' },
  { id: 'the-graph',     label: 'What It Maps' },
  { id: 'visualization', label: 'Visualizing the Graph' },
  { id: 'usage',         label: 'How Agents Use It' },
  { id: 'beyond',        label: 'Beyond the Graph' },
];

const RELATIONSHIPS = [
  { icon: <Code2 className="w-4 h-4" />,    title: 'Definitions', body: 'Where is a symbol declared? Files, classes, functions, types.' },
  { icon: <FileSearch className="w-4 h-4" />, title: 'References', body: 'Where is the symbol used? Imports in every parsed language, plus same-file call sites in TypeScript and JavaScript. Other call edges can be added by the inferred-edges stage.' },
  { icon: <Network className="w-4 h-4" />,  title: 'Imports',     body: 'What does file A depend on? Module-level dependency edges.' },
];

export default function Page() {
  return (
    <ConceptPageShell
      subtitle="Structural Backbone"
      title="Code Graph"
      description="SourcePrep maintains a parallel structural graph of your codebase — a directed graph of imports, definitions, and references — so your AI can locate where symbols are defined and trace which files depend on them."
      sections={SECTIONS}
    >
      <section id="why">
        <h2 className="text-2xl font-semibold text-text mb-4">Why a Graph</h2>
        <p className="text-text-muted leading-relaxed">
          Vector embeddings measure semantic similarity, which surfaces files that discuss a symbol
          rather than the exact files that define or call it. The Code Graph adds a deterministic
          structural layer derived directly from syntax trees. Deeper enrichment stages then layer
          inferred cross-language edges and summaries on top using your configured local or BYOK LLM.
        </p>
      </section>

      <section id="rust-engine">
        <h2 className="text-2xl font-semibold text-text mb-4">Rust Engine</h2>
        <p className="text-text-muted leading-relaxed mb-6">
          The Code Graph is built by a parallel Rust engine (<code>prep-engine</code>) running
          alongside the Python daemon. Tree-sitter generates concrete syntax trees for symbol and
          import extraction.
        </p>
        <div className="rounded-lg border border-border bg-surface p-5 flex items-start gap-4">
          <div className="text-primary flex-shrink-0 mt-0.5"><Cpu className="w-5 h-5" /></div>
          <div className="space-y-2">
            <p className="text-sm text-text"><span className="font-semibold">Parallel parsing:</span> Parses files across CPU cores via Rayon without model inference.</p>
            <p className="text-sm text-text"><span className="font-semibold">Accuracy:</span> Tree-sitter concrete syntax trees rather than fragile regex scans.</p>
            <p className="text-sm text-text"><span className="font-semibold">Supported languages:</span> Full AST extraction for 8 code languages (Python, TypeScript/TSX, JavaScript, Go, Rust, Java, C, C++) plus Markdown structural parsing; other languages register as file-level nodes.</p>
          </div>
        </div>
      </section>

      <section id="the-graph">
        <h2 className="text-2xl font-semibold text-text mb-2">What It Maps</h2>
        <p className="text-text-muted leading-relaxed mb-6">The graph answers three kinds of question. Its edge kinds include contains, imports, calls, inherits, references, and links_to:</p>
        <div className="space-y-3">
          {RELATIONSHIPS.map((r) => (
            <div key={r.title} className="flex items-start gap-4 rounded-lg border border-border bg-surface px-5 py-4">
              <div className="flex-shrink-0 mt-1 text-primary">{r.icon}</div>
              <div className="flex-1 min-w-0">
                <div className="font-mono font-bold text-sm text-text mb-1">{r.title}</div>
                <p className="text-sm text-text-muted">{r.body}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section id="visualization">
        <h2 className="text-2xl font-semibold text-text mb-4">Visualizing the Graph</h2>
        <p className="text-text-muted leading-relaxed mb-4">
          The <span className="font-semibold text-text">Code Graph</span> panel in the dashboard provides an
          interactive way to explore relationships. Click any file to see its immediate dependencies (upstream)
          and consumers (downstream); toggle to a list view for exact import counts and symbol references.
        </p>
        <div className="not-prose">
          <DemoTraceGraph />
          <p className="text-xs text-text-subtle italic -mt-4">
            Live preview: file-level dependencies and import relationships.
          </p>
        </div>

        <div className="not-prose mt-6">
          <DemoNodeDetailPanel />
          <p className="text-xs text-text-subtle italic -mt-4">
            Click any node in the graph to drill down — definitions, references, and import chain for that symbol.
          </p>
        </div>
      </section>

      <section id="usage">
        <h2 className="text-2xl font-semibold text-text mb-4">How Agents Use It</h2>
        <p className="text-text-muted leading-relaxed mb-4">
          Agents query the graph through <code>prep_search</code>, which has{' '}
          <span className="font-semibold text-text">trace expansion</span> enabled by default, or
          call <code>prep_impact</code> directly for caller and dependency traversal. During search
          expansion, SourcePrep:
        </p>
        <ol className="list-decimal pl-5 space-y-1 text-text-muted">
          <li>Finds the primary chunks via vector search.</li>
          <li>Takes the files those chunks came from.</li>
          <li>Queries the Code Graph for files connected to them by graph edges.</li>
          <li>Expands the context to include those related files, even if they didn&apos;t match the search keywords.</li>
        </ol>

        <div className="mt-6 rounded-lg border border-info/40 bg-info/10 p-4">
          <p className="text-sm font-semibold text-text mb-2"><Eye className="inline w-4 h-4 mr-1" />Example</p>
          <p className="text-sm text-text-muted">
            You ask &quot;how is billing calculated?&quot; Vector search finds <code>billing.py</code>. The
            Code Graph notices <code>billing.py</code> imports <code>tax_rates.py</code> — so SourcePrep
            includes <code>tax_rates.py</code> in the context automatically, preventing the AI from
            hallucinating tax logic.
          </p>
        </div>

        <div className="mt-6">
          <AnimatedCLI script={impactExtractServiceDemo} />
        </div>
        <p className="text-xs text-text-muted text-center italic mt-2">
          Example agent session: checking the transitive dependents of an auth change and an anchored architectural rule over MCP before editing.
        </p>
      </section>

      <section>
        <AnchorHeading id="beyond" level="h2">Beyond the Graph</AnchorHeading>
        <p className="mt-3 text-text-muted leading-relaxed">
          The Code Graph is the structural foundation for the 15-stage{' '}
          <a href="/how-it-works/graph-enrichment" className="text-primary hover:underline">Graph Enrichment</a>{' '}
          pipeline, which adds inferred cross-language edges, module groupings, and architectural
          summaries your AI can reason over.
        </p>
        <a
          href="/how-it-works/graph-enrichment"
          className="inline-flex items-center gap-2 mt-4 text-sm font-medium text-primary hover:underline"
        >
          Read the Graph Enrichment guide <Zap className="w-4 h-4" />
        </a>
      </section>
    </ConceptPageShell>
  );
}
