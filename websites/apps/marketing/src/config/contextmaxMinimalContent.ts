import { GITHUB_REPO_URL } from '@/lib/links';
import { DOCS_URL } from './broadsheetContent';
import rawShowcaseData from './contextmaxData.json';
import type { ExhibitRailCopy, MinimalChapter, RefLinkItem } from './minimalContent';

/**
 * Copy for the short review copy of the SubQ Savant showcase, at
 * `/contextmax/minimal`.
 *
 * The full page at `/contextmax` reports the four builds in detail. This one
 * keeps four things a competition judge has to find quickly: the whole
 * codebase went into one 4M request, agents query the result over MCP, how the
 * build is run against SubQ's limits, and how to run it yourself. Detail is a
 * link away: a docs page, the README, or the full page.
 *
 * Every figure is read from `contextmaxData.json`, the file
 * `tools/p155_contextmax_export.py` writes, so a re-export updates both pages.
 * The two exceptions are the `llm_client.py` line counts, which the full page
 * also writes out by hand.
 *
 * Lines that are the same as the full page's are repeated here on purpose, so
 * the two can be edited apart during review. The headline is the exception:
 * it is frozen (see `hero.headline`).
 *
 * Import this module from the route (a server component) and pass the result
 * down as a prop. A client component that imports it would put the whole data
 * file in the browser bundle for the sake of about twenty figures.
 */

/** The fields of `contextmaxData.json` this page reads. */
interface WindowRun {
  key: string;
  label: string;
  audit_request_tokens: number;
  audit_window_share_pct: number | null;
  audit_mode: string;
  audit_files_included: number | null;
  audit_files_indexed: number | null;
  audit_source_chars: number | null;
  audit_max_chars_per_file: number | null;
  gaps_listed: number;
  file_lengths_correct: number | null;
}

interface ShowcaseData {
  meta: {
    model_id: string;
    rate_limits: { concurrent_requests: number; input_tpm: number };
  };
  flagship: {
    subq_run: {
      wall_minutes: number;
      files_indexed: number;
      subq_totals: {
        calls: number;
        prompt_tokens: number;
        cache_hit_pct: number;
        largest_request_tokens: number;
        requests_over_1m: number;
      };
      stages: Array<{ stage: string; is_subq: boolean; prompt_tokens: number }>;
    };
    window_runs: WindowRun[];
  };
  artifacts: {
    atlas: { module_count: number };
    active_concept_count: number;
    audit: { total_finding_count: number };
  };
}

const data = rawShowcaseData as unknown as ShowcaseData;

const int = new Intl.NumberFormat('en-US');

/** 3224974 -> "3.22M", 740035 -> "740.0K". Same rounding as the full page. */
function tokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return int.format(n);
}

/** 5000000 -> "5M", 12087122 -> "12.1M". */
function millions(n: number): string {
  const m = n / 1_000_000;
  return `${Number.isInteger(m) ? m : m.toFixed(1)}M`;
}

/**
 * A page that states these builds' figures cannot render without them, so a
 * data file that lacks one stops the build with the reason.
 */
function need<T>(value: T | null | undefined, what: string): T {
  if (value === null || value === undefined) {
    throw new Error(
      `contextmaxData.json has no ${what}. Re-run tools/p155_contextmax_export.py with all four captures.`,
    );
  }
  return value;
}

function run(key: string): WindowRun {
  return need(
    data.flagship.window_runs.find((r) => r.key === key),
    `"${key}" entry in flagship.window_runs`,
  );
}

const whole = run('4m_whole');
const capped1m = run('1m');
const capped256k = run('256k');

const flagship = data.flagship.subq_run;
const savant = flagship.subq_totals;
const limits = data.meta.rate_limits;

const filesIndexed = need(whole.audit_files_indexed, 'audit_files_indexed for the 4M build');
const filesWhole = need(whole.audit_files_included, 'audit_files_included for the 4M build');
const files1m = need(capped1m.audit_files_included, 'audit_files_included for the 1M build');
const files256k = need(capped256k.audit_files_included, 'audit_files_included for the 256K build');
const cutAt = need(capped1m.audit_max_chars_per_file, 'audit_max_chars_per_file for the 1M build');
const sourceChars = need(whole.audit_source_chars, 'audit_source_chars for the 4M build');
const lengthsRight = need(whole.file_lengths_correct, 'file_lengths_correct for the 4M build');
const wholeShare = need(whole.audit_window_share_pct, 'audit_window_share_pct for the 4M build');

/** Stages in which Savant did the reasoning, counted once each. */
const savantStages = new Set(
  flagship.stages.filter((s) => s.is_subq && s.prompt_tokens > 0).map((s) => s.stage),
).size;

const minutes = Math.round(flagship.wall_minutes);
const model = data.meta.model_id;

/** One build's audit request, as a bar in the window chart. */
export interface WindowBar {
  key: string;
  label: string;
  files: string;
  tokens: string;
  /** Share of the indexed files that the request held, 0–100. */
  filesPct: number;
  whole: boolean;
}

