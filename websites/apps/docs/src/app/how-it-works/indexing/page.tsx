"use client";

import { Scale, Target, Cpu, FilterX } from 'lucide-react';
import { AnchorHeading } from '../../../components/AnchorHeading';
import { ConceptPageShell } from '../../../components/ConceptPageShell';
import { DemoIndexStatusLoaded, DemoFolderTreeKnowledgeScope } from '../../../components/demos';

const SECTIONS = [
  { id: 'status',        label: 'Watching your knowledge' },
  { id: 'scope',         label: 'Set the scope first' },
  { id: 'weights',       label: 'Weighted retrieval' },
  { id: 'best-practice', label: 'Best practices' },
  { id: 'under-hood',    label: 'Under the hood' },
];

export default function Page() {
  return (
    <ConceptPageShell
      subtitle="Targeted RAG"
      title="Knowledge & Indexing"
      description="Pick the files your agent needs. SourcePrep indexes your selected scope locally, tracks freshness as files change, and builds a focused context window."
      sections={SECTIONS}
    >
      <section id="status">
        <h2 className="text-2xl font-semibold text-text mb-4">Watching your knowledge</h2>
        <p className="text-text-muted leading-relaxed mb-4">
          The <span className="font-semibold text-text">Knowledge Status</span> readout shows
          whether your index is ready and in sync with the files on disk.
        </p>

        <DemoIndexStatusLoaded />
        <p className="text-xs text-text-subtle italic -mt-2 mb-4">
          The Knowledge Status panel — chunk count, embedding model, last build, and live freshness.
        </p>

        <p className="text-text-muted leading-relaxed mb-3">
          The status badge tells you whether you can trust what the agent is reading right now:
        </p>
        <ul className="list-disc pl-5 space-y-1 text-text-muted">
          <li><span className="text-emerald-500 font-medium">Fresh</span> — every chunk on disk is in the index.</li>
          <li><span className="text-amber-500 font-medium">Stale</span> — files changed; the file watcher reindexes modified files on save.</li>
          <li><span className="text-blue-500 font-medium">Building</span> — the background worker is processing files now.</li>
        </ul>
      </section>

      <section id="scope">
        <h2 className="text-2xl font-semibold text-text mb-4">Set the scope first</h2>
        <p className="text-text-muted leading-relaxed mb-4">
          SourcePrep indexes the slice of your repository relevant to your current work rather than
          forcing the whole tree into search results. The <span className="font-semibold text-text">Knowledge Scope</span> tree
          tracks which folders and files are included or excluded.
        </p>

        <DemoFolderTreeKnowledgeScope />
        <p className="text-xs text-text-subtle italic -mt-2 mb-4">
          The Knowledge Scope panel — the file tree where you pick what your agent will know about.
        </p>

        <p className="text-text-muted leading-relaxed mb-4">
          By default SourcePrep respects your <code>.gitignore</code> and drops standard noise
          directories so you don&apos;t have to spell them out:
        </p>
        <div className="rounded-lg border border-border bg-surface p-5 flex items-start gap-4">
          <div className="text-primary flex-shrink-0 mt-0.5"><FilterX className="w-5 h-5" /></div>
          <div>
            <h3 className="font-medium text-sm text-text mb-1">Excluded by default</h3>
            <p className="text-sm text-text-muted font-mono text-xs">
              node_modules/ · dist/ · build/ · .git/ · .next/ · target/ · venv/ · __pycache__/
            </p>
          </div>
        </div>

        <p className="text-sm text-text-muted mt-4">
          See <a href="/guides/knowledge-scope" className="text-primary hover:underline">Knowledge Scope</a> for
          the full include/exclude pattern syntax and named scope presets.
        </p>
      </section>

      <section id="weights">
        <h2 className="text-2xl font-semibold text-text mb-4">Weighted retrieval</h2>
        <p className="text-text-muted leading-relaxed mb-4">
          Within the scope you picked, not all folders deserve equal weight at query time. Path
          weights are query-time multipliers — boost the folders you want the agent to lean into,
          suppress the ones that are technically in scope but you don&apos;t want crowding results.
          No rebuild required.
        </p>

        <div className="rounded-lg border border-border bg-surface p-5 flex items-start gap-4">
          <div className="text-primary flex-shrink-0 mt-0.5"><Scale className="w-5 h-5" /></div>
          <div>
            <h3 className="font-medium text-sm text-text mb-1">Range 0.0 – 2.0</h3>
            <p className="text-sm text-text-muted">
              <code>1.0</code> = neutral. <code>1.5</code> boosts a folder 50% at ranking time.
              <code> 0.0</code> effectively hides it. Most-specific path wins.
            </p>
          </div>
        </div>

        <p className="text-sm text-text-muted mt-4">
          Full details in the <a href="/guides/path-weights" className="text-primary hover:underline">Path Weights</a> guide.
        </p>
      </section>

      <section id="best-practice">
        <h2 className="text-2xl font-semibold text-text mb-4">Best practices</h2>
        <p className="text-text-muted leading-relaxed mb-4">
          A tighter scope outperforms a broad one at the same token budget. The agent fights less
          noise to find relevant code, and retrieval stays fast. Scope to what you are working on
          and widen only when a task spans more of the tree.
        </p>

        <h3 className="text-lg font-semibold text-text mt-6 mb-3">How big should your scope be?</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr className="border-b border-border text-left text-text">
                <th scope="col" className="py-2 pr-4 font-medium">Scope</th>
                <th scope="col" className="py-2 font-medium">What it gets you</th>
              </tr>
            </thead>
            <tbody className="text-text-muted">
              <tr className="border-b border-border/50">
                <td className="py-2 pr-4 font-semibold text-text whitespace-nowrap">2–5 files</td>
                <td className="py-2">Just paste it. Below this an index is overkill.</td>
              </tr>
              <tr className="border-b border-border/50">
                <td className="py-2 pr-4 font-semibold text-text whitespace-nowrap">5–15 files</td>
                <td className="py-2">Sweet spot for focused work. Retrieval is essentially deterministic — the agent sees what you scoped.</td>
              </tr>
              <tr className="border-b border-border/50">
                <td className="py-2 pr-4 font-semibold text-text whitespace-nowrap">15–50 files</td>
                <td className="py-2">Selective retrieval, still excellent for focused tasks.</td>
              </tr>
              <tr className="border-b border-border/50">
                <td className="py-2 pr-4 font-semibold text-text whitespace-nowrap">50–200 files</td>
                <td className="py-2">Works fine; start using path weights to suppress noise.</td>
              </tr>
              <tr>
                <td className="py-2 pr-4 font-semibold text-text whitespace-nowrap">200+ files</td>
                <td className="py-2">Works for broad refactors; lean on path weights or sub-scopes.</td>
              </tr>
            </tbody>
          </table>
        </div>

        <h3 className="text-lg font-semibold text-text mt-8 mb-3">When each scope size fits</h3>
        <div className="rounded-lg border border-border bg-surface p-5 flex items-start gap-4">
          <div className="text-primary flex-shrink-0 mt-0.5"><Target className="w-5 h-5" /></div>
          <div className="flex-1 space-y-3">
            <div>
              <h4 className="font-medium text-sm text-text mb-1">Working on a feature</h4>
              <p className="text-sm text-text-muted">
                Scope to that feature&apos;s folder plus its immediate dependencies. Two or three
                directories is often enough.
              </p>
            </div>
            <div>
              <h4 className="font-medium text-sm text-text mb-1">Refactor pass</h4>
              <p className="text-sm text-text-muted">
                Broader scope is fine — lean on path weights to suppress test fixtures, vendored
                code, and anything you don&apos;t want the agent to mirror.
              </p>
            </div>
            <div>
              <h4 className="font-medium text-sm text-text mb-1">Quick Q&amp;A</h4>
              <p className="text-sm text-text-muted">
                Narrowest scope wins. If you know which file the answer lives in, scope to just that
                directory.
              </p>
            </div>
          </div>
        </div>
      </section>

      <section>
        <AnchorHeading id="under-hood" level="h2">Under the hood</AnchorHeading>
        <p className="mt-3 text-text-muted leading-relaxed">
          Code files in scope are split into overlapping character-budget chunks (<code>2,000</code>{' '}
          chars with <code>200</code>-char overlap) and Markdown files are split by heading
          sections. Each chunk is embedded locally with the built-in ONNX embedder (or your
          configured Ollama embedding model) and stored alongside your project metadata. In
          parallel, the Rust Tree-sitter engine parses source structure to build the{' '}
          <a href="/how-it-works/code-graph" className="text-primary hover:underline">Code Graph</a>.
          A file watcher detects saves and incrementally re-embeds changed files.
        </p>
        <div className="mt-4 rounded-lg border border-border bg-surface p-5 flex items-start gap-4">
          <div className="text-primary flex-shrink-0 mt-0.5"><Cpu className="w-5 h-5" /></div>
          <div>
            <h3 className="font-medium text-sm text-text mb-1">8 AST languages + Markdown, CPU-capable</h3>
            <p className="text-sm text-text-muted">
              The Rust Tree-sitter parser extracts AST symbols and imports for Python, TypeScript/TSX,
              JavaScript, Go, Rust, Java, C, and C++, plus structural Markdown sections; other
              supported file extensions register as file-level nodes. ONNX embeddings run on CPU by
              default (with automatic CoreML, CUDA, or DirectML acceleration when available), so
              indexing needs no GPU.
            </p>
          </div>
        </div>
        <p className="text-sm text-text-muted mt-4">
          Local indexing and embeddings stay on your machine. Downstream{' '}
          <a href="/how-it-works/graph-enrichment" className="text-primary hover:underline">Graph Enrichment</a>{' '}
          and reasoning passes run against your chosen local Ollama/LM Studio models or BYOK cloud
          APIs. For embedding options, see{' '}
          <a href="/how-it-works/embeddings" className="text-primary hover:underline">Built-in Embeddings</a>;
          to initialize and build a project from scratch, see{' '}
          <a href="/getting-started/quick-start" className="text-primary hover:underline">Quick Start</a>.
        </p>
      </section>
    </ConceptPageShell>
  );
}
