/**
 * Typed data for the Chapter 1 marketing broadsheet context visualization:
 *   QueryContextLedger (query-time codebase context vs. whole-file reads)
 *
 * Scope rules:
 *   - Never use real repository names; use descriptive archetype examples grounded by file count and LOC.
 *
 * Note: The interactive EnrichmentScalingLedger moved to docs
 * (`websites/apps/docs/src/config/enrichmentScalingData.ts`).
 */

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
    direct: 'Direct hits + repo map',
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
