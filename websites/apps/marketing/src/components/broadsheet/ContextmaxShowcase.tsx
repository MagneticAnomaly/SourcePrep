"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import Link from 'next/link';
import { AnimatedDesktop, claudeDesktopDemo } from '@prep/ui';
import { ArrowRight, BookOpen, Check, Copy, FileText } from 'lucide-react';
import { DOCS_URL } from '@/config/broadsheetContent';
import { GITHUB_REPO_URL } from '@/lib/links';
import rawShowcaseData from '@/config/contextmaxData.json';

interface StageTelemetry {
  stage: string;
  model: string;
  is_subq: boolean;
  calls: number;
  prompt_tokens: number;
  cached_tokens: number;
  uncached_tokens: number;
  cache_hit_pct: number;
  completion_tokens: number;
  reasoning_tokens: number;
  visible_output_tokens: number;
  max_prompt_tokens: number;
  cost_usd: number;
  span_seconds: number;
}

interface RunTotals {
  calls: number;
  prompt_tokens: number;
  cached_tokens: number;
  uncached_tokens?: number;
  cache_hit_pct: number;
  completion_tokens: number;
  reasoning_tokens: number;
  cost_usd: number;
  largest_request_tokens?: number;
  requests_over_128k?: number | null;
}

interface RunCapture {
  project_name?: string;
  wall_minutes: number;
  files_indexed?: number | null;
  rate_limit_429_count: number;
  zero_output_stages: string[];
  stages: StageTelemetry[];
  subq_totals: RunTotals;
  all_totals: RunTotals;
}

interface ConceptAnchor {
  file: string;
  line_start?: number | null;
}

interface ConceptArtifact {
  title: string;
  category: string;
  confidence?: number | null;
  content: string;
  anchors: ConceptAnchor[];
}

interface AuditFinding {
  title: string;
  severity: string;
  analyzer: string;
  description: string;
  file_paths: string[];
}

interface McpPreview {
  tool: string;
  latency_note: string;
  description: string;
  payload: Record<string, unknown>;
}

interface ShowcaseData {
  meta: {
    context_window: number;
  };
  frozen_benchmark: {
    repo_label: string;
    files: number;
    subq_run: RunCapture;
  };
  flagship?: {
    status: string;
    target_repo?: string;
    subq_run?: RunCapture | null;
    capped_run?: RunCapture | null;
  };
  artifacts: {
    note: string;
    atlas: {
      file_count: number;
      module_count: number;
      char_count: number;
      segments?: string[];
      content: string;
    };
    concepts: ConceptArtifact[];
    audit: {
      total_finding_count: number;
      severity_counts: Record<string, number>;
      findings: AuditFinding[];
    };
  };
  mcp_previews: McpPreview[];
}

const data = rawShowcaseData as unknown as ShowcaseData;

const fmtInt = new Intl.NumberFormat('en-US');

function fmtTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return fmtInt.format(n);
}

const CLIENT_LOGOS = [
  { name: 'Claude Code', src: '/logos/claude.svg', width: 18, height: 18 },
  { name: 'Cursor', src: '/logos/cursor.svg', width: 16, height: 18 },
  { name: 'VS Code', src: '/logos/vscode.svg', width: 18, height: 18 },
  { name: 'Windsurf', src: '/logos/windsurf.svg', width: 18, height: 18 },
  { name: 'Gemini CLI', src: '/logos/gemini.svg', width: 18, height: 18 },
] as const;

const ARTIFACT_TABS = [
  { id: 'atlas', label: 'Codebase Atlas' },
  { id: 'concepts', label: 'Design Concepts' },
  { id: 'audit', label: 'Audit Findings' },
  { id: 'mcp', label: 'MCP Payloads' },
] as const;

type ArtifactTabId = (typeof ARTIFACT_TABS)[number]['id'];

const HOW_IT_WORKS_STEPS = [
  {
    title: 'Ask in your AI tool',
    body: 'Ask whether an unused-looking function is safe to delete or how a module behaves.',
  },
  {
    title: 'Agent traces callers and [STALE] notes',
    body: 'SourcePrep checks indirect aliases, callers, and file-linked [STALE] observations from SQLite.',
  },
  {
    title: 'Grounded answer in seconds',
    body: 'Your agent receives exact files and constraints sized to its window, with zero Savant calls at query time.',
  },
] as const;

const PIPELINE_CARDS = [
  {
    step: '1. Local structure (0 LLM tokens)',
    body: 'Rust Tree-sitter parses ASTs, call and import edges, and local ONNX embeddings across the repository.',
  },
  {
    step: '2. Whole-repo Savant pass',
    body: 'Seven of 15 pipeline stages send packed source and graph context to subq-savant-1.4, using PrefixCacheGate to reuse shared prefixes.',
  },
  {
    step: '3. Local index over MCP',
    body: 'Design concepts and observations live in local SQLite; the atlas, audit findings, and trace graph live in .sourceprep/ files served over stdio or HTTP SSE.',
  },
] as const;

const SUBQ_ENDPOINT_SNIPPET = `Endpoint URL : https://api.subq.ai/v1
Provider     : openai-compatible
Model ID     : subq-savant-1.4
Slot         : Deep reasoning (large_model)
Concurrency  : Auto (10 req / 5M tok ceiling)`;

const MCP_CLIENT_SNIPPET = `{
  "mcpServers": {
    "prep": {
      "command": "prep",
      "args": ["mcp"]
    }
  }
}`;

