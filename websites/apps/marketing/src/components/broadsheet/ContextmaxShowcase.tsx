"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import Link from 'next/link';
import { ArrowRight, BookOpen, Check, Copy, FileText } from 'lucide-react';
import { DOCS_URL } from '@/config/broadsheetContent';
import rawShowcaseData from '@/config/contextmaxData.json';

interface WindowTier {
  label: string;
  model_note: string;
  context_window: number;
  input_budget: number;
  output_reserve: number;
  core_passes_needed: number;
  full_live_passes_needed: number;
  fits_single_pass_core: boolean;
  fits_single_pass_full: boolean;
  augmenter_visibility: string;
  group_max_size: number;
  group_summary_chars: number;
}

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

interface BlindReviewer {
  model: string;
  overall_subq: number;
  overall_baseline: number;
  overall_equal: number;
  subq_wrong_rate_pct: number;
  baseline_wrong_rate_pct: number;
  subq_checked: number;
  baseline_checked: number;
}

interface FixItem {
  commit: string;
  title: string;
  detail: string;
}

interface ShowcaseData {
  meta: {
    context_window: number;
  };
  sourceprep_scope: {
    core_scope: {
      description: string;
      files: number;
      bytes: number;
      megabytes: number;
      est_tokens: number;
      est_millions: number;
    };
    full_live_scope: {
      files: number;
      megabytes: number;
      est_tokens: number;
      est_millions: number;
    };
    window_ladder: WindowTier[];
  };
  frozen_benchmark: {
    repo_label: string;
    files: number;
    subq_run: RunCapture;
    grounding_comparison: {
      audit_cited_path_accuracy_subq_pct: number;
      audit_cited_path_accuracy_baseline_pct: number;
    };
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
  blind_eval: {
    total_statements_checked: number;
    agreement_overall: string;
    reviewer_1: BlindReviewer;
    reviewer_2: BlindReviewer;
    confound_disclosure: string;
    fixes_triggered: FixItem[];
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
  { id: 'concepts', label: 'Verified Concepts' },
  { id: 'audit', label: 'Audit Findings' },
  { id: 'mcp', label: 'MCP Tool Payloads' },
] as const;

type ArtifactTabId = (typeof ARTIFACT_TABS)[number]['id'];

const SUBQ_ENDPOINT_SNIPPET = `Endpoint URL : https://api.subq.ai/v1
Provider     : openai-compatible
Model ID     : subq-savant-1.4
Deep Slot    : large_model
Concurrency  : Auto (10 req / 5M tok ceiling)`;

const MCP_CLIENT_SNIPPET = `{
  "mcpServers": {
    "prep": {
      "command": "prep",
      "args": ["mcp", "--project", "."]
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
  const parsed = blocks.map((block) => {
    const match = block.match(/^([A-Z][A-Z0-9 /&-]{1,28}):\s*([\s\S]+)$/);
    return match ? { label: match[1], body: match[2].trim() } : null;
  });
  if (parsed.length > 0 && parsed.every((p): p is { label: string; body: string } => p !== null)) {
    return parsed;
  }
  return null;
}

export function ContextmaxShowcase() {
  const sortedLadder = [...data.sourceprep_scope.window_ladder].sort(
    (a, b) => b.context_window - a.context_window,
  );
  const [activeTierIdx, setActiveTierIdx] = useState(0);
  const [activeArtifactTab, setActiveArtifactTab] = useState<ArtifactTabId>('atlas');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(false);

  const ladderTabRefs = useRef<Array<HTMLButtonElement | null>>([]);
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

  const handleLadderKeyDown = (e: KeyboardEvent<HTMLButtonElement>, idx: number) => {
    const count = sortedLadder.length;
    let nextIdx: number | null = null;
    if (e.key === 'ArrowRight') nextIdx = (idx + 1) % count;
    else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + count) % count;
    else if (e.key === 'Home') nextIdx = 0;
    else if (e.key === 'End') nextIdx = count - 1;
    if (nextIdx === null) return;
    e.preventDefault();
    setActiveTierIdx(nextIdx);
    ladderTabRefs.current[nextIdx]?.focus();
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

  const scope = data.sourceprep_scope;
  const frozenRun = data.frozen_benchmark.subq_run;
  const frozenSubq = frozenRun.subq_totals;
  const grounding = data.frozen_benchmark.grounding_comparison;

  const clusteringStage = frozenRun.stages.find((s) => s.stage === 'clustering' && s.is_subq);
  const auditStage = frozenRun.stages.find((s) => s.stage === 'audit' && s.is_subq);
  const clusterCachePct = clusteringStage ? clusteringStage.cache_hit_pct : frozenSubq.cache_hit_pct;
  const auditCachePct = auditStage ? auditStage.cache_hit_pct : frozenSubq.cache_hit_pct;

  const activeTier = sortedLadder[activeTierIdx] ?? sortedLadder[0];
  const atlasSections = parseAtlasSections(data.artifacts.atlas.content);
  const flagshipComplete =
    data.flagship?.status === 'complete' && Boolean(data.flagship.subq_run);
  const flagshipLargestRequest = Math.max(
    0,
    ...(data.flagship?.subq_run?.stages ?? [])
      .filter((s) => s.is_subq)
      .map((s) => s.max_prompt_tokens || 0),
  );

  // The SourcePrep self-index runs (full window and 128K control), once both are captured.
  const flagshipRun = flagshipComplete ? data.flagship?.subq_run ?? undefined : undefined;
  const cappedRun = flagshipRun ? data.flagship?.capped_run ?? undefined : undefined;
  const cappedLargestRequest = Math.max(
    0,
    ...(cappedRun?.stages ?? []).filter((s) => s.is_subq).map((s) => s.max_prompt_tokens || 0),
  );

  // The usage table shows the self-index run when it is captured, the 108-file run otherwise.
  const telemetryRun = flagshipRun ?? frozenRun;
  const subqTotals = telemetryRun.subq_totals;
  const allTotals = telemetryRun.all_totals;
  const subqStages = telemetryRun.stages.filter((s) => s.is_subq && s.prompt_tokens > 0);

  const ledgerCaption = flagshipRun
    ? [
        flagshipRun.project_name ?? 'SourcePrep',
        flagshipRun.files_indexed ? `${fmtInt.format(flagshipRun.files_indexed)} files` : null,
        '15 stages',
        `${Math.round(flagshipRun.wall_minutes)} min`,
      ]
        .filter(Boolean)
        .join(' · ')
    : `${data.frozen_benchmark.repo_label} · ${frozenSubq.calls} Savant requests`;

  const ledgerRows: Array<{ label: string; value: string }> = flagshipRun
    ? [
        {
          label: 'Savant context window',
          value: `${fmtInt.format(data.meta.context_window)} tok`,
        },
        {
          label: 'Largest single request',
          value: `${fmtInt.format(flagshipLargestRequest)} tok`,
        },
        {
          label: 'Requests larger than a 128K window',
          value: `${fmtInt.format(flagshipRun.subq_totals.requests_over_128k ?? 0)} of ${fmtInt.format(flagshipRun.subq_totals.calls)}`,
        },
        {
          label: 'Savant input, whole build',
          value: `${fmtTokens(flagshipRun.subq_totals.prompt_tokens)} tok (${flagshipRun.subq_totals.cache_hit_pct}% cached)`,
        },
        {
          label: 'Savant cost, 15-stage build',
          value: `$${flagshipRun.subq_totals.cost_usd.toFixed(2)}`,
        },
        ...(cappedRun
          ? [
              {
                label: 'Same build, Savant capped at 128K',
                value: `${fmtTokens(cappedLargestRequest)} tok largest · $${cappedRun.subq_totals.cost_usd.toFixed(2)}`,
              },
            ]
          : []),
      ]
    : [
        {
          label: 'Savant context window',
          value: `${fmtInt.format(data.meta.context_window)} tok`,
        },
        {
          label: 'Full 15-stage SubQ build (0.8M frozen)',
          value: `$${frozenSubq.cost_usd.toFixed(2)} (${frozenRun.rate_limit_429_count} HTTP 429s)`,
        },
        {
          label: 'Prefix cache reuse (clustering / audit)',
          value: `${clusterCachePct}% / ${auditCachePct}%`,
        },
        {
          label: 'Audit cited-path existence',
          value: `${grounding.audit_cited_path_accuracy_subq_pct}% (vs ${grounding.audit_cited_path_accuracy_baseline_pct}%)`,
        },
      ];

  return (
    <div className="min-h-screen bg-background text-text">
      {/* Hero Plate */}
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <section
          aria-labelledby="contextmax-hero-title"
          className="border-b border-border pt-8 pb-6 md:pt-12 md:pb-8"
        >
          <div className="mb-8 flex flex-wrap items-center justify-between gap-4">
            <Link
              href="/"
              className="font-mono text-xs uppercase tracking-wider text-text-muted hover:text-primary transition-colors"
            >
              &larr; Home
            </Link>
            <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary">
              SUBQ CONTEXTMAXXING · #BUILTWITHSAVANT
            </span>
          </div>

          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-10 items-start pb-10">
            <div className="col-span-12 lg:col-span-7 min-w-0">
              <h1
                id="contextmax-hero-title"
                className="font-heading text-[1.6rem] sm:text-3xl lg:text-[2.4rem] font-medium tracking-tight text-text leading-[1.16] max-w-[34ch] [text-wrap:balance] mb-6"
              >
                Leverage 4M context from your entire codebase to build a compact epistemological
                framework for agents to instantly understand.
              </h1>
              <p className="font-sans text-base md:text-lg text-text-muted leading-relaxed max-w-2xl mb-8">
                SourcePrep is a codebase compiler with{' '}
                <code className="font-mono text-[0.9em] text-text bg-surface px-1.5 py-0.5 border border-border">
                  subq-savant-1.4
                </code>{' '}
                as its reasoning stage. A build sends the repository through Savant, in requests as
                large as 2.34M tokens, and stores what Savant concluded as an atlas, design concepts
                and an audit. Claude Code, Cursor and other MCP clients then read those answers from
                local SQLite, whatever window their own model has.
              </p>

              <div className="flex flex-wrap items-center gap-3 mb-8">
                <a
                  href="#window-ladder"
                  className="inline-flex items-center gap-2 rounded-none bg-primary px-4 py-2.5 text-sm font-semibold text-background hover:bg-primary-hover transition-colors whitespace-nowrap"
                >
                  See the 4M Run <ArrowRight className="w-4 h-4" />
                </a>
                <a
                  href={`${DOCS_URL}/how-it-works/graph-enrichment`}
                  className="inline-flex items-center gap-2 rounded-none border border-border bg-background px-4 py-2.5 text-sm font-medium text-text hover:bg-surface hover:border-primary transition-colors whitespace-nowrap"
                >
                  <BookOpen className="w-4 h-4 text-primary" /> Graph Enrichment Docs
                </a>
                <Link
                  href="/research"
                  className="inline-flex items-center gap-2 rounded-none border border-border bg-background px-4 py-2.5 text-sm font-medium text-text hover:bg-surface hover:border-primary transition-colors whitespace-nowrap"
                >
                  <FileText className="w-4 h-4 text-primary" /> Read the Research
                </Link>
              </div>

              <div className="pt-5 border-t border-border/50 flex flex-wrap items-center gap-x-5 gap-y-3">
                <span className="font-mono text-xs text-text-muted uppercase tracking-wider">
                  One build serves agents in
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
                <p className="text-xs text-text-muted mb-5">{ledgerCaption}</p>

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
            aria-label="Showcase chapters"
            className="border-t border-border/50 pt-4 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 font-mono text-[11px] uppercase tracking-wider text-text-muted"
          >
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
              <a href="#window-ladder" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">01</span>4M vs 128K
              </a>
              <a href="#architecture" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">02</span>Why a Compiler
              </a>
              <a href="#telemetry" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">03</span>Telemetry
              </a>
              <a href="#artifacts" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">04</span>Compiled Output
              </a>
              <a href="#blind-eval" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">05</span>Blind Review
              </a>
              <a href="#reproduce" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">06</span>Reproduce &amp; Docs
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
      </div>

      {/* Main Broadsheet Chapters */}
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Chapter 1: 4M Fracture-Beam Window Ladder */}
        <section id="window-ladder" className="scroll-mt-14 border-b border-border py-16 md:py-20">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                01 · WINDOW SCALING
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                The Same Build at 4M and at 128K
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-4">
                SourcePrep sizes every stage from the model&rsquo;s window.{' '}
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  prompt_budget.py
                </code>{' '}
                sets how much of each file a stage reads, how many files share a request and how
                much source the audit sees. We built SourcePrep&rsquo;s own code twice, once with
                Savant&rsquo;s full window and once with Savant capped at 128K.
              </p>
              <p className="font-mono text-xs text-text-muted leading-relaxed mb-5">
                The ladder is arithmetic on today&rsquo;s repository:{' '}
                {fmtInt.format(scope.core_scope.files)} files, est. {scope.core_scope.est_millions}M
                tokens of source.
                {flagshipRun?.files_indexed
                  ? ` The two runs used a copy frozen at ${fmtInt.format(flagshipRun.files_indexed)} indexed files.`
                  : ''}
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

            <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-10">
              {flagshipComplete && data.flagship?.subq_run && (
                <div className="border border-primary bg-primary/5 p-5 mb-6">
                  <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                    <strong className="font-heading text-base font-semibold text-text">
                      {data.flagship.subq_run.project_name || 'SourcePrep Live Capture'}
                    </strong>
                    <span className="font-mono text-xs font-semibold px-2.5 py-1 border border-primary bg-background text-primary">
                      {flagshipLargestRequest > 0
                        ? `Verified capture · largest request ${fmtTokens(flagshipLargestRequest)} tokens`
                        : 'Verified capture'}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 border-t border-border pt-4">
                    <div>
                      <strong className="block font-mono text-lg text-text tabular-nums">
                        {fmtTokens(data.flagship.subq_run.subq_totals.prompt_tokens)}
                      </strong>
                      <span className="text-xs text-text-muted">
                        Savant input tokens in{' '}
                        {fmtInt.format(data.flagship.subq_run.subq_totals.calls)} requests
                      </span>
                    </div>
                    <div>
                      <strong className="block font-mono text-lg text-text tabular-nums">
                        {data.flagship.subq_run.subq_totals.cache_hit_pct}%
                      </strong>
                      <span className="text-xs text-text-muted">
                        of that input read from the prefix cache
                      </span>
                    </div>
                    <div>
                      <strong className="block font-mono text-lg text-text tabular-nums">
                        ${data.flagship.subq_run.subq_totals.cost_usd.toFixed(2)}
                      </strong>
                      <span className="text-xs text-text-muted">Savant cost of the build</span>
                    </div>
                    <div>
                      <strong className="block font-mono text-lg text-text tabular-nums">
                        {data.flagship.capped_run
                          ? fmtTokens(data.flagship.capped_run.subq_totals.prompt_tokens)
                          : 'N/A'}
                      </strong>
                      <span className="text-xs text-text-muted">
                        Savant input with the window capped at 128K
                      </span>
                    </div>
                  </div>
                </div>
              )}

              {flagshipRun && (
                <div className="mb-7">
                  <h3 className="font-heading text-lg font-medium text-text mb-3">
                    What the full window changed in the output
                  </h3>
                  <ul className="list-disc pl-5 space-y-2.5 text-sm text-text mb-4">
                    <li>
                      With the full window, the audit prompt carried{' '}
                      <strong className="font-mono tabular-nums">615</strong> source files,
                      line-numbered, in one 2.34M-token request. Capped at 128K, the audit prompt
                      carried no source code.
                    </li>
                    <li>
                      The full-window audit reports name{' '}
                      <strong className="font-mono tabular-nums">185</strong> distinct functions,
                      classes and variables, and 172 of them exist in the source. The capped
                      run&rsquo;s reports name <strong className="font-mono tabular-nums">9</strong>.
                    </li>
                    <li>
                      The full-window gap analysis ranks{' '}
                      <strong className="font-mono tabular-nums">39</strong> gaps and draws seven
                      dependency diagrams. Three of the capped run&rsquo;s four reports were cut at
                      15,000 characters.
                    </li>
                    <li>
                      We checked four of the full-window findings against the source and all four
                      hold. In one,{' '}
                      <code className="font-mono text-xs bg-surface px-1.5 py-0.5 border border-border break-all">
                        api/routers/_llm_helpers.py
                      </code>{' '}
                      repeats the 58 lines of{' '}
                      <code className="font-mono text-xs bg-surface px-1.5 py-0.5 border border-border break-all">
                        services/pipeline/_model_resolution.py
                      </code>{' '}
                      and nothing imports it. In another, four roadmap mutations skip the
                      per-project lock that{' '}
                      <code className="font-mono text-xs bg-surface px-1.5 py-0.5 border border-border">
                        update_node
                      </code>{' '}
                      takes.
                    </li>
                  </ul>
                  <p className="border-l-2 border-text-muted pl-4 py-1 font-sans text-sm text-text-muted leading-relaxed">
                    Disclosure: one run per configuration, so run-to-run variance is not separated
                    from the window&rsquo;s effect. Some measures favour the capped run. Its audit
                    cites fewer file paths and more of them resolve (98.5% against 93.3%), and its
                    build took 104 minutes against 210.
                  </p>
                </div>
              )}

              {/* Clickable Fracture-Beam Stage */}
              <div className="border border-border bg-surface p-5 mb-6 space-y-3">
                <div className="flex flex-wrap items-baseline justify-between gap-2 pb-3 border-b border-border/60 font-mono text-xs text-text-muted">
                  <span>Select a window to see the parameters SourcePrep derives from it</span>
                  <span>
                    Source to read: est. {scope.core_scope.est_millions}M tok (
                    {fmtInt.format(scope.core_scope.files)} files)
                  </span>
                </div>

                {sortedLadder.map((tier, idx) => {
                  const isActive = idx === activeTierIdx;
                  const isSubq = tier.label.includes('4M');
                  const passes = Math.max(1, tier.core_passes_needed);
                  const fillScale = isSubq
                    ? Math.min(1, Math.max(0.04, scope.core_scope.est_tokens / tier.input_budget))
                    : 1;
                  const cutWidthPx = passes >= 16 ? 2 : 7;

                  return (
                    <button
                      key={tier.label}
                      type="button"
                      onClick={() => setActiveTierIdx(idx)}
                      aria-pressed={isActive}
                      className={`block w-full text-left border p-4 transition-colors ${
                        isActive
                          ? 'border-primary bg-primary/[0.06]'
                          : 'border-border bg-background hover:border-primary/60'
                      }`}
                    >
                      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-2.5">
                        <span
                          className={`font-sans text-sm font-semibold ${
                            isActive ? 'text-primary' : 'text-text'
                          }`}
                        >
                          {tier.label}
                        </span>
                        <span
                          className={`font-mono text-xs font-semibold tabular-nums ${
                            isActive ? 'text-primary' : 'text-text-muted'
                          }`}
                        >
                          {passes === 1 ? 'fits in 1 request' : `needs ${passes} requests`} &middot;{' '}
                          {fmtTokens(tier.input_budget)} input budget
                        </span>
                      </div>

                      <div
                        className="relative h-3 w-full bg-border/30 overflow-hidden"
                        role="img"
                        aria-label={`${tier.label}: ${passes} ${passes === 1 ? 'request' : 'requests'}`}
                      >
                        <div
                          className={`h-full w-full origin-left ${
                            isSubq ? 'bg-primary' : 'bg-text-muted/70'
                          }`}
                          style={{
                            transform: `scaleX(${fillScale.toFixed(3)})`,
                            transition: prefersReducedMotion
                              ? 'none'
                              : 'transform 420ms cubic-bezier(0.16, 1, 0.3, 1)',
                          }}
                        />
                        {passes > 1 &&
                          Array.from({ length: passes - 1 }, (_, cutIdx) => {
                            const leftPct = ((cutIdx + 1) / passes) * 100;
                            return (
                              <span
                                key={cutIdx}
                                aria-hidden="true"
                                className={`pointer-events-none absolute inset-y-0 -translate-x-1/2 ${
                                  isActive ? 'bg-background' : 'bg-surface'
                                }`}
                                style={{
                                  left: `${leftPct.toFixed(3)}%`,
                                  width: `${cutWidthPx}px`,
                                }}
                              />
                            );
                          })}
                      </div>

                      <p className="mt-2 font-sans text-xs text-text-muted">
                        {tier.augmenter_visibility} &middot; {tier.group_max_size}-file group cap
                      </p>
                    </button>
                  );
                })}
              </div>

              {/* ARIA Tablist + Spec Panel */}
              <div>
                <div
                  role="tablist"
                  aria-label="Context window specifications"
                  className="flex overflow-x-auto border-b border-border gap-1"
                >
                  {sortedLadder.map((tier, idx) => {
                    const selected = idx === activeTierIdx;
                    return (
                      <button
                        key={tier.label}
                        ref={(el) => {
                          ladderTabRefs.current[idx] = el;
                        }}
                        type="button"
                        role="tab"
                        id={`tab-ladder-${idx}`}
                        aria-selected={selected}
                        aria-controls={`panel-ladder-${idx}`}
                        onClick={() => setActiveTierIdx(idx)}
                        onKeyDown={(e) => handleLadderKeyDown(e, idx)}
                        className={`relative flex-none px-4 py-3 text-sm whitespace-nowrap transition-colors ${
                          selected
                            ? 'text-primary font-semibold after:content-[""] after:absolute after:inset-x-0 after:bottom-0 after:border-b-2 after:border-primary'
                            : 'text-text-muted hover:text-text font-medium'
                        }`}
                      >
                        {tier.label}
                      </button>
                    );
                  })}
                </div>

                {activeTier && (
                  <div
                    role="tabpanel"
                    id={`panel-ladder-${activeTierIdx}`}
                    aria-labelledby={`tab-ladder-${activeTierIdx}`}
                    tabIndex={0}
                    className="border border-t-0 border-border bg-surface p-5"
                  >
                    <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                      <div>
                        <dt className="text-xs text-text-muted mb-1">Context window / input budget</dt>
                        <dd className="font-mono text-sm font-semibold text-text tabular-nums">
                          {fmtInt.format(activeTier.context_window)} /{' '}
                          {fmtInt.format(activeTier.input_budget)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-xs text-text-muted mb-1">
                          Requests to read {scope.core_scope.est_millions}M tokens of source
                        </dt>
                        <dd className="font-mono text-sm font-semibold text-text tabular-nums">
                          {activeTier.core_passes_needed}{' '}
                          {activeTier.core_passes_needed === 1 ? 'request' : 'requests'}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-xs text-text-muted mb-1">
                          Catalogue file depth (augmenter.py)
                        </dt>
                        <dd className="font-mono text-sm font-semibold text-text">
                          {activeTier.augmenter_visibility}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-xs text-text-muted mb-1">Group reasoning cap</dt>
                        <dd className="font-mono text-sm font-semibold text-text tabular-nums">
                          {activeTier.group_max_size} files / {activeTier.group_summary_chars} chars
                        </dd>
                      </div>
                    </dl>
                  </div>
                )}
              </div>
            </div>
          </div>
        </section>

        {/* Chapter 2: Why a compiler (4M context per question vs per build) */}
        <section id="architecture" className="scroll-mt-14 border-b border-border py-16 md:py-20">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                02 · ARCHITECTURE
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                Why SourcePrep Spends the Window at Build Time
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-5">
                A 4M prompt per developer question is slow, and it is billed on every turn.
                SourcePrep sends the repository through Savant once per build and stores what Savant
                concluded. Each later agent query reads that result from local SQLite, so one
                build&rsquo;s reasoning reaches every coding client a team runs.
              </p>
              <div className="flex flex-col gap-2 font-mono text-xs border-t border-border/50 pt-4">
                <a
                  href={`${DOCS_URL}/how-it-works/code-graph`}
                  className="inline-flex items-center gap-1 text-primary hover:underline underline-offset-4"
                >
                  Code Graph docs <ArrowRight className="w-3 h-3" />
                </a>
                <a
                  href={`${DOCS_URL}/mcp`}
                  className="inline-flex items-center gap-1 text-primary hover:underline underline-offset-4"
                >
                  MCP Tooling docs <ArrowRight className="w-3 h-3" />
                </a>
                <Link
                  href="/research#compression"
                  className="inline-flex items-center gap-1 text-primary hover:underline underline-offset-4"
                >
                  Compression &amp; LOD research <ArrowRight className="w-3 h-3" />
                </Link>
              </div>
            </div>

            <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-10 space-y-6">
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <div className="border border-border bg-surface p-5">
                  <span className="block font-mono text-xs font-semibold text-primary mb-2">
                    Phase 1 &middot; AST + ONNX
                  </span>
                  <h3 className="font-heading text-lg font-semibold text-text mb-2">
                    Structure First
                  </h3>
                  <p className="font-sans text-sm text-text-muted leading-relaxed">
                    Rust Tree-sitter AST, call/import graph, and local ONNX embeddings build the
                    dependency skeleton with zero LLM tokens.
                  </p>
                </div>

                <div className="border border-primary bg-primary/[0.06] p-5">
                  <span className="block font-mono text-xs font-semibold text-primary mb-2">
                    Phase 2 &middot; Savant 4M
                  </span>
                  <h3 className="font-heading text-lg font-semibold text-text mb-2">
                    Whole-Repository Reasoning
                  </h3>
                  <p className="font-sans text-sm text-text-muted leading-relaxed">
                    Seven of the build&rsquo;s 15 stages run on Savant: enrichment, group reasoning,
                    clustering, deepening, atlas, concepts and the audit. A token-and-concurrency
                    scheduler and{' '}
                    <code className="font-mono text-xs text-text bg-background px-1 py-0.5 border border-border">
                      PrefixCacheGate
                    </code>{' '}
                    pace the requests.
                  </p>
                </div>

                <div className="border border-border bg-surface p-5">
                  <span className="block font-mono text-xs font-semibold text-primary mb-2">
                    Phase 3 &middot; Local SQLite MCP
                  </span>
                  <h3 className="font-heading text-lg font-semibold text-text mb-2">
                    Local Agent Serving
                  </h3>
                  <p className="font-sans text-sm text-text-muted leading-relaxed">
                    Compiled Atlas, design concepts, and structural audits stay local in SQLite for
                    every agent query over stdio or HTTP MCP.
                  </p>
                </div>
              </div>

              <div className="overflow-x-auto border border-border">
                <table className="w-full border-collapse text-left text-sm">
                  <thead>
                    <tr className="bg-surface border-b border-border text-xs font-semibold text-text-muted">
                      <th scope="col" className="px-4 py-3.5 w-1/4">
                        Dimension
                      </th>
                      <th scope="col" className="px-4 py-3.5 w-[37.5%]">
                        4M context per question
                      </th>
                      <th scope="col" className="px-4 py-3.5 w-[37.5%]">
                        4M context per build (SourcePrep)
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    <tr>
                      <th scope="row" className="px-4 py-3.5 font-semibold text-text align-top">
                        Cost of 100 agent queries
                      </th>
                      <td className="px-4 py-3.5 text-text-muted align-top">
                        100 multi-million-token prompts
                      </td>
                      <td className="px-4 py-3.5 text-text bg-primary/[0.03] align-top">
                        One build (<strong>${subqTotals.cost_usd.toFixed(2)}</strong> of Savant
                        {telemetryRun.files_indexed
                          ? ` on ${fmtInt.format(telemetryRun.files_indexed)} files`
                          : ''}
                        ). MCP lookups after it spend no Savant tokens
                      </td>
                    </tr>
                    <tr>
                      <th scope="row" className="px-4 py-3.5 font-semibold text-text align-top">
                        Who gets the result
                      </th>
                      <td className="px-4 py-3.5 text-text-muted align-top">
                        The one session that asked
                      </td>
                      <td className="px-4 py-3.5 text-text bg-primary/[0.03] align-top">
                        Any MCP client, at whatever window its own model has: Claude Code, Cursor, VS Code,
                        Windsurf, Gemini CLI
                      </td>
                    </tr>
                    <tr>
                      <th scope="row" className="px-4 py-3.5 font-semibold text-text align-top">
                        SubQ rate limits
                      </th>
                      <td className="px-4 py-3.5 text-text-muted align-top">
                        Every open session draws on the same 10 concurrent requests and 5M input tokens a
                        minute
                      </td>
                      <td className="px-4 py-3.5 text-text bg-primary/[0.03] align-top">
                        A scheduler holds the build inside both limits and lowers its concurrency when the
                        API returns a 429
                      </td>
                    </tr>
                    <tr>
                      <th scope="row" className="px-4 py-3.5 font-semibold text-text align-top">
                        What persists
                      </th>
                      <td className="px-4 py-3.5 text-text-muted align-top">
                        The answer, until the session closes
                      </td>
                      <td className="px-4 py-3.5 text-text bg-primary/[0.03] align-top">
                        Concepts with file anchors, an audit, antibodies and a blast-radius graph in local
                        SQLite
                      </td>
                    </tr>
                    <tr>
                      <th scope="row" className="px-4 py-3.5 font-semibold text-text align-top">
                        When input exceeds the budget
                      </th>
                      <td className="px-4 py-3.5 text-text-muted align-top">
                        Someone cuts the prompt, by hand or by retrieval
                      </td>
                      <td className="px-4 py-3.5 text-text bg-primary/[0.03] align-top">
                        Packing is derived from the window, and an enrichment or group-reasoning answer that
                        comes back cut is requested again
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </section>

        {/* Chapter 3: 2D Pacing & Prefix Cache Telemetry */}
        <section id="telemetry" className="scroll-mt-14 border-b border-border py-16 md:py-20">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                03 · TELEMETRY
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                Savant Usage, Stage by Stage
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-5">
                Per-stage usage from the{' '}
                {flagshipRun ? 'SourcePrep' : data.frozen_benchmark.repo_label} build, with{' '}
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  subq-savant-1.4
                </code>{' '}
                in the Deep reasoning slot.
                {flagshipRun
                  ? ' The audit sends one shared prefix four times, and three of those sends read 2.34M tokens from Savant\u2019s prefix cache.'
                  : ''}
              </p>

              <div className="border border-border bg-surface p-4">
                <h3 className="font-sans text-xs font-semibold text-text mb-3">
                  SubQ limits the scheduler enforces
                </h3>
                <dl className="space-y-2 text-xs">
                  <div className="flex justify-between gap-2">
                    <dt className="text-text-muted">Concurrent requests</dt>
                    <dd className="font-mono font-semibold text-text">10 max</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-text-muted">Concurrent input</dt>
                    <dd className="font-mono font-semibold text-text tabular-nums">5,000,000 tok</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-text-muted">60s input TPM</dt>
                    <dd className="font-mono font-semibold text-text tabular-nums">5,000,000 tok</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-text-muted">Leader cache gate</dt>
                    <dd className="font-mono font-semibold text-text">PrefixCacheGate</dd>
                  </div>
                </dl>
              </div>
            </div>

            <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-10">
              <div className="overflow-x-auto border border-border">
                <table className="w-full border-collapse text-left text-xs sm:text-sm">
                  <thead>
                    <tr className="bg-surface border-b border-border text-xs font-semibold text-text-muted">
                      <th scope="col" className="px-3 py-2.5 whitespace-nowrap">Stage</th>
                      <th scope="col" className="px-3 py-2.5 whitespace-nowrap">Model</th>
                      <th scope="col" className="px-3 py-2.5 text-right whitespace-nowrap">Calls</th>
                      <th scope="col" className="px-3 py-2.5 text-right whitespace-nowrap">Input tok</th>
                      <th scope="col" className="px-3 py-2.5 text-right whitespace-nowrap">Cached</th>
                      <th scope="col" className="px-3 py-2.5 text-right whitespace-nowrap">Output (Reason)</th>
                      <th scope="col" className="px-3 py-2.5 text-right whitespace-nowrap">Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/50">
                    {telemetryRun.stages.map((st, idx) => (
                      <tr key={`${st.stage}-${st.model}-${idx}`}>
                        <td
                          className={`px-3 py-2.5 whitespace-nowrap ${
                            st.is_subq ? 'font-semibold text-primary' : 'text-text'
                          }`}
                        >
                          {st.stage}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-xs text-text-muted whitespace-nowrap">
                          {st.model}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                          {fmtInt.format(st.calls)}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                          {fmtInt.format(st.prompt_tokens)}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                          {fmtInt.format(st.cached_tokens)} ({st.cache_hit_pct}%)
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                          {fmtInt.format(st.completion_tokens)} ({fmtInt.format(st.reasoning_tokens)})
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                          {st.cost_usd > 0 ? `$${st.cost_usd.toFixed(4)}` : 'plan'}
                        </td>
                      </tr>
                    ))}
                    <tr className="bg-surface border-t border-border font-semibold">
                      <td className="px-3 py-2.5 whitespace-nowrap">SubQ Savant subtotal</td>
                      <td className="px-3 py-2.5 font-mono text-xs whitespace-nowrap">subq-savant-1.4</td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(subqTotals.calls)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(subqTotals.prompt_tokens)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(subqTotals.cached_tokens)} ({subqTotals.cache_hit_pct}%)
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(subqTotals.completion_tokens)} (
                        {fmtInt.format(subqTotals.reasoning_tokens)})
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        ${subqTotals.cost_usd.toFixed(4)}
                      </td>
                    </tr>
                    <tr className="bg-surface border-t border-border/60 font-semibold">
                      <td className="px-3 py-2.5 whitespace-nowrap">All slots combined</td>
                      <td className="px-3 py-2.5 font-mono text-xs whitespace-nowrap">4 slots</td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(allTotals.calls)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(allTotals.prompt_tokens)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(allTotals.cached_tokens)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        {fmtInt.format(allTotals.completion_tokens)} (
                        {fmtInt.format(allTotals.reasoning_tokens)})
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums whitespace-nowrap">
                        ${subqTotals.cost_usd.toFixed(4)} + flat plan
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <p className="mt-3 mb-6 font-sans text-xs text-text-muted">
                {flagshipRun
                  ? `Wall time: ${telemetryRun.wall_minutes} min · ${fmtInt.format(subqTotals.calls)} Savant requests · Zero-output stages: ${telemetryRun.zero_output_stages.length}. The other model slots ran on a flat-rate plan, so their cost reads "plan".`
                  : `Wall time: ${telemetryRun.wall_minutes} min · 429 rate-limit rejections: ${telemetryRun.rate_limit_429_count} · Zero-output stages: ${telemetryRun.zero_output_stages.length}. Note: 3 streams stopped at legacy character caps had no usage record.`}
              </p>

              <div className="border-t border-border/60 pt-5 space-y-3">
                <div className="flex flex-wrap gap-6 text-xs text-text-muted mb-1">
                  <span className="inline-flex items-center gap-2">
                    <span className="inline-block w-3 h-3 bg-primary" aria-hidden="true" />
                    Cached prefix reads ($0.01 / 1M)
                  </span>
                  <span className="inline-flex items-center gap-2">
                    <span className="inline-block w-3 h-3 bg-border" aria-hidden="true" />
                    Uncached input ($0.10 / 1M)
                  </span>
                </div>

                {subqStages.map((s) => (
                  <div
                    key={s.stage}
                    className="grid grid-cols-[120px_minmax(0,1fr)_56px] sm:grid-cols-[150px_minmax(0,1fr)_64px] items-center gap-3"
                  >
                    <span className="text-sm font-medium text-text truncate">{s.stage}</span>
                    <div
                      className="h-3 bg-border/60"
                      role="img"
                      aria-label={`${s.stage}: ${s.cache_hit_pct}% cached`}
                    >
                      <div className="h-full bg-primary" style={{ width: `${s.cache_hit_pct}%` }} />
                    </div>
                    <span className="text-right font-mono text-xs font-semibold tabular-nums text-text">
                      {s.cache_hit_pct}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Chapter 4: Compiled Output Explorer */}
        <section id="artifacts" className="scroll-mt-14 border-b border-border py-16 md:py-20">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                04 · COMPILED ARTIFACTS
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                What an Agent Reads Instead of the Repository
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-4">
                A build&rsquo;s output is what coding agents query. These artifacts come from an
                earlier Savant build of a 108-file repository: its atlas, its verified concepts, its
                audit findings and the MCP payloads an agent receives.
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
                aria-label="Compiled artifact views"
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
                  <dl className="border border-border divide-y divide-border/60 bg-background">
                    {atlasSections.map((sec) => (
                      <div
                        key={sec.label}
                        className="grid grid-cols-1 md:grid-cols-[165px_minmax(0,1fr)] gap-2 md:gap-4 p-4"
                      >
                        <dt className="font-mono text-xs font-bold text-primary pt-0.5">
                          {sec.label}
                        </dt>
                        <dd className="font-sans text-sm leading-relaxed text-text">{sec.body}</dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <div className="border border-border p-4 text-sm leading-relaxed whitespace-pre-wrap">
                    {data.artifacts.atlas.content}
                  </div>
                )}
              </div>

              {/* Verified Concepts */}
              <div
                role="tabpanel"
                id="panel-art-concepts"
                aria-labelledby="tab-art-concepts"
                hidden={activeArtifactTab !== 'concepts'}
                tabIndex={activeArtifactTab === 'concepts' ? 0 : undefined}
                className="pt-5 min-w-0"
              >
                <div className="grid grid-cols-1 gap-3.5">
                  {data.artifacts.concepts.map((c) => (
                    <article key={c.title} className="border border-border bg-background p-5 min-w-0">
                      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-2">
                        <h3 className="font-heading text-base font-semibold text-text">{c.title}</h3>
                        <span className="font-mono text-xs px-2 py-0.5 border border-border bg-surface text-text-muted">
                          {c.category} &middot; conf {c.confidence ?? 'n/a'}
                        </span>
                      </div>
                      <p className="font-sans text-sm text-text-muted leading-relaxed mb-3">
                        {c.content}
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {c.anchors.map((a, idx) => (
                          <span
                            key={`${a.file}-${idx}`}
                            className="font-mono text-xs px-2 py-0.5 bg-primary/10 text-primary"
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

              {/* Audit Findings */}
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
                    Warnings:{' '}
                    <strong>{fmtInt.format(data.artifacts.audit.severity_counts.warning || 0)}</strong>
                  </span>
                  <span>
                    Info:{' '}
                    <strong>{fmtInt.format(data.artifacts.audit.severity_counts.info || 0)}</strong>
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-3.5">
                  {data.artifacts.audit.findings.map((f) => (
                    <article key={f.title} className="border border-border bg-background p-5 min-w-0">
                      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-2">
                        <h3 className="font-heading text-base font-semibold text-text">{f.title}</h3>
                        <span
                          className={`font-mono text-xs px-2 py-0.5 border ${
                            f.severity === 'warning'
                              ? 'border-warning/60 bg-warning/10 text-warning'
                              : 'border-border bg-surface text-text-muted'
                          }`}
                        >
                          {f.severity} &middot; {f.analyzer}
                        </span>
                      </div>
                      <p className="font-sans text-sm text-text-muted leading-relaxed mb-3">
                        {f.description}
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {f.file_paths.map((fp) => (
                          <span
                            key={fp}
                            className="font-mono text-xs px-2 py-0.5 bg-primary/10 text-primary"
                          >
                            {fp}
                          </span>
                        ))}
                      </div>
                    </article>
                  ))}
                </div>
              </div>

              {/* MCP Tool Payloads */}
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

        {/* Chapter 5: Blind Audit & Pipeline Fixes */}
        <section id="blind-eval" className="scroll-mt-14 border-b border-border py-16 md:py-20">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                05 · BLIND REVIEW
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                Blind Review, and What Savant Made Us Fix
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                Before the 4M run we built a 108-file repository on Savant and on a baseline model.
                Two reviewers graded {fmtInt.format(data.blind_eval.total_statements_checked)}{' '}
                statements against the source with the labels swapped and the model names removed.
                Reading Savant&rsquo;s output that closely exposed five defects in our own pipeline.
              </p>
            </div>

            <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-10">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-5">
                <div className="border border-border bg-surface p-5">
                  <h3 className="font-sans text-sm font-semibold text-text mb-2">
                    Reviewer 1 ({data.blind_eval.reviewer_1.model})
                  </h3>
                  <p className="text-sm text-text-muted mb-1">
                    Overall: <strong className="text-text">{data.blind_eval.reviewer_1.overall_subq} SubQ</strong>{' '}
                    / {data.blind_eval.reviewer_1.overall_baseline} baseline /{' '}
                    {data.blind_eval.reviewer_1.overall_equal} equal
                  </p>
                  <p className="text-sm text-text-muted">
                    Wrong statements:{' '}
                    <strong className="text-text">
                      {data.blind_eval.reviewer_1.subq_wrong_rate_pct}%
                    </strong>{' '}
                    ({data.blind_eval.reviewer_1.subq_checked} checked) vs{' '}
                    {data.blind_eval.reviewer_1.baseline_wrong_rate_pct}% (
                    {data.blind_eval.reviewer_1.baseline_checked})
                  </p>
                </div>

                <div className="border border-border bg-surface p-5">
                  <h3 className="font-sans text-sm font-semibold text-text mb-2">
                    Reviewer 2 ({data.blind_eval.reviewer_2.model})
                  </h3>
                  <p className="text-sm text-text-muted mb-1">
                    Overall: <strong className="text-text">{data.blind_eval.reviewer_2.overall_subq} SubQ</strong>{' '}
                    / {data.blind_eval.reviewer_2.overall_baseline} baseline /{' '}
                    {data.blind_eval.reviewer_2.overall_equal} equal
                  </p>
                  <p className="text-sm text-text-muted">
                    Wrong statements:{' '}
                    <strong className="text-text">
                      {data.blind_eval.reviewer_2.subq_wrong_rate_pct}%
                    </strong>{' '}
                    ({data.blind_eval.reviewer_2.subq_checked} checked) vs{' '}
                    {data.blind_eval.reviewer_2.baseline_wrong_rate_pct}% (
                    {data.blind_eval.reviewer_2.baseline_checked})
                  </p>
                </div>

                <div className="border border-border bg-surface p-5">
                  <h3 className="font-sans text-sm font-semibold text-text mb-2">
                    Inter-reviewer agreement
                  </h3>
                  <p className="text-sm text-text-muted mb-1">
                    <strong className="text-text">{data.blind_eval.agreement_overall}</strong> items
                    agreed overall (zero opposite winners)
                  </p>
                  <p className="text-sm text-text-muted">
                    {fmtInt.format(data.blind_eval.total_statements_checked)} total statements audited
                    against raw source files.
                  </p>
                </div>
              </div>

              <p className="border-l-2 border-text-muted pl-4 py-1 mb-6 font-sans text-sm text-text-muted leading-relaxed">
                Methodological disclosure: {data.blind_eval.confound_disclosure}
              </p>

              <h3 className="font-heading text-lg font-medium text-text mb-3">
                Five SourcePrep defects the Savant comparison exposed, with the commits that fixed
                them
              </h3>
              <ol className="list-decimal pl-5 space-y-2.5 text-sm text-text">
                {data.blind_eval.fixes_triggered.map((fx) => (
                  <li key={fx.commit}>
                    <code className="font-mono text-xs bg-surface px-1.5 py-0.5 border border-border mr-1.5">
                      {fx.commit}
                    </code>
                    <strong>{fx.title}</strong>: {fx.detail}
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        {/* Chapter 6: Reproduce & Explore Docs + Research */}
        <section id="reproduce" className="scroll-mt-14 py-16 md:py-20">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                06 · REPRODUCE &amp; LINKS
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                Reproduce the Build
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                SourcePrep is Apache-2.0. Add the Subquadratic endpoint, put{' '}
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  subq-savant-1.4
                </code>{' '}
                in the Deep reasoning slot and run a build. Any MCP client can then query the
                result.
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

              {/* Closing Docs + Research Navigation Band (matching compare/page.tsx) */}
              <aside className="mt-10 pt-8 border-t border-border flex flex-col sm:flex-row sm:items-center sm:justify-between gap-6">
                <p className="font-sans text-sm text-text-muted leading-relaxed max-w-xl">
                  Explore the long-context retrieval, LOD compression, and Tree-sitter papers behind
                  SourcePrep, or follow the MCP quickstart documentation to run it locally.
                </p>
                <div className="flex flex-wrap gap-3 shrink-0">
                  <Link
                    href="/research"
                    className="inline-flex items-center gap-2 rounded-none border border-border px-4 py-2.5 text-sm font-medium text-text hover:bg-surface hover:border-primary transition-colors"
                  >
                    Read the Research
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
                </div>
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
