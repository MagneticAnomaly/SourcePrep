/**
 * Typed data for the two marketing broadsheet context visualizations:
 *   1. QueryContextLedger (Chapter 1 — query-time codebase context vs. whole-file reads)
 *   2. EnrichmentScalingLedger (Chapter 3 — 1M vs. 4M enrichment passes + Swarm scaling)
 *
 * Scope rules:
 *   - Never use real repository names; use descriptive archetype examples grounded by file count and LOC.
 *   - EnrichmentScalingLedger is the ONLY surface on the marketing site that cites specific
 *     model identifiers (GLM-5.3, GLM-5.3-Flash, DeepSeek-V4-Pro, DeepSeek-V4.1-Flash,
 *     Kimi-K2.7-Code, SubQ Savant 1.4).
 *   - Rows marked `basis: 'estimated'` are derived from SourcePrep's prompt budget formula
 *     (`input_budget = 0.85 * window`) and can be swapped to `measured` as larger captures land.
 */

export type ExampleCodebaseSlug =
  | 'desktop-utility'
  | 'fullstack-web'
  | 'multi-service'
  | 'massive-monorepo';

export interface QueryContextRow {
  id: 'desktop-utility' | 'fullstack-web' | 'massive-monorepo';
  archetype: string;
  humanScale: string;
  repoTokens: string;
  naiveTokens: number;
  naiveLabel: string;
  naiveDetail: string;
  prepDirectTokens: number;
  prepSignatureTokens: number;
  prepTotalLabel: string;
  prepDetail: string;
  compressionLabel: string;
}

export const QUERY_CONTEXT_SCALE_MAX = 215_000;

export const QUERY_CONTEXT_META = {
  kicker: 'EXPECTED CONTEXT',
  description:
    'Codebase tokens pulled into a cross-file prompt as repositories grow — isolating only what SourcePrep compresses.',
  legend: {
    naive: 'Whole-file reads & grep',
    direct: 'Direct hits + Atlas map',
    signatures: 'Caller & neighbor signatures (LOD)',
  },
  footnote:
    'Measured on local indexes and client-tier MCP budgets (5K–12.5K tokens); host system prompts excluded.',
};

export const QUERY_CONTEXT_ROWS: QueryContextRow[] = [
  {
    id: 'desktop-utility',
    archetype: 'Desktop utility',
    humanScale: '24 files · ~5K LOC',
    repoTokens: '~88K repo tok',
    naiveTokens: 38_000,
    naiveLabel: '~38K tok',
    naiveDetail: '5 full files + docs',
    prepDirectTokens: 1_900,
    prepSignatureTokens: 1_500,
    prepTotalLabel: '~3.4K tok',
    prepDetail: '~1K map · 1 full file · 4 caller signatures',
    compressionLabel: '~11× less',
  },
  {
    id: 'fullstack-web',
    archetype: 'Full-stack web app',
    humanScale: '99 files · ~55K LOC',
    repoTokens: '~660K repo tok',
    naiveTokens: 115_000,
    naiveLabel: '~115K tok',
    naiveDetail: '11 files via grep fan-out',
    prepDirectTokens: 3_600,
    prepSignatureTokens: 3_200,
    prepTotalLabel: '~6.8K tok',
    prepDetail: '~1K map · 2 full files · 7 neighbor signatures',
    compressionLabel: '~17× less',
  },
  {
    id: 'massive-monorepo',
    archetype: 'Massive monorepo',
    humanScale: '2,400+ files · ~650K LOC',
    repoTokens: '~7.9M repo tok',
    naiveTokens: 210_000,
    naiveLabel: '~210K+ tok',
    naiveDetail: '20+ hub files & grep dumps',
    prepDirectTokens: 5_200,
    prepSignatureTokens: 5_300,
    prepTotalLabel: '~10.5K tok',
    prepDetail: '~1K map · 3 full files · 12+ symbol skeletons',
    compressionLabel: '~20× less',
  },
];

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
  heading: 'Large context LMs run a dedicated pipeline to prepare for embeddings',
  lead: 'Enrichment prompts scale to the model window you connect — cutting blind chunking on 1M–4M models while Swarm parallelizes output limits and massive monorepos.',
  modelStackTitle: 'BENCHMARKED & SUPPORTED SLOTS',
  modelStack: [
    { slot: 'Fast catalogue (1M)', models: 'GLM-5.3-Flash · DeepSeek-V4.1-Flash' },
    { slot: 'Code / edges (262K)', models: 'Kimi-K2.7-Code' },
    { slot: 'Deep 1M tier', models: 'DeepSeek-V4-Pro · GLM-5.3' },
    { slot: 'Deep 4M tier', models: 'SubQ Savant 1.4' },
  ],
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
      callNote: 'Measured: 5 enrichment batches · 5 concept calls · 80% prefix-cache reuse',
    },
    fastAndCode:
      'Measured: 1 edge pass (84K tok on Kimi-K2.7-Code) + 39 fast catalogue batches (GLM-5.3-Flash).',
    swarmMode: 'Cached-prefix parallel writers',
    swarmDetail:
      'Input fits in one window, while output caps (16K–64K/call) bound how many files one reply can describe. Workers share the cached repo prefix and GLM-5.3-Flash coordinates module clustering.',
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
      'Shows why both matter: a 4M window eliminates blind input chunking across ~900 files, while Swarm parallelizes the ~64:1 read-to-write bottleneck and synthesizes Atlas, Concepts, and Audit.',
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
      'Parallel fast catalogue across 2,400+ files and 66K+ structural graph edges before deep synthesis.',
    swarmMode: 'Graph-partitioned Swarm + Coordinator synthesis',
    swarmDetail:
      'Once a monorepo exceeds 4M tokens, no single call holds the codebase. Swarm partitions by code-graph cluster across parallel workers, and a Coordinator (GLM-5.3 or frontier model) merges one unified local index.',
  },
];