const EXPORTER_SNIPPET = `python3 tools/p155_contextmax_export.py \\
  --flagship-subq tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-large_2026-12-17 \\
  --flagship-capped tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-128k_2026-12-17`;

function parseAtlasSections(content: string): Array<{ label: string; body: string }> | null {
  const blocks = String(content || '')
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean);
  const sections: Array<{ label: string; body: string }> = [];
  for (const block of blocks) {
    const match = block.match(/^([A-Z][A-Z0-9 /&-]{1,28}):\s*([\s\S]+)$/);
    if (match) {
      sections.push({ label: match[1], body: match[2].trim() });
    } else if (sections.length > 0) {
      sections[sections.length - 1].body += `\n\n${block}`;
    } else {
      return null;
    }
  }
  return sections.length > 0 ? sections : null;
}

function severityBadgeClass(severity: string): string {
  const s = severity.toLowerCase();
  if (s === 'critical' || s === 'high') {
    return 'border-error/60 bg-error/10 text-error';
  }
  if (s === 'warning' || s === 'medium') {
    return 'border-warning/60 bg-warning/10 text-warning';
  }
  return 'border-border bg-surface text-text-muted';
}

export function ContextmaxShowcase() {
  const [activeArtifactTab, setActiveArtifactTab] = useState<ArtifactTabId>('atlas');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(false);

  const artifactTabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const apply = () => setPrefersReducedMotion(mq.matches);
    apply();
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, []);

  const copySnippet = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const tmp = document.createElement('textarea');
      tmp.value = text;
      tmp.setAttribute('readonly', '');
      tmp.style.position = 'fixed';
      tmp.style.opacity = '0';
      document.body.appendChild(tmp);
      tmp.select();
      document.execCommand('copy');
      tmp.remove();
    }
    setCopiedId(id);
    window.setTimeout(() => {
      setCopiedId((prev) => (prev === id ? null : prev));
    }, 1800);
  };

  const handleArtifactKeyDown = (e: KeyboardEvent<HTMLButtonElement>, idx: number) => {
    const count = ARTIFACT_TABS.length;
    let nextIdx: number | null = null;
    if (e.key === 'ArrowRight') nextIdx = (idx + 1) % count;
    else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + count) % count;
    else if (e.key === 'Home') nextIdx = 0;
    else if (e.key === 'End') nextIdx = count - 1;
    if (nextIdx === null) return;
    e.preventDefault();
    setActiveArtifactTab(ARTIFACT_TABS[nextIdx].id);
    artifactTabRefs.current[nextIdx]?.focus();
  };

  const frozenRun = data.frozen_benchmark.subq_run;
  const flagshipComplete =
    data.flagship?.status === 'complete' && Boolean(data.flagship.subq_run);
  const flagshipRun = flagshipComplete ? (data.flagship?.subq_run ?? undefined) : undefined;
  const cappedRun = flagshipRun ? (data.flagship?.capped_run ?? undefined) : undefined;

  const telemetryRun = flagshipRun ?? frozenRun;
  const subqTotals = telemetryRun.subq_totals;
  const allTotals = telemetryRun.all_totals;
  const subqStages = telemetryRun.stages.filter((s) => s.is_subq && s.prompt_tokens > 0);
  const peakPromptTokens = Math.max(
    subqTotals.largest_request_tokens ?? 0,
    ...subqStages.map((s) => s.max_prompt_tokens || 0),
  );
  const cappedPeakPromptTokens = Math.max(
    cappedRun?.subq_totals.largest_request_tokens ?? 0,
    ...(cappedRun?.stages ?? [])
      .filter((s) => s.is_subq)
      .map((s) => s.max_prompt_tokens || 0),
  );

  const nonSubqCalls = Math.max(0, allTotals.calls - subqTotals.calls);
  const nonSubqPromptTokens = Math.max(0, allTotals.prompt_tokens - subqTotals.prompt_tokens);

  const ledgerCaption = flagshipRun
    ? [
        flagshipRun.files_indexed ? `${fmtInt.format(flagshipRun.files_indexed)} files` : null,
        '15-stage build',
        `${Math.round(flagshipRun.wall_minutes)} min`,
      ]
        .filter(Boolean)
        .join(' · ')
    : `${data.frozen_benchmark.repo_label} · ${subqTotals.calls} Savant requests`;

  const ledgerRows: Array<{ label: string; value: string }> = [
    {
      label: 'Largest Savant prompt',
      value: `${fmtInt.format(peakPromptTokens)} tok`,
    },
    {
      label: 'Requests over 128K',
      value: `${fmtInt.format(subqTotals.requests_over_128k ?? 0)} of ${fmtInt.format(subqTotals.calls)}`,
    },
    {
      label: 'Total Savant input',
      value: `${fmtTokens(subqTotals.prompt_tokens)} tok (${subqTotals.cache_hit_pct}% cached)`,
    },
    {
      label: cappedRun ? 'Savant cost (4M vs 128K)' : 'Savant cost',
      value: cappedRun
        ? `$${subqTotals.cost_usd.toFixed(2)} vs $${cappedRun.subq_totals.cost_usd.toFixed(2)}`
        : `$${subqTotals.cost_usd.toFixed(2)}`,
    },
  ];

  const comparisonRows: Array<{ metric: string; full4m: string; cap128k: string }> = [
    {
      metric: 'Largest Savant prompt',
      full4m: `${fmtInt.format(peakPromptTokens)} tok`,
      cap128k: cappedRun ? `${fmtInt.format(cappedPeakPromptTokens)} tok` : '—',
    },
    {
      metric: 'Priority source files in audit prompt',
      full4m: '615',
      cap128k: '0',
    },
    {
      metric: 'Code symbols cited (in source)',
      full4m: '185 (172)',
      cap128k: '9 (7)',
    },
    {
      metric: 'Active concepts / file anchors',
      full4m: '18 / 106',
      cap128k: '13 / 59',
    },
    {
      metric: 'Savant cost / wall time',
      full4m: `$${subqTotals.cost_usd.toFixed(2)} / ${Math.round(telemetryRun.wall_minutes)} min`,
      cap128k: cappedRun
        ? `$${cappedRun.subq_totals.cost_usd.toFixed(2)} / ${Math.round(cappedRun.wall_minutes)} min`
        : '—',
    },
  ];

  const atlasSections = parseAtlasSections(data.artifacts.atlas.content);
  const topConcepts = data.artifacts.concepts.slice(0, 3);
  const topFindings = data.artifacts.audit.findings.slice(0, 3);
  const severityCounts = data.artifacts.audit.severity_counts;

  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Hero Plate */}
        <section
          aria-labelledby="contextmax-hero-title"
          className="border-b border-border pt-8 pb-6 md:pt-12 md:pb-8"
        >
          <div className="mb-8 flex flex-wrap items-center justify-between gap-4">
            <Link
              href="/"
              className="font-mono text-xs uppercase tracking-wider text-text-muted hover:text-primary transition-colors"
            >
              &larr; SourcePrep
            </Link>
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary">
              SUBQ CONTEXTMAXXING &middot; #BUILTWITHSAVANT
            </span>
          </div>

          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-10 items-start pb-10">
            <div className="col-span-12 lg:col-span-7 min-w-0">
              <h1
                id="contextmax-hero-title"
                className="font-heading text-[1.7rem] sm:text-3xl lg:text-[2.45rem] font-medium tracking-tight text-text leading-[1.14] max-w-[30ch] [text-wrap:balance] mb-5"
              >
                Read the whole codebase once at 4M. Query it locally in any coding agent.
              </h1>
              <p className="font-sans text-base md:text-lg text-text-muted leading-relaxed max-w-2xl mb-7">
                SourcePrep is an open-source MCP server that maps how your files, symbols, and call
                chains connect. During a build, it sends your repository through{' '}
                <code className="font-mono text-[0.9em] text-text bg-surface px-1.5 py-0.5 border border-border">
                  subq-savant-1.4
                </code>{' '}
                at 4M context to compile an architecture map, design rules, and structural audit
                findings into local SQLite and{' '}
                <code className="font-mono text-[0.9em] text-text bg-surface px-1.5 py-0.5 border border-border">
                  .sourceprep/
                </code>{' '}
                graph files. Claude Code, Cursor, and Codex query that local index in seconds
                without re-sending your source code on every turn.
              </p>

              <div className="flex flex-wrap items-center gap-3 mb-8">
                <a
                  href="#4m-vs-128k"
                  className="inline-flex items-center gap-2 rounded-none bg-primary px-4 py-2.5 text-sm font-semibold text-background hover:bg-primary-hover transition-colors whitespace-nowrap"
                >
                  See 4M vs 128K results <ArrowRight className="w-4 h-4" />
                </a>
                <a
                  href="#reproduce"
                  className="inline-flex items-center gap-2 rounded-none border border-border bg-background px-4 py-2.5 text-sm font-medium text-text hover:bg-surface hover:border-primary transition-colors whitespace-nowrap"
                >
                  Reproduce the build
                </a>
                <a
                  href={`${DOCS_URL}/mcp`}
                  className="inline-flex items-center gap-2 rounded-none border border-border bg-background px-4 py-2.5 text-sm font-medium text-text hover:bg-surface hover:border-primary transition-colors whitespace-nowrap"
                >
                  <BookOpen className="w-4 h-4 text-primary" /> MCP Docs
                </a>
              </div>

              <div className="pt-5 border-t border-border/50 flex flex-wrap items-center gap-x-5 gap-y-3">
                <span className="font-mono text-xs text-text-muted uppercase tracking-wider">
                  Works with
                </span>
                <ul className="flex flex-wrap items-center gap-x-5 gap-y-2">
                  {CLIENT_LOGOS.map((client) => (
                    <li
                      key={client.name}
                      className="inline-flex items-center gap-2 text-xs font-medium text-text-muted"
                    >
                      <img
                        src={client.src}
                        alt=""
                        width={client.width}
                        height={client.height}
                        className="h-4 w-auto grayscale opacity-85"
                      />
                      <span>{client.name}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            <aside
              aria-label="Measured run ledger"
              className="col-span-12 lg:col-span-5 min-w-0 lg:border-l lg:border-border lg:pl-8"
            >
              <div className="border border-border bg-surface p-6">
                <h2 className="font-heading text-xl font-medium text-text mb-1">
                  Measured on SourcePrep&rsquo;s Own Code
                </h2>
                <p className="font-mono text-xs text-text-muted mb-5">{ledgerCaption}</p>

                <dl className="divide-y divide-border border-t border-border">
                  {ledgerRows.map((row) => (
                    <div
                      key={row.label}
                      className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3"
                    >
                      <dt className="text-xs text-text-muted">{row.label}</dt>
                      <dd className="font-mono text-sm font-bold text-primary tabular-nums">
                        {row.value}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            </aside>
          </div>

          <nav
            aria-label="Showcase sections"
            className="border-t border-border/50 pt-4 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 font-mono text-[11px] uppercase tracking-wider text-text-muted"
          >
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
              <a href="#how-it-works" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">01</span>How it works
              </a>
              <a href="#4m-vs-128k" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">02</span>4M vs 128K
              </a>
              <a href="#telemetry" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">03</span>Telemetry
              </a>
              <a href="#artifacts" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">04</span>Compiled Output
              </a>
              <a href="#reproduce" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">05</span>Reproduce
              </a>
            </div>
            <Link
              href="/research"
              className="hidden sm:inline-flex items-center gap-1.5 text-primary hover:underline underline-offset-4"
            >
              Research bibliography <ArrowRight className="w-3 h-3" />
            </Link>
          </nav>
        </section>

        {/* 01 · How SourcePrep Works */}
        <section id="how-it-works" className="scroll-mt-14 border-b border-border py-14 md:py-16">
          <div className="w-full min-w-0 grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 pb-6 md:pb-8">
            <div className="col-span-12 md:col-span-3 flex items-baseline justify-between md:block mb-2 md:mb-0">
              <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary block">
                01 &middot; HOW SOURCEPREP WORKS
              </span>
            </div>
            <div className="col-span-12 md:col-span-9 md:border-l md:border-border md:pl-8 lg:pl-10">
              <h2 className="font-heading text-2xl sm:text-3xl lg:text-4xl font-medium text-text tracking-tight leading-[1.12] mb-3">
                Your AI queries SourcePrep automatically over MCP.
              </h2>
              <p className="font-sans text-base text-text-muted leading-relaxed max-w-2xl">
                Connect SourcePrep once. When you ask a refactor or debugging question, your coding
                agent checks the local graph instead of grepping one file at a time.
              </p>
            </div>
          </div>

          <div className="w-full min-w-0 pt-6 border-t border-border grid grid-cols-12 gap-x-0 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 lg:col-span-4 flex flex-col">
              <div className="pb-3 border-b border-border text-xs font-mono text-text-muted">
                <span className="uppercase tracking-wider font-semibold">TYPICAL REQUEST</span>
              </div>

              <div className="flex flex-col divide-y divide-border/40 mb-5">
                {HOW_IT_WORKS_STEPS.map((step) => (
                  <div key={step.title} className="py-3.5 flex flex-col gap-1">
                    <h3 className="font-heading text-lg font-medium text-text">{step.title}</h3>
                    <p className="font-sans text-sm text-text-muted leading-relaxed">{step.body}</p>
                  </div>
                ))}
              </div>

              <div className="pt-4 border-t border-border font-mono text-xs">
                <a
                  href={`${DOCS_URL}/mcp`}
                  className="inline-flex items-center gap-1.5 text-primary hover:underline underline-offset-4"
                >
                  MCP Setup docs <ArrowRight className="w-3 h-3" />
                </a>
              </div>
            </div>

            <div className="col-span-12 lg:col-span-8 min-w-0">
              <AnimatedDesktop script={claudeDesktopDemo} className="w-full" />
            </div>
          </div>

          <div className="mt-8 pt-8 border-t border-border grid grid-cols-1 md:grid-cols-3 gap-4">
            {PIPELINE_CARDS.map((card) => (
              <div key={card.step} className="border border-border bg-surface p-5">
                <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-primary mb-2">
                  {card.step}
                </h3>
                <p className="font-sans text-sm text-text-muted leading-relaxed">{card.body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* 02 · 4M vs 128K Benchmark */}
        <section id="4m-vs-128k" className="scroll-mt-14 border-b border-border py-14 md:py-16">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                02 &middot; 4M VS 128K BENCHMARK
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                What Savant&rsquo;s 4M window changed on 1,076 files
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-5">
                SourcePrep scales prompt budgets from the model&rsquo;s context window (
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  prompt_budget.py
                </code>
                ). We indexed a frozen 1,076-file copy of SourcePrep twice with the same code and
                models: once with{' '}
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  subq-savant-1.4
                </code>{' '}
                at its full 4M window, and once with Savant capped at 128K.
              </p>
              <div className="flex flex-col gap-2 font-mono text-xs border-t border-border/50 pt-4">
                <a
                  href={`${DOCS_URL}/how-it-works/graph-enrichment`}
                  className="inline-flex items-center gap-1 text-primary hover:underline underline-offset-4"
                >
                  Graph Enrichment docs <ArrowRight className="w-3 h-3" />
                </a>
                <Link
                  href="/research#retrieval"
                  className="inline-flex items-center gap-1 text-primary hover:underline underline-offset-4"
                >
                  Long-Context research <ArrowRight className="w-3 h-3" />
                </Link>
              </div>
            </div>

            <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-10 space-y-6">
              <ul className="list-disc pl-5 space-y-3 text-sm text-text">
                <li>
                  <strong>Audit saw the actual source code:</strong> At 4M, the audit prompt packed{' '}
                  <strong className="font-mono tabular-nums">615</strong> priority source files
                  (reconstructed via{' '}
                  <code className="font-mono text-xs bg-surface px-1.5 py-0.5 border border-border">
                    build_budgeted_source_bundle
                  </code>
                  ) into one 2.34M-token request. At 128K, the audit prompt carried zero source
                  files and relied on summaries alone.
                </li>
                <li>
                  <strong>19x more verified code symbols named:</strong> The 4M audit reports cite{' '}
                  <strong className="font-mono tabular-nums">185</strong> distinct functions,
                  classes, and variables (172 confirmed in the frozen source). The 128K audit
                  reports cite <strong className="font-mono tabular-nums">9</strong> (7 in source).
                </li>
                <li>
                  <strong>Complete gap analysis vs truncated reports:</strong> The 4M gap report
                  ranks <strong className="font-mono tabular-nums">39</strong> architectural gaps
                  and includes <strong className="font-mono tabular-nums">8</strong> ASCII
                  dependency diagrams. At 128K, three of the four audit reports were cut off at
                  15,000 characters, stopping mid-sentence.
                </li>
                <li>
                  <strong>Real bugs confirmed in source:</strong> Four sampled 4M gap findings all
                  held on inspection. In one,{' '}
                  <code className="font-mono text-xs bg-surface px-1.5 py-0.5 border border-border break-all">
                    api/routers/_llm_helpers.py
                  </code>{' '}
                  duplicates 58 lines of{' '}
                  <code className="font-mono text-xs bg-surface px-1.5 py-0.5 border border-border break-all">
                    services/pipeline/_model_resolution.py
                  </code>{' '}
                  and nothing imports it. In another, four mutations in{' '}
                  <code className="font-mono text-xs bg-surface px-1.5 py-0.5 border border-border break-all">
                    api/routers/roadmap.py
                  </code>{' '}
                  skip the per-project lock used by{' '}
                  <code className="font-mono text-xs bg-surface px-1.5 py-0.5 border border-border">
                    update_node
                  </code>
                  .
                </li>
              </ul>

              <div className="overflow-x-auto border border-border">
                <table className="w-full border-collapse text-left text-xs sm:text-sm">
                  <thead>
                    <tr className="bg-surface border-b border-border text-xs font-semibold text-text-muted">
                      <th scope="col" className="px-3.5 py-2.5">
                        SourcePrep frozen snapshot (1,076 files)
                      </th>
                      <th scope="col" className="px-3.5 py-2.5 text-right whitespace-nowrap text-primary">
                        4M window
                      </th>
                      <th scope="col" className="px-3.5 py-2.5 text-right whitespace-nowrap">
                        128K cap
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/50">
                    {comparisonRows.map((row) => (
                      <tr key={row.metric}>
                        <td className="px-3.5 py-2.5 text-text">{row.metric}</td>
                        <td className="px-3.5 py-2.5 text-right font-mono font-semibold text-primary tabular-nums whitespace-nowrap">
                          {row.full4m}
                        </td>
                        <td className="px-3.5 py-2.5 text-right font-mono text-text-muted tabular-nums whitespace-nowrap">
                          {row.cap128k}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <p className="border-l-2 border-text-muted pl-4 py-1 font-sans text-sm text-text-muted leading-relaxed">
                Disclosure: each configuration ran once, so run-to-run variance is not separated
                from window size. The 128K run finished faster (104 min vs 210 min) and resolved a
                higher share of its cited paths across all five audit files (98.5% across 1,461
                paths vs 93.3% across 1,647 paths).
              </p>
            </div>
          </div>
        </section>

        {/* 03 · Telemetry */}
        <section id="telemetry" className="scroll-mt-14 border-b border-border py-14 md:py-16">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                03 &middot; TELEMETRY
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                Seven Savant stages, ${subqTotals.cost_usd.toFixed(2)} total
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                Usage recorded for{' '}
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  subq-savant-1.4
                </code>{' '}
                during the 4M SourcePrep build.{' '}
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  PrefixCacheGate
                </code>{' '}
                sends one shared prefix first before fanning out parallel calls, yielding 75.0%
                cache hits on the 2.34M-token audit and 83.0% on clustering.
              </p>
            </div>

            <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-10">
              <div className="overflow-x-auto border border-border">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="bg-surface border-b border-border text-xs font-semibold text-text-muted">
                      <th scope="col" className="px-2 py-2 whitespace-nowrap">Stage</th>
                      <th scope="col" className="px-2 py-2 text-right whitespace-nowrap">Calls</th>
                      <th scope="col" className="px-2 py-2 text-right whitespace-nowrap">Input tok</th>
                      <th scope="col" className="px-2 py-2 text-right whitespace-nowrap">Cached</th>
                      <th scope="col" className="px-2 py-2 text-right whitespace-nowrap">Peak prompt</th>
                      <th scope="col" className="px-2 py-2 text-right whitespace-nowrap">Output (Reason)</th>
                      <th scope="col" className="px-2 py-2 text-right whitespace-nowrap">Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/50">
                    {subqStages.map((st) => (
                      <tr key={st.stage}>
                        <td className="px-2 py-2 font-semibold text-primary whitespace-nowrap">
                          {st.stage}
                        </td>
                        <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                          {fmtInt.format(st.calls)}
                        </td>
                        <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                          {fmtInt.format(st.prompt_tokens)}
                        </td>
                        <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                          <div className="inline-flex flex-col items-end gap-1">
                            <span>
                              {fmtInt.format(st.cached_tokens)} ({st.cache_hit_pct}%)
                            </span>
                            <div
                              className="w-16 h-1.5 bg-border/60"
                              role="img"
                              aria-label={`${st.stage}: ${st.cache_hit_pct}% cached`}
                            >
                              <div
                                className={`h-full bg-primary ${
                                  prefersReducedMotion ? '' : 'transition-all duration-300'
                                }`}
                                style={{ width: `${Math.min(100, Math.max(0, st.cache_hit_pct))}%` }}
                              />
                            </div>
                          </div>
                        </td>
                        <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                          {fmtInt.format(st.max_prompt_tokens)}
                        </td>
                        <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                          {fmtInt.format(st.completion_tokens)} ({fmtInt.format(st.reasoning_tokens)})
                        </td>
                        <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                          ${st.cost_usd.toFixed(4)}
                        </td>
                      </tr>
                    ))}
                    <tr className="bg-surface border-t border-border font-semibold">
                      <td className="px-2 py-2 whitespace-nowrap">SubQ Savant total</td>
                      <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(subqTotals.calls)}
                      </td>
                      <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(subqTotals.prompt_tokens)}
                      </td>
                      <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                        <div className="inline-flex flex-col items-end gap-1">
                          <span>
                            {fmtInt.format(subqTotals.cached_tokens)} ({subqTotals.cache_hit_pct}%)
                          </span>
                          <div
                            className="w-16 h-1.5 bg-border/60"
                            role="img"
                            aria-label={`SubQ Savant total: ${subqTotals.cache_hit_pct}% cached`}
                          >
                            <div
                              className="h-full bg-primary"
                              style={{
                                width: `${Math.min(100, Math.max(0, subqTotals.cache_hit_pct))}%`,
                              }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(peakPromptTokens)}
                      </td>
                      <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(subqTotals.completion_tokens)} (
                        {fmtInt.format(subqTotals.reasoning_tokens)})
                      </td>
                      <td className="px-2 py-2 text-right font-mono tabular-nums whitespace-nowrap">
                        ${subqTotals.cost_usd.toFixed(4)}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <p className="mt-3 font-sans text-xs text-text-muted leading-relaxed">
                Fast structural stages (inferred edges, catalogue, and coordinator routing) ran on
                flat-rate Ollama cloud slots ({fmtInt.format(nonSubqCalls)} calls,{' '}
                {fmtTokens(nonSubqPromptTokens)} input tokens) alongside Savant.
              </p>
            </div>
          </div>
        </section>

        {/* 04 · Compiled Output */}
        <section id="artifacts" className="scroll-mt-14 border-b border-border py-14 md:py-16">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                04 &middot; COMPILED OUTPUT
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                What the 4M build saved locally
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-4">
                A build&rsquo;s output is what coding agents query. Design concepts and observations
                live in local SQLite; the codebase atlas, audit findings, and trace graph live in{' '}
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  .sourceprep/
                </code>{' '}
                files.
              </p>
              <p className="font-mono text-xs text-text-muted leading-relaxed mb-5">
                {data.artifacts.note}
              </p>
              <div className="flex flex-col gap-2 font-mono text-xs border-t border-border/50 pt-4">
                <a
                  href={`${DOCS_URL}/guides/audit-enrichment`}
                  className="inline-flex items-center gap-1 text-primary hover:underline underline-offset-4"
                >
                  Audit Enrichment docs <ArrowRight className="w-3 h-3" />
                </a>
                <Link
                  href="/research#concepts"
                  className="inline-flex items-center gap-1 text-primary hover:underline underline-offset-4"
                >
                  Concepts &amp; Standards research <ArrowRight className="w-3 h-3" />
                </Link>
              </div>
            </div>

            <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-10">
              <div
                role="tablist"
                aria-label="Compiled output views"
                className="flex overflow-x-auto border-b border-border gap-1"
              >
                {ARTIFACT_TABS.map((tab, idx) => {
                  const selected = activeArtifactTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      ref={(el) => {
                        artifactTabRefs.current[idx] = el;
                      }}
                      type="button"
                      role="tab"
                      id={`tab-art-${tab.id}`}
                      aria-selected={selected}
                      aria-controls={`panel-art-${tab.id}`}
                      tabIndex={selected ? 0 : -1}
                      onClick={() => setActiveArtifactTab(tab.id)}
                      onKeyDown={(e) => handleArtifactKeyDown(e, idx)}
                      className={`relative flex-none px-4 py-3 text-sm whitespace-nowrap transition-colors ${
                        selected
                          ? 'text-primary font-semibold after:content-[""] after:absolute after:inset-x-0 after:bottom-0 after:border-b-2 after:border-primary'
                          : 'text-text-muted hover:text-text font-medium'
                      }`}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              {/* Codebase Atlas */}
              <div
                role="tabpanel"
                id="panel-art-atlas"
                aria-labelledby="tab-art-atlas"
                hidden={activeArtifactTab !== 'atlas'}
                tabIndex={activeArtifactTab === 'atlas' ? 0 : undefined}
                className="pt-5 min-w-0"
              >
                <div className="flex flex-wrap gap-5 border border-border bg-surface px-4 py-3.5 font-mono text-xs mb-4">
                  <span>
                    Files: <strong>{fmtInt.format(data.artifacts.atlas.file_count)}</strong>
                  </span>
                  <span>
                    Modules: <strong>{fmtInt.format(data.artifacts.atlas.module_count)}</strong>
                  </span>
                  <span>
                    Characters: <strong>{fmtInt.format(data.artifacts.atlas.char_count)}</strong>
                  </span>
                  <span>
                    Segments:{' '}
                    <strong>{(data.artifacts.atlas.segments ?? []).join(', ')}</strong>
                  </span>
                </div>

                {atlasSections ? (
                  <dl className="min-w-0 border border-border divide-y divide-border/60 bg-background">
                    {atlasSections.map((sec) => (
                      <div
                        key={sec.label}
                        className="min-w-0 grid grid-cols-1 md:grid-cols-[165px_minmax(0,1fr)] gap-2 md:gap-4 p-4"
                      >
                        <dt className="font-mono text-xs font-bold text-primary pt-0.5">
                          {sec.label}
                        </dt>
                        <dd className="min-w-0 font-sans text-sm leading-relaxed text-text whitespace-pre-line [overflow-wrap:anywhere]">
                          {sec.body}
                        </dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <div className="min-w-0 border border-border p-4 text-sm leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere]">
                    {data.artifacts.atlas.content}
                  </div>
                )}
              </div>

              {/* Design Concepts (Top 3) */}
              <div
                role="tabpanel"
                id="panel-art-concepts"
                aria-labelledby="tab-art-concepts"
                hidden={activeArtifactTab !== 'concepts'}
                tabIndex={activeArtifactTab === 'concepts' ? 0 : undefined}
                className="pt-5 min-w-0"
              >
                <div className="grid grid-cols-1 gap-3.5">
                  {topConcepts.map((c) => (
                    <article key={c.title} className="border border-border bg-background p-5 min-w-0">
                      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-2">
                        <h3 className="font-heading text-base font-semibold text-text">{c.title}</h3>
                        <span className="font-mono text-xs px-2 py-0.5 border border-border bg-surface text-text-muted">
                          {c.category} &middot; conf {c.confidence ?? 'n/a'}
                        </span>
                      </div>
                      <p className="font-sans text-sm text-text-muted leading-relaxed mb-3 [overflow-wrap:anywhere]">
                        {c.content}
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {c.anchors.map((a, idx) => (
                          <span
                            key={`${a.file}-${idx}`}
                            className="font-mono text-xs px-2 py-0.5 bg-primary/10 text-primary break-all"
                          >
                            {a.file}
                            {a.line_start ? `:${a.line_start}` : ''}
                          </span>
                        ))}
                      </div>
                    </article>
                  ))}
                </div>
              </div>

              {/* Audit Findings (Counts + Top 3) */}
              <div
                role="tabpanel"
                id="panel-art-audit"
                aria-labelledby="tab-art-audit"
                hidden={activeArtifactTab !== 'audit'}
                tabIndex={activeArtifactTab === 'audit' ? 0 : undefined}
                className="pt-5 min-w-0"
              >
                <div className="flex flex-wrap gap-5 border border-border bg-surface px-4 py-3.5 font-mono text-xs mb-4">
                  <span>
                    Total findings:{' '}
                    <strong>{fmtInt.format(data.artifacts.audit.total_finding_count)}</strong>
                  </span>
                  <span>
                    Critical:{' '}
                    <strong>{fmtInt.format(severityCounts.critical || 0)}</strong>
                  </span>
                  <span>
                    Warning:{' '}
                    <strong>{fmtInt.format(severityCounts.warning || 0)}</strong>
                  </span>
                  <span>
                    Info:{' '}
                    <strong>{fmtInt.format(severityCounts.info || 0)}</strong>
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-3.5">
                  {topFindings.map((f) => (
                    <article key={f.title} className="border border-border bg-background p-5 min-w-0">
                      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-2">
                        <h3 className="font-heading text-base font-semibold text-text">{f.title}</h3>
                        <span
                          className={`font-mono text-xs px-2 py-0.5 border ${severityBadgeClass(
                            f.severity,
                          )}`}
                        >
                          {f.severity} &middot; {f.analyzer}
                        </span>
                      </div>
                      <p className="font-sans text-sm text-text-muted leading-relaxed mb-3 [overflow-wrap:anywhere]">
                        {f.description}
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {f.file_paths.map((fp) => (
                          <span
                            key={fp}
                            className="font-mono text-xs px-2 py-0.5 bg-primary/10 text-primary break-all"
                          >
                            {fp}
                          </span>
                        ))}
                      </div>
                    </article>
                  ))}
                </div>
              </div>

              {/* MCP Payloads */}
              <div
                role="tabpanel"
                id="panel-art-mcp"
                aria-labelledby="tab-art-mcp"
                hidden={activeArtifactTab !== 'mcp'}
                tabIndex={activeArtifactTab === 'mcp' ? 0 : undefined}
                className="pt-5 min-w-0"
              >
                <div className="grid grid-cols-1 gap-4">
                  {data.mcp_previews.map((m, idx) => {
                    const copyKey = `mcp-${idx}`;
                    const formatted = JSON.stringify(m.payload, null, 2);
                    const isCopied = copiedId === copyKey;
                    return (
                      <article key={m.tool} className="border border-border bg-background p-5 min-w-0">
                        <div className="flex flex-wrap items-center justify-between gap-3 mb-2">
                          <h3 className="font-mono text-sm font-semibold text-text">{m.tool}</h3>
                          <div className="inline-flex items-center gap-2">
                            <span className="font-mono text-xs px-2 py-0.5 border border-border bg-surface text-text-muted">
                              {m.latency_note}
                            </span>
                            <button
                              type="button"
                              onClick={() => copySnippet(copyKey, formatted)}
                              className={`inline-flex items-center gap-1.5 px-2.5 py-1 border font-mono text-xs font-semibold transition-colors ${
                                isCopied
                                  ? 'border-success text-success bg-success/10'
                                  : 'border-border text-primary bg-background hover:border-primary hover:bg-surface'
                              }`}
                            >
                              {isCopied ? (
                                <>
                                  <Check className="w-3.5 h-3.5" /> Copied
                                </>
                              ) : (
                                <>
                                  <Copy className="w-3.5 h-3.5" /> Copy
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                        <p className="font-sans text-sm text-text-muted mb-3">{m.description}</p>
                        <pre className="m-0 border border-border bg-surface p-4 overflow-x-auto max-w-full font-mono text-xs leading-relaxed text-text">
                          <code>{formatted}</code>
                        </pre>
                      </article>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 05 · Reproduce */}
        <section id="reproduce" className="scroll-mt-14 py-14 md:py-16">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                05 &middot; REPRODUCE
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                Run SourcePrep with SubQ Savant
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                SourcePrep is Apache-2.0. Point the Deep reasoning slot (
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  large_model
                </code>
                ) at SubQ Savant, index any repository, and connect your editor over MCP.
              </p>
            </div>

            <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-10 space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                <div className="min-w-0">
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <h3 className="font-sans text-sm font-semibold text-text">SubQ Endpoint Profile</h3>
                    <button
                      type="button"
                      onClick={() => copySnippet('subq-cfg', SUBQ_ENDPOINT_SNIPPET)}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 border font-mono text-xs font-semibold transition-colors ${
                        copiedId === 'subq-cfg'
                          ? 'border-success text-success bg-success/10'
                          : 'border-border text-primary bg-background hover:border-primary hover:bg-surface'
                      }`}
                    >
                      {copiedId === 'subq-cfg' ? (
                        <>
                          <Check className="w-3.5 h-3.5" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="w-3.5 h-3.5" /> Copy
                        </>
                      )}
                    </button>
                  </div>
                  <pre className="m-0 border border-border bg-surface p-4 overflow-x-auto max-w-full font-mono text-xs leading-relaxed text-text">
                    <code>{SUBQ_ENDPOINT_SNIPPET}</code>
                  </pre>
                </div>

                <div className="min-w-0">
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <h3 className="font-sans text-sm font-semibold text-text">MCP Client Connection</h3>
                    <button
                      type="button"
                      onClick={() => copySnippet('mcp-cfg', MCP_CLIENT_SNIPPET)}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 border font-mono text-xs font-semibold transition-colors ${
                        copiedId === 'mcp-cfg'
                          ? 'border-success text-success bg-success/10'
                          : 'border-border text-primary bg-background hover:border-primary hover:bg-surface'
                      }`}
                    >
                      {copiedId === 'mcp-cfg' ? (
                        <>
                          <Check className="w-3.5 h-3.5" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="w-3.5 h-3.5" /> Copy
                        </>
                      )}
                    </button>
                  </div>
                  <pre className="m-0 border border-border bg-surface p-4 overflow-x-auto max-w-full font-mono text-xs leading-relaxed text-text">
                    <code>{MCP_CLIENT_SNIPPET}</code>
                  </pre>
                  <p className="mt-2 font-sans text-xs text-text-muted leading-relaxed">
                    Auto-detects the project from your working directory. For direct stdio mode
                    without the daemon, use{' '}
                    <code className="font-mono text-[0.95em] text-text bg-surface px-1 py-0.5 border border-border">
                      [&quot;mcp&quot;, &quot;--mode&quot;, &quot;direct&quot;, &quot;--repo-root&quot;, &quot;.&quot;]
                    </code>
                    .
                  </p>
                </div>
              </div>

              <details className="border border-border bg-surface p-4">
                <summary className="cursor-pointer font-sans text-sm font-semibold text-primary">
                  Regenerate the benchmark JSON from the two run captures
                </summary>
                <div className="pt-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs text-text-muted">
                      Deterministic exporter command
                    </span>
                    <button
                      type="button"
                      onClick={() => copySnippet('exporter-cmd', EXPORTER_SNIPPET)}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 border font-mono text-xs font-semibold transition-colors ${
                        copiedId === 'exporter-cmd'
                          ? 'border-success text-success bg-success/10'
                          : 'border-border text-primary bg-background hover:border-primary hover:bg-surface'
                      }`}
                    >
                      {copiedId === 'exporter-cmd' ? (
                        <>
                          <Check className="w-3.5 h-3.5" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="w-3.5 h-3.5" /> Copy
                        </>
                      )}
                    </button>
                  </div>
                  <pre className="m-0 border border-border bg-background p-3.5 overflow-x-auto max-w-full font-mono text-xs text-text">
                    <code>{EXPORTER_SNIPPET}</code>
                  </pre>
                </div>
              </details>

              <aside className="mt-8 pt-6 border-t border-border flex flex-wrap gap-3">
                <a
                  href={GITHUB_REPO_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 rounded-none border border-border px-4 py-2.5 text-sm font-medium text-text hover:bg-surface hover:border-primary transition-colors"
                >
                  GitHub Repository
                </a>
                <Link
                  href="/research"
                  className="inline-flex items-center gap-2 rounded-none border border-border px-4 py-2.5 text-sm font-medium text-text hover:bg-surface hover:border-primary transition-colors"
                >
                  <FileText className="w-4 h-4 text-primary" /> Read the Research
                </Link>
                <a
                  href={DOCS_URL}
                  className="inline-flex items-center gap-2 rounded-none border border-border px-4 py-2.5 text-sm font-medium text-text hover:bg-surface hover:border-primary transition-colors"
                >
                  Documentation
                </a>
                <a
                  href={`${DOCS_URL}/mcp`}
                  className="inline-flex items-center gap-2 rounded-none bg-primary px-4 py-2.5 text-sm font-semibold text-background hover:bg-primary-hover transition-colors"
                >
                  MCP Setup Docs <ArrowRight className="w-4 h-4" />
                </a>
              </aside>
            </div>
          </div>
        </section>
      </div>

      <div className="sr-only" aria-live="polite">
        {copiedId ? 'Copied snippet to clipboard.' : ''}
      </div>
    </div>
  );
}
