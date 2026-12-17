import React, { useId } from 'react';
import { Check, Minus, X } from 'lucide-react';

export interface CompetitorMatrixProps {
  className?: string;
  mobileVariant?: 'detailed' | 'simplified';
  mobileAction?: React.ReactNode;
}

type Status = 'full' | 'partial' | 'none';

interface Competitor {
  id: string;
  name: string;
  category: string;
}

interface CellData {
  primary: string;
  note?: string;
  status: Status;
}

interface ComparisonRow {
  id: string;
  dimension: string;
  description: string;
  prep: CellData;
  competitors: Record<string, CellData>;
}

interface TradeOffNote {
  name: string;
  summary: string;
}

const competitors: Competitor[] = [
  { id: 'claude-code', name: 'Claude Code', category: 'Built-in CLI' },
  { id: 'cursor', name: 'Cursor', category: 'Built-in IDE' },
  { id: 'augment', name: 'Augment Code', category: 'Commercial MCP' },
  { id: 'greptile', name: 'Greptile', category: 'Code Graph & PR' },
  { id: 'serena', name: 'Serena', category: 'Local LSP MCP' },
  { id: 'gitnexus', name: 'GitNexus', category: 'Local Graph MCP' },
];

const rows: ComparisonRow[] = [
  {
    id: 'license',
    dimension: 'License & Pricing',
    description: 'Terms and ongoing cost',
    prep: {
      primary: 'Apache-2.0 forever',
      note: 'OSS $0 · Pro $29 once · Teams $9/seat/mo',
      status: 'full',
    },
    competitors: {
      'claude-code': { primary: 'Proprietary', note: 'Claude plan / API billing', status: 'none' },
      cursor: { primary: 'Proprietary', note: 'Per-seat subscription', status: 'none' },
      augment: { primary: 'Proprietary', note: 'Pooled usage (+40% API fee)', status: 'none' },
      greptile: { primary: 'Proprietary', note: '$1/credit PRs; self-host Enterprise', status: 'none' },
      serena: { primary: 'MIT', note: 'Open source, free', status: 'full' },
      gitnexus: { primary: 'PolyForm Noncommercial', note: 'Commercial work requires license', status: 'partial' },
    },
  },
  {
    id: 'graph',
    dimension: 'Code Graph & Indexing',
    description: 'How files and call chains are mapped',
    prep: {
      primary: 'Rust + Tree-sitter AST (8 langs)',
      note: 'Local ONNX + BM25 hybrid retrieval',
      status: 'full',
    },
    competitors: {
      'claude-code': { primary: 'On-demand grep & reads', note: 'Explores per turn without prebuilt graph', status: 'partial' },
      cursor: { primary: 'Local AST chunks', note: 'Embeddings stored in Turbopuffer', status: 'partial' },
      augment: { primary: 'Managed semantic index', note: 'Cross-repo code, wikis & docs', status: 'full' },
      greptile: { primary: 'Full-repo semantic graph', note: 'pgvector + multi-hop PR graph', status: 'full' },
      serena: { primary: 'Live LSP queries (40+ langs)', note: 'Requires running language server', status: 'partial' },
      gitnexus: { primary: 'Local Tree-sitter + LadybugDB', note: 'Precomputed call clusters & flows', status: 'full' },
    },
  },
  {
    id: 'enrichment',
    dimension: 'LLM Enrichment',
    description: 'How semantic rationale and concepts are added',
    prep: {
      primary: 'Local Ollama or cloud BYOK',
      note: 'Generates rationales, concepts & rules',
      status: 'full',
    },
    competitors: {
      'claude-code': { primary: 'Session-time only', note: 'Rebuilds understanding each chat', status: 'partial' },
      cursor: { primary: 'Embedding index only', note: 'No background graph enrichment pass', status: 'none' },
      augment: { primary: 'Cloud context engine', note: 'Managed semantic retrieval layer', status: 'full' },
      greptile: { primary: 'Cloud PR & graph pipeline', note: 'Built around repo PR review history', status: 'full' },
      serena: { primary: 'None', note: 'Static LSP responses only', status: 'none' },
      gitnexus: { primary: 'None', note: 'Static graph clustering only', status: 'none' },
    },
  },
  {
    id: 'compression',
    dimension: 'Token Compression',
    description: 'Fitting callers into bounded prompts',
    prep: {
      primary: 'Structural LOD (3–20×)',
      note: 'Full hits + neighbor signatures, zero GPU',
      status: 'full',
    },
    competitors: {
      'claude-code': { primary: 'Uncompressed slices', note: 'Reads full lines and grep results', status: 'none' },
      cursor: { primary: 'Top-K AST chunks', note: 'Chunked ~500 tokens at query time', status: 'partial' },
      augment: { primary: 'Ranked semantic snippets', note: 'Curated context per tool request', status: 'partial' },
      greptile: { primary: 'Graph-scoped bundles', note: 'Scoped primarily to diff impact', status: 'partial' },
      serena: { primary: 'Raw LSP symbols', note: 'Full bodies/references returned verbatim', status: 'none' },
      gitnexus: { primary: 'Precomputed flow bundles', note: 'Leiden clusters per call query', status: 'partial' },
    },
  },
  {
    id: 'memory',
    dimension: 'Memory & Drift Detection',
    description: 'Persistence across edits and sessions',
    prep: {
      primary: 'File-linked SQLite + [STALE]',
      note: 'Auto-flags notes when commits touch files',
      status: 'full',
    },
    competitors: {
      'claude-code': { primary: 'Auto Memory (MEMORY.md)', note: 'Helpful notes, not linked to file hashes', status: 'partial' },
      cursor: { primary: 'Workspace rules only', note: 'Static rules; no auto drift check', status: 'partial' },
      augment: { primary: 'Incremental repo sync', note: 'Index updates without observation store', status: 'partial' },
      greptile: { primary: 'PR & team learnings', note: 'Captures review preferences per repo', status: 'partial' },
      serena: { primary: 'Manual project memory', note: 'Markdown memories saved by agent', status: 'partial' },
      gitnexus: { primary: 'Manual re-index only', note: 'No cross-session observation drift', status: 'none' },
    },
  },
  {
    id: 'privacy',
    dimension: 'Index Location & Privacy',
    description: 'Where code, vectors, and calls run',
    prep: {
      primary: '100% local SQLite + ONNX',
      note: 'Pairs with local Ollama or direct BYOK',
      status: 'full',
    },
    competitors: {
      'claude-code': { primary: 'Local files; cloud prompts', note: 'Prompts go directly to Anthropic/provider', status: 'partial' },
      cursor: { primary: 'Zero source retention', note: 'Embeddings hosted on remote Turbopuffer', status: 'partial' },
      augment: { primary: 'Local CLI or hosted cloud', note: 'Remote index used for cloud features', status: 'partial' },
      greptile: { primary: 'Cloud SaaS default', note: 'Self-hosting restricted to Enterprise', status: 'partial' },
      serena: { primary: 'Local MCP server', note: 'Prompts follow connected client model', status: 'full' },
      gitnexus: { primary: 'Zero-server local DB', note: 'Node CLI or in-browser WASM mode', status: 'full' },
    },
  },
  {
    id: 'mcp',
    dimension: 'Editor Portability (MCP)',
    description: 'Reusing one index across tools',
    prep: {
      primary: 'Shared local MCP daemon',
      note: 'Claude Code, Codex, Cursor, Copilot, Zed',
      status: 'full',
    },
    competitors: {
      'claude-code': { primary: 'MCP client', note: 'Pairs directly with SourcePrep', status: 'partial' },
      cursor: { primary: 'IDE-locked index', note: 'Pairs with SourcePrep over MCP', status: 'partial' },
      augment: { primary: 'Context Engine MCP', note: 'Connects via auggie --mcp CLI', status: 'full' },
      greptile: { primary: 'Knowledge Base MCP', note: 'Secondary to GitHub/GitLab PR bot', status: 'partial' },
      serena: { primary: 'MCP server', note: 'Works across standard MCP clients', status: 'full' },
      gitnexus: { primary: 'MCP server + CLI', note: '19 MCP tools across local clients', status: 'full' },
    },
  },
  {
    id: 'inspectability',
    dimension: 'Inspectability & Scope',
    description: 'Steering what the model receives',
    prep: {
      primary: 'Local desktop dashboard',
      note: 'Folder tree scope, path weights & freshness',
      status: 'full',
    },
    competitors: {
      'claude-code': { primary: 'Terminal output + ignore file', note: 'Steered via .claudeignore and CLAUDE.md', status: 'partial' },
      cursor: { primary: '.cursorignore + status badge', note: 'Minimal visibility into retrieved chunks', status: 'partial' },
      augment: { primary: '.augmentignore + CLI settings', note: 'Web dashboard on team plans', status: 'partial' },
      greptile: { primary: 'PR comments + analytics UI', note: 'Focused on PR review metrics', status: 'partial' },
      serena: { primary: 'Terminal tool logs only', note: 'No visual scope or context inspector', status: 'none' },
      gitnexus: { primary: 'CLI + browser graph UI', note: 'Interactive graph explorer without path weights', status: 'partial' },
    },
  },
];

