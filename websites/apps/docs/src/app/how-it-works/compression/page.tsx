"use client";

import { ConceptPageShell } from '../../../components/ConceptPageShell';
import { DemoContextOutput } from '../../../components/demos';

const SECTIONS = [
  { id: 'overview',               label: 'How It Works' },
  { id: 'structural-compression', label: 'Levels of Detail' },
  { id: 'tier-adaptive',          label: 'Tier-Adaptive' },
  { id: 'compression-flow',       label: 'Compression Flow' },
  { id: 'preview',                label: 'Output Preview' },
  { id: 'languages',              label: 'Supported Languages' },
  { id: 'fallback',               label: 'Fallback Behaviour' },
];

export default function Page() {
  return (
    <ConceptPageShell
      subtitle="How It Works"
      title="Context Compression"
      description="Structural Level-of-Detail (LOD) compression delivers code context at variable fidelity: top results stay at full source while peripheral files keep signatures or symbol names, adapting automatically to your AI tool's context tier."
      sections={SECTIONS}
    >
        <section id="overview">
          <h2 className="text-2xl font-semibold">How it works</h2>
          <p className="mt-3 text-text-muted leading-relaxed">
            LOD (Levels of Detail) uses SourcePrep&apos;s trace graph to extract functions, classes,
            imports, and docstrings at variable fidelity based on relevance score. Extraction runs
            deterministically on CPU from pre-computed symbol spans without ML inference.
          </p>
          <ul className="mt-4 space-y-2 text-sm text-text-muted list-disc pl-5">
            <li><span className="font-semibold text-text">Score-aware</span> &mdash; high-relevance code stays full, while peripheral files compress to signatures or symbol names</li>
            <li><span className="font-semibold text-text">Tier-adaptive</span> &mdash; Tier 1 clients (50K char budget) receive more full-source files; smaller tiers (20K) receive tighter compression</li>
            <li><span className="font-semibold text-text">Code-aware</span> &mdash; cuts function bodies at AST symbol spans rather than truncating tokens arbitrarily</li>
            <li><span className="font-semibold text-text">Fast path</span> &mdash; designed for sub-10 ms extraction per file from cached trace spans</li>
            <li><span className="font-semibold text-text">Core engine</span> &mdash; included in every tier, including the Apache-2.0 open-source build</li>
            <li><span className="font-semibold text-text">Automatic on context calls</span> &mdash; applied by <code>prep</code>, <code>prep_search</code> context responses, <code>POST /projects/&#123;id&#125;/context</code> (returning per-chunk <code>lod</code> and <code>compression_ratio</code> metadata), and the dashboard Context panel; raw <code>/search</code> endpoints return un-compressed chunk snippets</li>
          </ul>
        </section>

        <hr className="my-10 border-border" />

        {/* LOD Levels */}
        <section id="structural-compression">
          <h2 className="text-2xl font-semibold">Levels of Detail</h2>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-text">
                  <th scope="col" className="py-2 pr-4 font-medium text-text">LOD</th>
                  <th scope="col" className="py-2 pr-4 font-medium text-text">What&apos;s kept</th>
                  <th scope="col" className="py-2 pr-4 font-medium text-text">Fixture ratio</th>
                  <th scope="col" className="py-2 font-medium text-text">When used</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono font-bold">0</td>
                  <td className="py-2 pr-4">Full source</td>
                  <td className="py-2 pr-4">1:1</td>
                  <td className="py-2">Top results (score &ge; threshold) and documentation chunks</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono font-bold">1</td>
                  <td className="py-2 pr-4">Source minus comments</td>
                  <td className="py-2 pr-4">1.1&ndash;1.3&times;</td>
                  <td className="py-2">Tier 1 neighbours</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono font-bold">2</td>
                  <td className="py-2 pr-4">Signatures + docstrings + <code>...</code></td>
                  <td className="py-2 pr-4">1.3&ndash;2.6&times;</td>
                  <td className="py-2">Mid-relevance results</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono font-bold">2.5</td>
                  <td className="py-2 pr-4">Signatures + docstrings (omits module constants)</td>
                  <td className="py-2 pr-4">2&ndash;5&times;</td>
                  <td className="py-2">Tier 2 neighbours and Tier 2.5 hubs</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono font-bold">3</td>
                  <td className="py-2 pr-4">Class skeletons only</td>
                  <td className="py-2 pr-4">~2.6&times;</td>
                  <td className="py-2">Class-heavy files</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono font-bold">4</td>
                  <td className="py-2 pr-4">Imports + symbol names</td>
                  <td className="py-2 pr-4">8&ndash;14&times;</td>
                  <td className="py-2">Low-relevance or trace-expanded neighbours</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono font-bold">5</td>
                  <td className="py-2 pr-4">File path + summary + exports</td>
                  <td className="py-2 pr-4">50&ndash;140&times;</td>
                  <td className="py-2">Peripheral files (score &lt; threshold)</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-sm text-text-muted">
            Ratios above were measured on internal SourcePrep Python source fixtures (7K&ndash;18K
            chars, yielding 3&ndash;20&times; combined payload compression depending on mix). Actual
            ratios depend on function size and file structure.
          </p>
        </section>

        {/* Tier-adaptive */}
        <section id="tier-adaptive">
          <h2 className="text-2xl font-semibold">Tier-Adaptive Compression</h2>
          <p className="mt-3 text-text-muted leading-relaxed">
            SourcePrep detects your AI tool from the MCP handshake and adapts compression to match
            the context window. Larger windows get more full-source files; smaller windows get
            tighter compression so structural coverage still fits.
          </p>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-text">
                  <th scope="col" className="py-2 pr-4 font-medium text-text">Tier</th>
                  <th scope="col" className="py-2 pr-4 font-medium text-text">Clients</th>
                  <th scope="col" className="py-2 pr-4 font-medium text-text">Budget</th>
                  <th scope="col" className="py-2 pr-4 font-medium text-text">Hub files</th>
                  <th scope="col" className="py-2 font-medium text-text">Neighbour LOD</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-semibold text-text">Tier 1</td>
                  <td className="py-2 pr-4">Claude Code, Gemini CLI</td>
                  <td className="py-2 pr-4">50K chars</td>
                  <td className="py-2 pr-4">10 at full source</td>
                  <td className="py-2">LOD 1 (source minus comments)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-semibold text-text">Tier 2</td>
                  <td className="py-2 pr-4">Cursor, Devin Desktop (Windsurf), VS Code + GitHub Copilot</td>
                  <td className="py-2 pr-4">24&ndash;30K chars</td>
                  <td className="py-2 pr-4">6 at full source</td>
                  <td className="py-2">LOD 2.5 (sigs + docstrings)</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-semibold text-text">Tier 2.5</td>
                  <td className="py-2 pr-4">Cline, Roo, Continue</td>
                  <td className="py-2 pr-4">20K chars</td>
                  <td className="py-2 pr-4">4 at LOD 2.5</td>
                  <td className="py-2">LOD 4 (names + imports)</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-sm text-text-muted">
            Tier detection is automatic. The first <code>prep</code> call in each session also
            receives a 50% orientation budget boost for richer initial context.
          </p>
        </section>

        {/* Flow diagram */}
        <section id="compression-flow">
          <h2 className="text-2xl font-semibold">Compression flow</h2>
          <div className="mt-4 rounded-lg bg-surface border border-border p-6 font-mono text-sm leading-relaxed">
            <div className="text-text-muted">Query arrives</div>
            <div className="text-text-muted">&nbsp; &darr;</div>
            <div className="text-text-muted">Semantic search &rarr; scored chunks</div>
            <div className="text-text-muted">&nbsp; &darr;</div>
            <div className="text-text-muted">Detect client tier (1 / 2 / 2.5)</div>
            <div className="text-text-muted">&nbsp; &darr;</div>
            <div className="text-text-muted">assign_lod(score, tier) per file:</div>
            <div className="text-text-muted">&nbsp; Tier 1: &ge;0.40 &rarr; LOD 0, &ge;0.25 &rarr; LOD 2, &ge;0.15 &rarr; LOD 4, &lt;0.15 &rarr; LOD 5</div>
            <div className="text-text-muted">&nbsp; Tier 2: &ge;0.50 &rarr; LOD 0, &ge;0.35 &rarr; LOD 2, &ge;0.20 &rarr; LOD 4, &lt;0.20 &rarr; LOD 5</div>
            <div className="text-text-muted">&nbsp; Tier 2.5: &ge;0.60 &rarr; LOD 0, &ge;0.40 &rarr; LOD 2, &ge;0.25 &rarr; LOD 4, &lt;0.25 &rarr; LOD 5</div>
            <div className="text-text-muted">&nbsp; &darr;</div>
            <div className="text-text-muted">LODExtractor.extract(file, lod, trace_nodes)</div>
            <div className="text-text-muted">&nbsp; &darr;</div>
            <div className="text-text-muted">Compressed context assembled within budget</div>
          </div>
          <p className="mt-3 text-sm text-text-muted">
            The extractor reads pre-computed symbol spans and import edges from the trace graph so
            files do not need re-parsing at query time.
          </p>
        </section>

        {/* Live preview of compressed output */}
        <section id="preview">
          <h2 className="text-2xl font-semibold">What the assembled output looks like</h2>
          <p className="mt-3 text-text-muted leading-relaxed">
            The Context Output view renders the same payload your AI agent receives, including
            per-chunk <code>LOD</code> badges and compression-ratio annotations.
          </p>
          <div className="not-prose mt-4">
            <DemoContextOutput />
            <p className="text-xs text-text-subtle italic -mt-4">
              Live preview: source citations with per-chunk LOD badges and compression ratios.
            </p>
          </div>
        </section>

        {/* Languages */}
        <section id="languages">
          <h2 className="text-2xl font-semibold">Supported languages</h2>
          <p className="mt-3 text-text-muted leading-relaxed">
            Full LOD 2&ndash;5 extraction requires symbol spans from the Rust Tree-sitter parser,
            which currently extracts AST symbols for 8 code languages:
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {['Python', 'TypeScript', 'JavaScript', 'Rust', 'Go', 'Java', 'C', 'C++'].map((lang) => (
              <span key={lang} className="px-2 py-1 text-xs rounded bg-surface border border-border font-mono">{lang}</span>
            ))}
          </div>
          <p className="mt-3 text-sm text-text-muted">
            Markdown files skip LOD extraction and pass their matched passage verbatim at{' '}
            <code>LOD 0</code>. Languages without a Tree-sitter symbol parser (such as Swift,
            Kotlin, C#, Ruby, PHP, Dart, or Scala) fall back gracefully to <code>LOD 0</code>{' '}
            (full source) when <code>lod &gt;= 2</code> is requested.
          </p>
        </section>

        {/* Fallback */}
        <section id="fallback">
          <h2 className="text-2xl font-semibold">Fallback behaviour</h2>
          <p className="mt-3 text-text-muted leading-relaxed">
            Compression is <span className="font-semibold text-text">best-effort</span>. If the trace graph does not have symbol
            data for a file (for example, a newly added file or a language without AST symbol spans),
            SourcePrep falls back to <code>LOD 0</code> and sets <code>fallback: true</code> in the
            extractor result.
          </p>
          <div className="mt-4 rounded-lg border border-blue-500/20 bg-blue-500/5 p-4 text-sm text-text-muted">
            <span className="font-semibold text-blue-600">Tip:</span> Keep your index up to date (enable the
            file watcher or rebuild regularly) for consistent compression across edited files.
          </div>
        </section>
    </ConceptPageShell>
  );
}