function bar(r: WindowRun): WindowBar {
  const included = need(r.audit_files_included, `audit_files_included for "${r.key}"`);
  const isWhole = r.audit_mode === 'whole';
  return {
    key: r.key,
    label: r.label,
    files: `${int.format(included)} of ${int.format(filesIndexed)} files, ${
      isWhole ? 'whole' : 'long files cut'
    }`,
    tokens: `${int.format(r.audit_request_tokens)} tokens`,
    filesPct: (included / filesIndexed) * 100,
    whole: isWhole,
  };
}

const fullPage = '/contextmax';

export const contextmaxMinimalContent = {
  hero: {
    backLabel: 'SourcePrep',
    tag: 'SUBQ CONTEXTMAXXING · #BUILTWITHSAVANT',
    // The showcase headline, which is frozen: the project owner chose it and it
    // changes only when they ask. The same sentence is on the full page, the
    // static page and the share card, and tests/test_contextmax_headline.py
    // fails when any of them differs.
    headline:
      'With SubQ Savant, SourcePrep reads your codebase in 4M context and builds a compact epistemic framework for agents.',
    lead: {
      beforeModel:
        'SourcePrep is an open-source MCP server that maps how your files, symbols, and call chains connect. One build sends your repository through ',
      model,
      afterModel:
        ' at 4M context and stores an architecture map, design rules, and audit findings on your machine. Claude Code, Cursor, and Codex query that index without re-sending your source code on every turn.',
    },
    primaryCta: { label: 'See the 4M build', href: '#whole-codebase' },
    secondaryCta: { label: 'View source on GitHub', href: GITHUB_REPO_URL, newTab: true },
    worksWithLabel: 'Works with',
    clients: [
      { name: 'Claude Code', src: '/logos/claude.svg', width: 18, height: 18 },
      { name: 'Cursor', src: '/logos/cursor.svg', width: 16, height: 18 },
      { name: 'VS Code', src: '/logos/vscode.svg', width: 18, height: 18 },
      { name: 'Windsurf', src: '/logos/windsurf.svg', width: 18, height: 18 },
      { name: 'Gemini CLI', src: '/logos/gemini.svg', width: 18, height: 18 },
    ],
    ledger: {
      title: 'Measured on SourcePrep’s Own Code',
      caption: `${int.format(flagship.files_indexed)} files · 15-stage build · ${minutes} min`,
      rows: [
        {
          label: 'Largest Savant prompt',
          value: `${int.format(savant.largest_request_tokens)} tok`,
        },
        {
          label: 'Source files in that prompt',
          value: `${int.format(filesWhole)} of ${int.format(filesIndexed)}, whole`,
        },
        {
          label: 'Requests over 1M',
          value: `${int.format(savant.requests_over_1m)} of ${int.format(savant.calls)} (all audit)`,
        },
        {
          label: 'Total Savant input',
          value: `${tokens(savant.prompt_tokens)} tok (${savant.cache_hit_pct}% cached)`,
        },
      ],
    },
  },

  // 01 — use of the window: the audit request at 4M, at 1M and at 256K.
  wholeCodebase: {
    id: 'whole-codebase',
    number: '01',
    kicker: 'WHOLE-CODEBASE READ',
    headline: 'Only the 4M window fit the whole codebase in one request.',
    lead: `SourcePrep sizes each prompt from the model’s window. At 4M the audit read all ${int.format(
      filesWhole,
    )} indexed files whole, in one ${tokens(whole.audit_request_tokens)}-token prompt. Capped at 1M it read ${int.format(
      files1m,
    )} files, and at 256K it read ${int.format(files256k)}, with files over ${int.format(
      cutAt,
    )} characters cut.`,
    links: [
      {
        label: 'How the build scales with the window',
        href: `${DOCS_URL}/how-it-works/graph-enrichment#context-scaling`,
      },
      { label: 'Codebase Audit docs', href: `${DOCS_URL}/guides/codebase-audit` },
      { label: 'Long-Context research', href: '/research#retrieval' },
    ],
    callout: {
      label: 'SOURCE IN ONE PROMPT',
      value: millions(sourceChars),
      mobileValue: `${millions(sourceChars)} chars`,
      note: `characters across ${int.format(filesWhole)} uncut files, ${wholeShare}% of the window`,
    },
  } as MinimalChapter,

  windowChart: {
    filesHeading: 'Files in the audit request',
    sizeHeading: 'Request size',
    bars: [bar(whole), bar(capped1m), bar(capped256k)],
    rail: {
      kicker: 'SAME SNAPSHOT, THREE WINDOWS',
      note: `A report built from cut files gives the cut’s line count as the file’s length. Our first 4M build cut long files and gave llm_client.py 788 lines, and the file has 2,685. The whole-codebase build states a large file’s length ${lengthsRight} times and gets all ${lengthsRight} right.`,
      links: [
        { label: 'All four builds', href: `${fullPage}#4m-build` },
        {
          label: 'Table in the README',
          href: `${GITHUB_REPO_URL}#measured-on-sourcepreps-own-code`,
          newTab: true,
        },
      ],
    } as ExhibitRailCopy,
    limits: `Each build ran once, and Savant answered in all of them, so the capped builds show what SourcePrep sends at those sizes. The number of gaps each audit report lists does not follow the window. It is ${whole.gaps_listed} at 4M, ${capped1m.gaps_listed} at 1M, and ${capped256k.gaps_listed} at 256K.`,
  },

  // 02 — usefulness: what the build leaves behind and how an agent reads it.
  mcp: {
    id: 'mcp',
    number: '02',
    kicker: 'LOCAL INDEX OVER MCP',
    headline: 'Your AI queries SourcePrep automatically over MCP.',
    lead: 'The build stores an architecture map, design rules, and audit findings on your machine. When you ask your agent to trace a bug or plan a refactor, it asks SourcePrep which files connect and what a change would break. Each answer is read from the local index, with zero Savant calls at query time.',
    links: [
      { label: 'MCP tools reference', href: `${DOCS_URL}/mcp#tools-reference` },
      { label: 'Connect your editor', href: `${DOCS_URL}/mcp/ides` },
      { label: 'Context Assembly docs', href: `${DOCS_URL}/how-it-works/context` },
    ],
    callout: {
      label: 'COMPILED ONCE',
      value: int.format(data.artifacts.audit.total_finding_count),
      mobileValue: `${int.format(data.artifacts.audit.total_finding_count)} findings`,
      note: `audit findings, plus ${int.format(
        data.artifacts.active_concept_count,
      )} design rules and a ${int.format(data.artifacts.atlas.module_count)}-module map`,
    },
  } as MinimalChapter,

  demoRail: {
    kicker: 'UNDER THE HOOD',
    note: 'Keep prompting the way you do now. The “Using prep” lines in the demo are your agent calling SourcePrep on its own.',
    links: [
      { label: 'Audit Enrichment docs', href: `${DOCS_URL}/guides/audit-enrichment` },
      { label: 'Smart Search docs', href: `${DOCS_URL}/how-it-works/smart-search` },
    ],
  } as ExhibitRailCopy,

  // 03 — execution: the pipeline, the pacing and the cache.
  pipeline: {
    id: 'pipeline',
    number: '03',
    kicker: '15-STAGE BUILD',
    headline: 'One build, paced against SubQ’s limits.',
    lead: `Rust Tree-sitter parses the code and a local ONNX model embeds it, using no LLM tokens. Savant then reasons over packed source and graph context in ${savantStages} of the 15 stages. The scheduler paces those requests against SubQ’s limits of ${
      limits.concurrent_requests
    } concurrent requests and ${millions(
      limits.input_tpm,
    )} input tokens a minute. PrefixCacheGate sends one shared prefix first, and ${
      savant.cache_hit_pct
    }% of Savant’s input was read from cache.`,
    links: [
      { label: 'Graph Enrichment docs', href: `${DOCS_URL}/how-it-works/graph-enrichment` },
      { label: 'Code Graph docs', href: `${DOCS_URL}/how-it-works/code-graph` },
      { label: 'BYOK Batching docs', href: `${DOCS_URL}/guides/byok-batching` },
      { label: 'Per-stage usage', href: `${fullPage}#telemetry` },
    ],
    callout: {
      label: 'SAVANT INPUT',
      value: tokens(savant.prompt_tokens),
      mobileValue: `${tokens(savant.prompt_tokens)} tok`,
      note: `tokens in ${int.format(savant.calls)} requests, during a ${minutes}-minute build`,
    },
  } as MinimalChapter,

  // 04 — reproduce: the setup, then the ask.
  runIt: {
    id: 'run-it',
    number: '04',
    kicker: 'RUN IT YOURSELF',
    headline: 'Add your SubQ key and build your own repository.',
    lead: `SourcePrep is open source under Apache 2.0 and runs on macOS, Windows, and Linux. Add https://api.subq.ai/v1 as an OpenAI-compatible endpoint, set Deep reasoning to ${model}, and start a build. Requests go from your machine to Subquadratic under your own key.`,
    links: [
      {
        label: 'Setup steps in the README',
        href: `${GITHUB_REPO_URL}#subq-savant-4m-context-window`,
        newTab: true,
      },
      { label: 'Models and endpoints docs', href: `${DOCS_URL}/guides/models#managing-endpoints` },
      { label: 'Quick Start docs', href: `${DOCS_URL}/getting-started/quick-start` },
    ],
    callout: {
      label: 'LICENSE',
      value: 'Apache 2.0',
      note: 'Open source · Runs locally',
    },
  } as MinimalChapter,

  closing: {
    label: 'FULL RESULTS',
    note: 'The full page has all four builds, the per-stage usage, and the compiled output.',
    primaryCta: { label: 'View source on GitHub', href: GITHUB_REPO_URL, newTab: true },
    secondaryCta: { label: 'See every measurement', href: fullPage },
    links: [
      { label: 'MCP setup docs', href: `${DOCS_URL}/mcp` },
      { label: 'Research bibliography', href: '/research' },
      { label: 'Security & privacy', href: '/security#local-first' },
    ] as RefLinkItem[],
  },
};

export type ContextmaxMinimalContent = typeof contextmaxMinimalContent;