const tradeOffNotes: TradeOffNote[] = [
  {
    name: 'Claude Code & Cursor',
    summary:
      'Built-in grep reads and Merkle-synced AST vector search require zero separate daemon and handle everyday single-repo work cleanly. Attach SourcePrep over MCP when a codebase outgrows iterative grep turns or you want shared call-graph memory across both tools.',
  },
  {
    name: 'Serena (oraios/serena)',
    summary:
      'MIT-licensed MCP toolkit backed by live Language Server Protocol backends across 40+ languages. When a project already has working language servers, Serena gives stronger live type resolution and direct symbol editing than static Tree-sitter parsing.',
  },
  {
    name: 'GitNexus',
    summary:
      'Zero-server local Tree-sitter and LadybugDB engine with precomputed Leiden flow clusters and a browser WASM explorer. Well engineered for personal repositories; its PolyForm Noncommercial license requires a separate agreement for commercial teams.',
  },
  {
    name: 'Greptile',
    summary:
      'Built primarily as a pull-request reviewer for GitHub and GitLab with credit-based team analytics and multi-hop diff tracing, plus Knowledge Base MCP access. Choose Greptile for automated PR gatekeeping; choose SourcePrep for local daily editing context.',
  },
  {
    name: 'Augment Code & Sourcegraph',
    summary:
      'Augment Context Engine MCP handles managed cross-repo semantic retrieval across wikis and external docs under pooled team billing, while Sourcegraph Deep Search serves large enterprises indexing thousands of repositories.',
  },
  {
    name: 'SourcePrep',
    summary:
      'Designed as an Apache-2.0 local context companion: deterministic Rust + Tree-sitter call graphs, structural LOD token budgets, file-linked [STALE] memory, and a visual dashboard working together with local Ollama or your own cloud API keys.',
  },
];

