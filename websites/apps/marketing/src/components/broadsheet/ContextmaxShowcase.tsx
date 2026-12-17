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
}

interface RunCapture {
  project_name?: string;
  wall_minutes: number;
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

const EXPORTER_SNIPPET = `python3 tools/p155_contextmax_export.py --sourceprep-scope-report`;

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
  const subqTotals = data.frozen_benchmark.subq_run.subq_totals;
  const allTotals = data.frozen_benchmark.subq_run.all_totals;
  const grounding = data.frozen_benchmark.grounding_comparison;

  const clusteringStage = data.frozen_benchmark.subq_run.stages.find(
    (s) => s.stage === 'clustering' && s.is_subq,
  );
  const auditStage = data.frozen_benchmark.subq_run.stages.find(
    (s) => s.stage === 'audit' && s.is_subq,
  );
  const clusterCachePct = clusteringStage ? clusteringStage.cache_hit_pct : subqTotals.cache_hit_pct;
  const auditCachePct = auditStage ? auditStage.cache_hit_pct : subqTotals.cache_hit_pct;

  const activeTier = sortedLadder[activeTierIdx] ?? sortedLadder[0];
  const atlasSections = parseAtlasSections(data.artifacts.atlas.content);
  const subqStages = data.frozen_benchmark.subq_run.stages.filter(
    (s) => s.is_subq && s.prompt_tokens > 0,
  );
  const flagshipComplete =
    data.flagship?.status === 'complete' && Boolean(data.flagship.subq_run);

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
                className="font-heading text-4xl sm:text-5xl lg:text-6xl font-medium tracking-tight text-text leading-[1.08] mb-6"
              >
                Compile 3.5M tokens once in SubQ Savant. Query locally over MCP.
              </h1>
              <p className="font-sans text-lg md:text-xl text-text-muted leading-relaxed max-w-2xl mb-8">
                Long-context coding agents usually re-send megabytes of source code on every chat
                turn. SourcePrep runs one 15-stage compilation pass across Rust Tree-sitter
                structure, local ONNX embeddings, and{' '}
                <code className="font-mono text-[0.9em] text-text bg-surface px-1.5 py-0.5 border border-border">
                  subq-savant-1.4
                </code>
                , then serves grounded answers, blast radius, and verified design concepts locally
                over MCP without re-sending the repository.
              </p>

              <div className="flex flex-wrap items-center gap-3 mb-8">
                <a
                  href="#artifacts"
                  className="inline-flex items-center gap-2 rounded-none bg-primary px-4 py-2.5 text-sm font-semibold text-background hover:bg-primary-hover transition-colors whitespace-nowrap"
                >
                  Inspect Output <ArrowRight className="w-4 h-4" />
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
                  Works locally over MCP with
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
              aria-label="Verified benchmark ledger"
              className="col-span-12 lg:col-span-5 min-w-0 lg:border-l lg:border-border lg:pl-8"
            >
              <div className="border border-border bg-surface p-6">
                <h2 className="font-heading text-xl font-medium text-text mb-1">
                  Verified Benchmark Ledger
                </h2>
                <p className="text-xs text-text-muted mb-5">
                  {data.frozen_benchmark.repo_label} &middot; {subqTotals.calls} SubQ calls +{' '}
                  {scope.core_scope.est_millions}M live target
                </p>

