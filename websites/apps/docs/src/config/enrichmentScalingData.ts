/**
 * Typed data for the Background Enrichment Model Window Scaling interactive ledger
 * rendered on /how-it-works/graph-enrichment#context-scaling.
 *
 * Scope rules:
 *   - Uses archetype examples grounded by file count, LOC, and token budgets
 *     (`input_budget = 0.85 * window`).
 *   - Dec 2026 benchmarked model IDs match live /contextmax telemetry.
 */

export type ExampleCodebaseSlug =
  | 'desktop-utility'
  | 'fullstack-web'
  | 'multi-service'
  | 'massive-monorepo';

export interface WindowPassProfile {
  models: string;
  windowNote: string;
  passes: number;
  windowFillPct: number;
  visibilityLabel: string;
  callNote: string;
}

export interface EnrichmentRepoProfile {
  id: ExampleCodebaseSlug;
  archetype: string;
  humanScale: string;
  corpusTokens: string;
  basis: 'measured' | 'estimated';
  basisLabel: string;
  oneMillion: WindowPassProfile;
  fourMillion: WindowPassProfile;
  fastAndCode: string;
  swarmMode: string;
  swarmDetail: string;
}

export const ENRICHMENT_SCALING_META = {
  kicker: 'CONTEXT SCALING & SWARM',
  heading: 'Background enrichment scales with your model window',
  lead: 'Connect local Ollama or cloud BYOK models. Larger context windows map more of your repository per pass, while Swarm runs parallel enrichment workers across large codebases.',
  modelStackTitle: 'BENCHMARKED EXAMPLES (BYOK / OLLAMA)',
  modelStack: [
    { slot: 'Fast catalogue (1M)', models: 'GLM-5.3-Flash · DeepSeek-V4.1-Flash' },
    { slot: 'Code / edges (262K)', models: 'Kimi-K2.7-Code' },
    { slot: 'Deep 1M tier', models: 'DeepSeek-V4-Pro · GLM-5.3' },
    { slot: 'Deep 4M tier', models: 'SubQ Savant 1.4' },
  ],
  modelStackNote:
    'Works with local Ollama / LM Studio (Gemma 3, Qwen3-Coder) or cloud BYOK (Ollama Cloud, Claude 4.6, GPT-5 / 4.1, Gemini 3, SubQ Savant). Examples above show how window size changes pass count.',
  footerPayoff:
    'Runs once in the background (with incremental file-watcher updates) so daily coding queries stay under ~12K tokens.',
};