function StatusIcon({ status, className = '' }: { status: Status; className?: string }) {
  if (status === 'full') {
    return <Check aria-hidden="true" className={`w-3.5 h-3.5 text-primary shrink-0 ${className}`} />;
  }
  if (status === 'partial') {
    return <Minus aria-hidden="true" className={`w-3.5 h-3.5 text-warning shrink-0 ${className}`} />;
  }
  return <X aria-hidden="true" className={`w-3.5 h-3.5 text-text-muted/70 shrink-0 ${className}`} />;
}

export function CompetitorMatrix({
  className = '',
  mobileVariant = 'detailed',
  mobileAction,
}: CompetitorMatrixProps) {
  const captionId = useId();

  return (
    <div className={`w-full ${className}`}>
      {/* Desktop Semantic Broadsheet Table */}
      <div
        tabIndex={0}
        role="region"
        aria-labelledby={captionId}
        className="hidden lg:block overflow-x-auto border-y border-border focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
      >
        <table className="w-full min-w-[980px] border-separate border-spacing-0 text-left text-xs">
          <caption id={captionId} className="sr-only">
            Comparison of SourcePrep against Claude Code, Cursor, Augment Code, Greptile, Serena, and GitNexus across eight codebase context dimensions.
          </caption>
          <thead className="sticky top-0 z-20 bg-background">
            <tr>
              <th
                scope="col"
                className="sticky left-0 z-30 w-[165px] min-w-[160px] bg-background border-b border-r border-border py-4 pr-3 align-bottom"
              >
                <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                  Dimension
                </span>
              </th>
              <th
                scope="col"
                className="w-[190px] min-w-[180px] bg-primary/[0.04] border-b border-x border-primary/25 p-3 align-bottom"
              >
                <div className="font-heading text-base font-medium text-text">SourcePrep</div>
                <div className="font-mono text-[10px] uppercase tracking-wider text-primary mt-0.5">
                  Local MCP Companion
                </div>
              </th>
              {competitors.map((comp) => (
                <th
                  key={comp.id}
                  scope="col"
                  className="min-w-[130px] bg-background border-b border-r border-border/60 last:border-r-0 p-3 align-bottom"
                >
                  <div className="font-heading text-sm font-medium text-text whitespace-nowrap">
                    {comp.name}
                  </div>
                  <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted mt-0.5 whitespace-nowrap">
                    {comp.category}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="group">
                <th
                  scope="row"
                  className="sticky left-0 z-10 bg-background border-b border-r border-border py-4 pr-3 align-top font-normal"
                >
                  <div className="font-sans text-sm font-medium text-text">{row.dimension}</div>
                  <div className="font-sans text-xs text-text-muted mt-1 leading-snug">
                    {row.description}
                  </div>
                </th>

                <td className="bg-primary/[0.04] border-b border-x border-primary/25 p-3 align-top">
                  <div className="flex items-start gap-2">
                    <StatusIcon status={row.prep.status} className="mt-0.5" />
                    <div className="min-w-0">
                      <div className="font-sans text-xs font-semibold text-text leading-snug">
                        {row.prep.primary}
                      </div>
                      {row.prep.note && (
                        <div className="font-sans text-[11px] text-text-muted mt-1 leading-snug">
                          {row.prep.note}
                        </div>
                      )}
                    </div>
                  </div>
                </td>

                {competitors.map((comp) => {
                  const cell = row.competitors[comp.id];
                  return (
                    <td
                      key={comp.id}
                      className="bg-background border-b border-r border-border/60 last:border-r-0 p-3 align-top"
                    >
                      <div className="flex items-start gap-2">
                        <StatusIcon status={cell.status} className="mt-0.5" />
                        <div className="min-w-0">
                          <div className="font-sans text-xs font-medium text-text leading-snug">
                            {cell.primary}
                          </div>
                          {cell.note && (
                            <div className="font-sans text-[11px] text-text-muted mt-1 leading-snug">
                              {cell.note}
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Mobile Detailed View (Open Broadsheet Hairline Divisions, Zero Cards) */}
      {mobileVariant === 'detailed' && (
        <div className="lg:hidden divide-y divide-border border-y border-border">
          {rows.map((row) => (
            <section key={row.id} className="py-7 space-y-4">
              <div>
                <h2 className="font-heading text-xl font-medium text-text">{row.dimension}</h2>
                <p className="font-sans text-xs text-text-muted mt-1">{row.description}</p>
              </div>

              <div className="border-l-2 border-primary pl-4 py-1">
                <div className="flex items-start gap-2">
                  <StatusIcon status={row.prep.status} className="mt-0.5" />
                  <div>
                    <div className="font-mono text-[10px] uppercase tracking-wider text-primary font-semibold">
                      SourcePrep
                    </div>
                    <div className="font-sans text-sm font-semibold text-text mt-0.5">
                      {row.prep.primary}
                    </div>
                    {row.prep.note && (
                      <div className="font-sans text-xs text-text-muted mt-1 leading-relaxed">
                        {row.prep.note}
                      </div>
                    )}
                  </div>
                </div>
              </div>

              <dl className="divide-y divide-border/40 border-t border-border/40">
                {competitors.map((comp) => {
                  const cell = row.competitors[comp.id];
                  return (
                    <div key={comp.id} className="py-3 flex items-start justify-between gap-4">
                      <dt className="font-sans text-xs font-medium text-text shrink-0 pt-0.5">
                        {comp.name}
                      </dt>
                      <dd className="flex items-start gap-2 text-right justify-end min-w-0">
                        <div className="min-w-0">
                          <div className="font-sans text-xs text-text leading-snug">
                            {cell.primary}
                          </div>
                          {cell.note && (
                            <div className="font-sans text-[11px] text-text-muted mt-0.5 leading-snug">
                              {cell.note}
                            </div>
                          )}
                        </div>
                        <StatusIcon status={cell.status} className="mt-0.5" />
                      </dd>
                    </div>
                  );
                })}
              </dl>
            </section>
          ))}
        </div>
      )}

      {/* Mobile Simplified Table */}
      {mobileVariant === 'simplified' && (
        <div className="lg:hidden">
          <div
            tabIndex={0}
            role="region"
            aria-label="Simplified tool comparison"
            className="w-full overflow-x-auto border-y border-border"
          >
            <table className="w-full min-w-[680px] border-separate border-spacing-0 text-left text-xs">
              <thead>
                <tr>
                  <th
                    scope="col"
                    className="sticky left-0 z-10 bg-background w-[150px] p-3 border-b border-r border-border font-mono text-[10px] uppercase tracking-wider text-text-muted"
                  >
                    Dimension
                  </th>
                  <th
                    scope="col"
                    className="bg-primary/[0.04] p-3 border-b border-x border-primary/25 font-mono text-[10px] uppercase tracking-wider text-primary whitespace-nowrap"
                  >
                    SourcePrep
                  </th>
                  {competitors.map((comp) => (
                    <th
                      key={comp.id}
                      scope="col"
                      className="bg-background p-3 border-b border-r border-border/50 last:border-r-0 font-mono text-[10px] uppercase tracking-wider text-text-muted whitespace-nowrap"
                    >
                      {comp.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <th
                      scope="row"
                      className="sticky left-0 z-10 bg-background p-3 border-b border-r border-border font-sans font-medium text-text align-top"
                    >
                      {row.dimension}
                    </th>
                    <td className="bg-primary/[0.04] p-3 border-b border-x border-primary/25 align-top">
                      <div className="flex items-start gap-1.5">
                        <StatusIcon status={row.prep.status} className="mt-0.5" />
                        <span className="text-text font-medium">{row.prep.primary}</span>
                      </div>
                    </td>
                    {competitors.map((comp) => {
                      const cell = row.competitors[comp.id];
                      return (
                        <td
                          key={comp.id}
                          className="bg-background p-3 border-b border-r border-border/50 last:border-r-0 align-top"
                        >
                          <div className="flex items-start gap-1.5">
                            <StatusIcon status={cell.status} className="mt-0.5" />
                            <span className="text-text-muted">{cell.primary}</span>
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {mobileAction && <div className="mt-6 text-center">{mobileAction}</div>}
        </div>
      )}

      {/* Honest Editorial Trade-Offs (Open Two-Column Hairline Layout, Zero Cards) */}
      <div className="mt-16 pt-12 border-t border-border">
        <div className="grid grid-cols-12 gap-x-8 lg:gap-x-12 gap-y-8 items-start mb-10">
          <div className="col-span-12 md:col-span-3">
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary">
              TRADE-OFFS
            </span>
          </div>
          <div className="col-span-12 md:col-span-9">
            <h2 className="font-heading text-2xl sm:text-3xl font-medium text-text tracking-tight mb-2">
              Where each tool wins
            </h2>
            <p className="font-sans text-sm text-text-muted leading-relaxed max-w-2xl">
              Different teams optimize for live type resolution, automated pull-request review, or
              portable local context. Pick the architecture that matches how you work.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 border-t border-border">
          {tradeOffNotes.map((item, idx) => (
            <div
              key={item.name}
              className={`py-7 border-b border-border/60 ${
                idx % 2 === 1 ? 'md:border-l md:border-border/60 md:pl-8' : 'md:pr-8'
              }`}
            >
              <h3 className="font-heading text-lg font-medium text-text mb-2">{item.name}</h3>
              <p className="font-sans text-sm text-text-muted leading-relaxed">{item.summary}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