                <dl className="divide-y divide-border border-t border-border">
                  <div className="flex items-baseline justify-between gap-4 py-3">
                    <dt className="text-xs text-text-muted">Savant context window</dt>
                    <dd className="font-mono text-sm font-bold text-primary tabular-nums whitespace-nowrap">
                      {fmtInt.format(data.meta.context_window)} tok
                    </dd>
                  </div>
                  <div className="flex items-baseline justify-between gap-4 py-3">
                    <dt className="text-xs text-text-muted">
                      SourcePrep live core ({fmtInt.format(scope.core_scope.files)} files)
                    </dt>
                    <dd className="font-mono text-sm font-bold text-primary tabular-nums whitespace-nowrap">
                      {scope.core_scope.est_millions}M tok &rarr; 1 pass
                    </dd>
                  </div>
                  <div className="flex items-baseline justify-between gap-4 py-3">
                    <dt className="text-xs text-text-muted">Full 15-stage SubQ build (0.8M frozen)</dt>
                    <dd className="font-mono text-sm font-bold text-primary tabular-nums whitespace-nowrap">
                      ${subqTotals.cost_usd.toFixed(2)} ({data.frozen_benchmark.subq_run.rate_limit_429_count} HTTP 429s)
                    </dd>
                  </div>
                  <div className="flex items-baseline justify-between gap-4 py-3">
                    <dt className="text-xs text-text-muted">Prefix cache reuse (clustering / audit)</dt>
                    <dd className="font-mono text-sm font-bold text-primary tabular-nums whitespace-nowrap">
                      {clusterCachePct}% / {auditCachePct}%
                    </dd>
                  </div>
                  <div className="flex items-baseline justify-between gap-4 py-3">
                    <dt className="text-xs text-text-muted">Audit cited-path existence</dt>
                    <dd className="font-mono text-sm font-bold text-primary tabular-nums whitespace-nowrap">
                      {grounding.audit_cited_path_accuracy_subq_pct}% (vs{' '}
                      {grounding.audit_cited_path_accuracy_baseline_pct}%)
                    </dd>
                  </div>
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
                <span className="text-primary/80 mr-1.5">01</span>4M Fracture
              </a>
              <a href="#architecture" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">02</span>Compile vs Chat
              </a>
              <a href="#telemetry" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">03</span>Telemetry
              </a>
              <a href="#artifacts" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">04</span>Compiled Output
              </a>
              <a href="#blind-eval" className="hover:text-primary transition-colors">
                <span className="text-primary/80 mr-1.5">05</span>Blind Audit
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
                Why 4M Eliminates Chunk Fractures
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-4">
                SourcePrep derives every stage&rsquo;s input budget, file-read depth, and batch
                packing directly from the resolved model window in{' '}
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  prompt_budget.py
                </code>
                .
              </p>
              <p className="font-mono text-xs text-text-muted leading-relaxed mb-5">
                Live core scope: {fmtInt.format(scope.core_scope.files)} files,{' '}
                {scope.core_scope.megabytes} MB ({fmtTokens(scope.core_scope.est_tokens)} est. tok).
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
                      Verified 3.5M Capture
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 border-t border-border pt-4">
                    <div>
                      <strong className="block font-mono text-lg text-text tabular-nums">
                        {fmtTokens(data.flagship.subq_run.subq_totals.prompt_tokens)}
                      </strong>
                      <span className="text-xs text-text-muted">SubQ 4M input tokens</span>
                    </div>
                    <div>
                      <strong className="block font-mono text-lg text-text tabular-nums">
                        {data.flagship.subq_run.subq_totals.cache_hit_pct}%
                      </strong>
                      <span className="text-xs text-text-muted">Prefix cache hit rate</span>
                    </div>
                    <div>
                      <strong className="block font-mono text-lg text-text tabular-nums">
                        ${data.flagship.subq_run.subq_totals.cost_usd.toFixed(2)}
                      </strong>
                      <span className="text-xs text-text-muted">SubQ total run cost</span>
                    </div>
                    <div>
                      <strong className="block font-mono text-lg text-text tabular-nums">
                        {data.flagship.capped_run
                          ? `${fmtInt.format(data.flagship.capped_run.all_totals.calls)} calls`
                          : 'N/A'}
                      </strong>
                      <span className="text-xs text-text-muted">128K capped control</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Clickable Fracture-Beam Stage */}
              <div className="border border-border bg-surface p-5 mb-6 space-y-3">
                <div className="flex flex-wrap items-baseline justify-between gap-2 pb-3 border-b border-border/60 font-mono text-xs text-text-muted">
                  <span>Click any window tier to inspect full compiler parameters</span>
                  <span>
                    Target: {scope.core_scope.est_millions}M tok (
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
                          {passes} {passes === 1 ? 'unbroken pass' : 'fractured passes'} &middot;{' '}
                          {fmtTokens(tier.input_budget)} budget
                        </span>
                      </div>

                      <div
                        className="relative h-3 w-full bg-border/30 overflow-hidden"
                        role="img"
                        aria-label={`${tier.label}: ${passes} ${passes === 1 ? 'pass' : 'passes'}`}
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
                          Passes for {scope.core_scope.est_millions}M core repo
                        </dt>
                        <dd className="font-mono text-sm font-semibold text-text tabular-nums">
                          {activeTier.core_passes_needed}{' '}
                          {activeTier.core_passes_needed === 1 ? 'single pass' : 'chunked passes'}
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

        {/* Chapter 2: Compile Once vs. Re-Sending 4M */}
        <section id="architecture" className="scroll-mt-14 border-b border-border py-16 md:py-20">
          <div className="grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-8 items-start">
            <div className="col-span-12 md:col-span-3 min-w-0">
              <span className="font-mono text-xs font-semibold uppercase tracking-widest text-primary block mb-3">
                02 · ARCHITECTURE
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                Compile Once vs. Re-Sending 4M
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-5">
                Raw chat wrappers burn a full multi-million-token prompt on every developer
                question and serialize behind single-tenant concurrency limits. Compiling into SQLite
                and vector graphs turns 4M sparse attention into shared team memory.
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
                    Phase 1 &mdash; AST + ONNX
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
                    Phase 2 &mdash; Savant 4M
                  </span>
                  <h3 className="font-heading text-lg font-semibold text-text mb-2">
                    Single-Pass Synthesis
                  </h3>
                  <p className="font-sans text-sm text-text-muted leading-relaxed">
                    15 enrichment stages run through SourcePrep&rsquo;s 2D token + concurrency
                    scheduler and{' '}
                    <code className="font-mono text-xs text-text bg-background px-1 py-0.5 border border-border">
                      PrefixCacheGate
                    </code>
                    .
                  </p>
                </div>

                <div className="border border-border bg-surface p-5">
                  <span className="block font-mono text-xs font-semibold text-primary mb-2">
                    Phase 3 &mdash; Local SQLite MCP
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
                        Raw 4M Chat Wrapper
                      </th>
                      <th scope="col" className="px-4 py-3.5 w-[37.5%]">
                        SourcePrep Epistemic Compiler
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    <tr>
                      <th scope="row" className="px-4 py-3.5 font-semibold text-text align-top">
                        Cost over 100 agent queries
                      </th>
                      <td className="px-4 py-3.5 text-text-muted align-top">
                        100 &times; multi-million-token turns billed per question
                      </td>
                      <td className="px-4 py-3.5 text-text bg-primary/[0.03] align-top">
                        One compiled pass (<strong>${subqTotals.cost_usd.toFixed(2)}</strong> on
                        0.8M frozen); subsequent MCP lookups spend 0 Savant tokens
                      </td>
                    </tr>
                    <tr>
                      <th scope="row" className="px-4 py-3.5 font-semibold text-text align-top">
                        Org concurrency limits
                      </th>
                      <td className="px-4 py-3.5 text-text-muted align-top">
                        10 concurrent requests / 5M active input tokens stall simultaneous chats
                      </td>
                      <td className="px-4 py-3.5 text-text bg-primary/[0.03] align-top">
                        2D scheduler paces background compilation; N concurrent coding agents read
                        local SQLite without API calls
                      </td>
                    </tr>
                    <tr>
                      <th scope="row" className="px-4 py-3.5 font-semibold text-text align-top">
                        Architectural continuity
                      </th>
                      <td className="px-4 py-3.5 text-text-muted align-top">
                        Insights evaporate when the chat session closes
                      </td>
                      <td className="px-4 py-3.5 text-text bg-primary/[0.03] align-top">
                        Verified concepts, file anchors, antibodies, and blast-radius graphs persist
                        across sessions and tools
                      </td>
                    </tr>
                    <tr>
                      <th scope="row" className="px-4 py-3.5 font-semibold text-text align-top">
                        Truncation behavior
                      </th>
                      <td className="px-4 py-3.5 text-text-muted align-top">
                        Silent file drops or ad-hoc grep slices when input exceeds budget
                      </td>
                      <td className="px-4 py-3.5 text-text bg-primary/[0.03] align-top">
                        Budget-derived packing with cut-answer retry and cited-path grounding
                        verified against disk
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
                2D Pacing &amp; Prefix Cache Telemetry
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-5">
                Per-stage token usage recorded on the frozen 108-file Labor Ethics build with{' '}
                <code className="font-mono text-xs text-text bg-surface px-1 py-0.5 border border-border">
                  subq-savant-1.4
                </code>{' '}
                in the Deep reasoning slot.
              </p>

              <div className="border border-border bg-surface p-4">
                <h3 className="font-sans text-xs font-semibold text-text mb-3">
                  SubQ 2D Scheduler Envelope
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
                    {data.frozen_benchmark.subq_run.stages.map((st, idx) => (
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
                Wall time: {data.frozen_benchmark.subq_run.wall_minutes} min &middot; 429 rate-limit
                rejections: {data.frozen_benchmark.subq_run.rate_limit_429_count} &middot; Zero-output
                stages: {data.frozen_benchmark.subq_run.zero_output_stages.length}. Note: 3 streams
                stopped at legacy character caps had no usage record.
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
                Compiled Output Explorer
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed mb-5">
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
                05 · ENGINEERING HONESTY
              </span>
              <h2 className="font-heading text-2xl lg:text-3xl font-medium text-text leading-tight mb-4">
                Blind Audit &amp; Bugs Fixed
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                Two blinded reviewers checked {fmtInt.format(data.blind_eval.total_statements_checked)}{' '}
                statements directly against frozen source files with X/Y labels swapped and model
                names stripped.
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
                Five pipeline defects caught by the SubQ comparison and fixed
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
                Run SourcePrep With SubQ Savant
              </h2>
              <p className="font-sans text-sm text-text-muted leading-relaxed">
                Point SourcePrep at the Subquadratic endpoint, compile the repository once, and
                connect any MCP coding client to query the local graph.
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
                  Reproduce or refresh benchmark JSON from raw Phase 155 captures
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