export const ENRICHMENT_REPO_PROFILES: EnrichmentRepoProfile[] = [
  {
    id: 'desktop-utility',
    archetype: 'Desktop utility',
    humanScale: '24 files · ~5K LOC',
    corpusTokens: '~88K tokens',
    basis: 'measured',
    basisLabel: 'Measured',
    oneMillion: {
      models: 'DeepSeek-V4-Pro · GLM-5.3',
      windowNote: '1M window (~890K usable/pass)',
      passes: 1,
      windowFillPct: 10,
      visibilityLabel: '1 pass · 100% repo visibility',
      callNote: 'Whole codebase fits with wide headroom',
    },
    fourMillion: {
      models: 'SubQ Savant 1.4',
      windowNote: '4M window (~3.56M usable/pass)',
      passes: 1,
      windowFillPct: 4,
      visibilityLabel: '1 pass · 100% repo visibility',
      callNote: 'Single-window comprehension; larger 64K output cap packs more items per batch',
    },
    fastAndCode:
      'Kimi-K2.7-Code (262K) resolves inferred edges in 1 pass; GLM-5.3-Flash / DeepSeek-V4.1-Flash (1M) catalogues files.',
    swarmMode: 'Single-window + light output batching',
    swarmDetail:
      'Every tier sees the full repo at once. Parallel batches extract file rationales and design concepts without cross-chunk stitching.',
  },
  {
    id: 'fullstack-web',
    archetype: 'Full-stack web app',
    humanScale: '99 files · ~55K LOC',
    corpusTokens: '~660K tokens',
    basis: 'measured',
    basisLabel: 'Measured',
    oneMillion: {
      models: 'DeepSeek-V4-Pro · GLM-5.3',
      windowNote: '1M window (~890K usable/pass)',
      passes: 1,
      windowFillPct: 74,
      visibilityLabel: '1 pass · 100% repo visibility',
      callNote: 'Measured: 7 enrichment batches · 24 concept calls (16K output cap)',
    },
    fourMillion: {
      models: 'SubQ Savant 1.4',
      windowNote: '4M window (~3.56M usable/pass)',
      passes: 1,
      windowFillPct: 19,
      visibilityLabel: '1 pass · 100% repo visibility',
      callNote: 'Measured: 5 enrichment batches · 5 concept calls · high prefix-cache reuse',
    },
    fastAndCode:
      'Measured: 1 edge pass (84K tok on Kimi-K2.7-Code) + parallel fast file catalogue (GLM-5.3-Flash).',
    swarmMode: 'Cached-prefix parallel writers',
    swarmDetail:
      'The repo fits in one input window, while per-call output caps (16K–64K) limit how many files one reply can describe. Parallel workers reuse the cached repo prefix to write rationales and cluster modules.',
  },
  {
    id: 'multi-service',
    archetype: 'Multi-service product',
    humanScale: '~900 files · ~220K LOC',
    corpusTokens: '~3.0M tokens',
    basis: 'estimated',
    basisLabel: 'Estimated · budget formula',
    oneMillion: {
      models: 'DeepSeek-V4-Pro · GLM-5.3',
      windowNote: '1M window (~890K usable/pass)',
      passes: 4,
      windowFillPct: 100,
      visibilityLabel: '4 passes · ~25% repo/pass',
      callNote: 'Estimated: 4 input passes (~750K each); Swarm stitches cross-pass dependencies',
    },
    fourMillion: {
      models: 'SubQ Savant 1.4',
      windowNote: '4M window (~3.56M usable/pass)',
      passes: 1,
      windowFillPct: 84,
      visibilityLabel: '1 pass · 100% global visibility',
      callNote:
        'Estimated: zero input chunking; parallel workers fan out over cached 3M prefix for output depth',
    },
    fastAndCode:
      'GLM-5.3-Flash / DeepSeek-V4.1-Flash (1M) + Kimi-K2.7-Code (262K) run batched file catalogue and edge inference first.',
    swarmMode: '4-pass chunk merge (1M) vs. 1-pass writer fan-out (4M)',
    swarmDetail:
      'A 4M window reads ~900 files in one pass without chunking, while parallel Swarm workers split the output write load to synthesize the repository map, concepts, and audit metadata.',
  },
  {
    id: 'massive-monorepo',
    archetype: 'Massive monorepo',
    humanScale: '2,400+ files · ~650K LOC',
    corpusTokens: '~7.9M tokens',
    basis: 'estimated',
    basisLabel: 'Estimated · budget formula',
    oneMillion: {
      models: 'DeepSeek-V4-Pro · GLM-5.3',
      windowNote: '1M window (~890K usable/pass)',
      passes: 9,
      windowFillPct: 100,
      visibilityLabel: '9 passes · ~11% repo/pass',
      callNote: 'Estimated: 9 cluster-scoped passes (~880K each)',
    },
    fourMillion: {
      models: 'SubQ Savant 1.4',
      windowNote: '4M window (~3.56M usable/pass)',
      passes: 3,
      windowFillPct: 100,
      visibilityLabel: '3 domain passes · ~33% repo/pass',
      callNote: 'Estimated: 3 domain passes (~2.6M each) — outgrows any single 4M window',
    },
    fastAndCode:
      'Parallel fast catalogue across 2,400+ files and structural graph edges runs before deep synthesis.',
    swarmMode: 'Graph-partitioned Swarm + Coordinator synthesis',
    swarmDetail:
      'Past 4M tokens, no single call holds the whole codebase. Swarm partitions by code-graph cluster across parallel workers, then a Coordinator (GLM-5.3 or frontier BYOK model) merges one unified local index.',
  },
];
