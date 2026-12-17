"use client";

import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import {
  ENRICHMENT_REPO_PROFILES,
  ENRICHMENT_SCALING_META,
  type EnrichmentRepoProfile,
} from '@/config/contextVizData';

const STAGE_DWELL_MS = 6500;
const REDUCED_MOTION_DEFAULT_IDX = 2; // Multi-service product (~900 files · 4 vs 1 pass)

const QUARTER_CUTS = [25, 50, 75];
const NINTH_CUTS = [1, 2, 3, 4, 5, 6, 7, 8].map((k) => (k / 9) * 100);
const THIRD_CUTS = [100 / 3, 200 / 3];

function CrossResolveStack({
  activeIdx,
  reducedMotion,
  enterDelayMs = 140,
  className = '',
  renderItem,
}: {
  activeIdx: number;
  reducedMotion: boolean;
  enterDelayMs?: number;
  className?: string;
  renderItem: (profile: EnrichmentRepoProfile) => ReactNode;
}) {
  return (
    <div className={`grid ${className}`}>
      {ENRICHMENT_REPO_PROFILES.map((profile, idx) => {
        const isActive = idx === activeIdx;
        const stateCls = isActive ? 'opacity-100' : 'opacity-0 pointer-events-none select-none';

        return (
          <div
            key={profile.id}
            style={{
              gridArea: '1 / 1',
              transitionDuration: reducedMotion ? '0ms' : isActive ? '320ms' : '150ms',
              transitionDelay: !reducedMotion && isActive ? `${enterDelayMs}ms` : '0ms',
            }}
            aria-hidden={!isActive}
            className={`transition-opacity ease-out antialiased ${stateCls}`}
          >
            {renderItem(profile)}
          </div>
        );
      })}
    </div>
  );
}

function AnimatedPassRule({
  passes,
  windowFillPct,
  tone,
  reducedMotion,
  ariaLabel,
}: {
  passes: number;
  windowFillPct: number;
  tone: '1m' | '4m';
  reducedMotion: boolean;
  ariaLabel: string;
}) {
  const isFourMillion = tone === '4m';
  const fillScale = Math.max(0.02, Math.min(1, windowFillPct / 100));

  return (
    <div
      className={`relative w-full overflow-hidden rounded-none bg-border/25 ${
        isFourMillion ? 'h-1.5' : 'h-1'
      }`}
      role="img"
      aria-label={ariaLabel}
    >
      {/* Continuous GPU-scaled fill beam */}
      <div
        className={`h-full w-full origin-left rounded-none transition-transform ${
          isFourMillion ? 'bg-primary' : 'bg-text-muted/55'
        }`}
        style={{
          transform: `scaleX(${fillScale})`,
          transitionDuration: reducedMotion ? '0ms' : '620ms',
          transitionTimingFunction: 'cubic-bezier(0.16, 1, 0.3, 1)',
        }}
      />

      {/* Physical fracture cuts cleaving the beam into discrete pass segments */}
      {!isFourMillion &&
        QUARTER_CUTS.map((pct, i) => {
          const isOpen = passes === 4;
          return (
            <div
              key={`q-${pct}`}
              aria-hidden="true"
              className="pointer-events-none absolute inset-y-0 w-2.5 bg-background origin-center"
              style={{
                left: `${pct}%`,
                opacity: isOpen ? 1 : 0,
                transform: `translateX(-50%) scaleX(${isOpen ? 1 : 0})`,
                transitionProperty: 'transform, opacity',
                transitionDuration: reducedMotion ? '0ms' : '500ms',
                transitionTimingFunction: 'cubic-bezier(0.16, 1, 0.3, 1)',
                transitionDelay: !reducedMotion && isOpen ? `${i * 45}ms` : '0ms',
              }}
            />
          );
        })}

      {!isFourMillion &&
        NINTH_CUTS.map((pct, i) => {
          const isOpen = passes === 9;
          return (
            <div
              key={`n-${i}`}
              aria-hidden="true"
              className="pointer-events-none absolute inset-y-0 w-2 bg-background origin-center"
              style={{
                left: `${pct}%`,
                opacity: isOpen ? 1 : 0,
                transform: `translateX(-50%) scaleX(${isOpen ? 1 : 0})`,
                transitionProperty: 'transform, opacity',
                transitionDuration: reducedMotion ? '0ms' : '500ms',
                transitionTimingFunction: 'cubic-bezier(0.16, 1, 0.3, 1)',
                transitionDelay: !reducedMotion && isOpen ? `${i * 35}ms` : '0ms',
              }}
            />
          );
        })}

      {isFourMillion &&
        THIRD_CUTS.map((pct, i) => {
          const isOpen = passes === 3;
          return (
            <div
              key={`t-${i}`}
              aria-hidden="true"
              className="pointer-events-none absolute inset-y-0 w-3 bg-background origin-center"
              style={{
                left: `${pct}%`,
                opacity: isOpen ? 1 : 0,
                transform: `translateX(-50%) scaleX(${isOpen ? 1 : 0})`,
                transitionProperty: 'transform, opacity',
                transitionDuration: reducedMotion ? '0ms' : '500ms',
                transitionTimingFunction: 'cubic-bezier(0.16, 1, 0.3, 1)',
                transitionDelay: !reducedMotion && isOpen ? `${i * 60}ms` : '0ms',
              }}
            />
          );
        })}
    </div>
  );
}

export function EnrichmentScalingLedger() {
  const [activeIdx, setActiveIdx] = useState(0);
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  // Sync prefers-reduced-motion media query
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const apply = () => {
      const reduced = mq.matches;
      setPrefersReducedMotion(reduced);
      if (reduced) {
        setActiveIdx(REDUCED_MOTION_DEFAULT_IDX);
        setIsPaused(true);
      }
    };
    apply();
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, []);

  // Auto-advance interval loop (gated on prefers-reduced-motion and pause state)
  useEffect(() => {
    if (prefersReducedMotion || isPaused) return;
    const timer = window.setInterval(() => {
      setActiveIdx((prev) => (prev + 1) % ENRICHMENT_REPO_PROFILES.length);
    }, STAGE_DWELL_MS);
    return () => window.clearInterval(timer);
  }, [prefersReducedMotion, isPaused]);

  const handleSelectStage = (idx: number) => {
    setActiveIdx(idx);
    setIsPaused(true);
  };

  const handleTabKeyDown = (e: KeyboardEvent<HTMLButtonElement>, idx: number) => {
    const count = ENRICHMENT_REPO_PROFILES.length;
    let nextIdx: number | null = null;
    if (e.key === 'ArrowRight') nextIdx = (idx + 1) % count;
    else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + count) % count;
    else if (e.key === 'Home') nextIdx = 0;
    else if (e.key === 'End') nextIdx = count - 1;
    if (nextIdx === null) return;
    e.preventDefault();
    setActiveIdx(nextIdx);
    setIsPaused(true);
    tabRefs.current[nextIdx]?.focus();
  };

  const active = ENRICHMENT_REPO_PROFILES[activeIdx] ?? ENRICHMENT_REPO_PROFILES[0];

  return (
    <div
      className="border-t border-border broadsheet-beat-plate min-w-0 flex flex-col justify-center py-20 md:py-24"
      aria-label="Context scaling across 1M and 4M models with Swarm"
    >
      <div className="w-full min-w-0 grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-10 items-start">
      {/* Left Rail (cols 1–3): Kicker, Context, and Model Slots */}
      <div className="col-span-12 md:col-span-3 min-w-0 flex flex-col gap-8">
        <div>
          <span className="font-mono text-xs text-text-muted uppercase tracking-wider block mb-3 font-semibold">
            {ENRICHMENT_SCALING_META.kicker}
          </span>
          <p className="font-sans text-sm text-text-muted leading-relaxed">
            {ENRICHMENT_SCALING_META.lead}
          </p>
        </div>

        <div className="pt-6 border-t border-border/40 space-y-3.5">
          <span className="font-mono text-[11px] uppercase tracking-wider text-text-muted block">
            {ENRICHMENT_SCALING_META.modelStackTitle}
          </span>
          <dl className="space-y-3">
            {ENRICHMENT_SCALING_META.modelStack.map((item) => {
              const isFourMillion = item.slot === 'Deep 4M tier';
              return (
                <div key={item.slot}>
                  <dt className="font-sans text-xs text-text-muted mb-0.5">{item.slot}</dt>
                  <dd
                    className={`font-mono text-xs leading-snug ${
                      isFourMillion ? 'text-primary font-medium' : 'text-text'
                    }`}
                  >
                    {item.models}
                  </dd>
                </div>
              );
            })}
          </dl>
          <p className="font-sans text-[11px] text-text-muted leading-relaxed pt-2">
            {ENRICHMENT_SCALING_META.modelStackNote}
          </p>
        </div>
      </div>

      {/* Right Stage (cols 4–12): Editorial Heading, Stage Tabs, Example Header & Animated Pass Rules */}
      <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-12">
        <h3 className="font-heading text-2xl sm:text-3xl font-medium text-text tracking-tight leading-snug mb-8 max-w-2xl">
          {ENRICHMENT_SCALING_META.heading}
        </h3>

        {/* Single-row Hairline Archetype Tabs + Pause Control */}
        <div className="flex items-end justify-between gap-4 border-b border-border/50">
          <div
            role="tablist"
            aria-label="Example codebase scale"
            className="flex items-center gap-5 overflow-x-auto min-w-0"
          >
            {ENRICHMENT_REPO_PROFILES.map((p, idx) => {
              const isSelected = idx === activeIdx;
              return (
                <button
                  key={p.id}
                  ref={(el) => {
                    tabRefs.current[idx] = el;
                  }}
                  type="button"
                  role="tab"
                  id={`scaling-tab-${p.id}`}
                  aria-selected={isSelected}
                  tabIndex={isSelected ? 0 : -1}
                  onClick={() => handleSelectStage(idx)}
                  onKeyDown={(e) => handleTabKeyDown(e, idx)}
                  className={`shrink-0 min-h-[32px] pb-2.5 text-xs font-mono whitespace-nowrap border-b-2 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary focus-visible:outline-offset-2 ${
                    isSelected
                      ? 'border-primary text-text font-semibold'
                      : 'border-transparent text-text-muted hover:text-text'
                  }`}
                >
                  {p.archetype}
                </button>
              );
            })}
          </div>
          {!prefersReducedMotion && (
            <button
              type="button"
              aria-pressed={isPaused}
              onClick={() => setIsPaused((prev) => !prev)}
              className="shrink-0 min-h-[32px] pb-2.5 font-mono text-[11px] uppercase tracking-wider text-text-muted hover:text-text transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary focus-visible:outline-offset-2"
            >
              {isPaused ? 'Auto: Off' : 'Auto: On'}
            </button>
          )}
        </div>

        <div
          role="tabpanel"
          aria-labelledby={`scaling-tab-${active.id}`}
          tabIndex={0}
          className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary focus-visible:outline-offset-4"
        >
        {/* Stationary Example Framing Header (Zero-Jump Opacity Cross-Dissolve) */}
        <div className="pt-6 pb-6 mb-8 border-b border-border/50">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 mb-2">
            <span className="font-mono text-[11px] uppercase tracking-wider text-primary font-semibold">
              Example codebase
            </span>
            <CrossResolveStack
              activeIdx={activeIdx}
              reducedMotion={prefersReducedMotion}
              className="text-left sm:text-right"
              renderItem={(p) => (
                <span className="font-mono text-xs text-text-muted whitespace-nowrap">
                  {p.basisLabel}
                </span>
              )}
            />
          </div>
          <CrossResolveStack
            activeIdx={activeIdx}
            reducedMotion={prefersReducedMotion}
            renderItem={(p) => (
              <div className="flex flex-wrap items-baseline gap-x-3.5 gap-y-1">
                <h4 className="font-heading text-xl sm:text-2xl font-medium text-text">
                  {p.archetype}
                </h4>
                <span className="font-mono text-xs text-text-muted tabular-nums">
                  {p.humanScale} · {p.corpusTokens}
                </span>
              </div>
            )}
          />
        </div>

        {/* Two Choreographed Architectural Pass Rules */}
        <div className="space-y-8 mb-10">
          {/* 1M Window */}
          <div>
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 mb-3">
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
                <span className="font-heading text-base font-medium text-text">1M window</span>
                <span className="font-mono text-xs text-text-muted">
                  {active.oneMillion.models}
                </span>
              </div>
              <CrossResolveStack
                activeIdx={activeIdx}
                reducedMotion={prefersReducedMotion}
                enterDelayMs={170}
                className="text-left sm:text-right"
                renderItem={(p) => (
                  <span className="font-mono text-xs text-text tabular-nums">
                    {p.oneMillion.visibilityLabel}
                  </span>
                )}
              />
            </div>

            <AnimatedPassRule
              passes={active.oneMillion.passes}
              windowFillPct={active.oneMillion.windowFillPct}
              tone="1m"
              reducedMotion={prefersReducedMotion}
              ariaLabel={`1M window (${active.oneMillion.models}): ${active.oneMillion.visibilityLabel}`}
            />

            <CrossResolveStack
              activeIdx={activeIdx}
              reducedMotion={prefersReducedMotion}
              enterDelayMs={170}
              className="mt-2.5"
              renderItem={(p) => (
                <p className="font-sans text-xs text-text-muted leading-relaxed">
                  {p.oneMillion.windowNote} — {p.oneMillion.callNote}.
                </p>
              )}
            />
          </div>

          {/* 4M Window */}
          <div>
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 mb-3">
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
                <span className="font-heading text-base font-medium text-text">4M window</span>
                <span className="font-mono text-xs text-primary">
                  {active.fourMillion.models}
                </span>
              </div>
              <CrossResolveStack
                activeIdx={activeIdx}
                reducedMotion={prefersReducedMotion}
                enterDelayMs={200}
                className="text-left sm:text-right"
                renderItem={(p) => (
                  <span className="font-mono text-xs font-semibold text-primary tabular-nums">
                    {p.fourMillion.visibilityLabel}
                  </span>
                )}
              />
            </div>

            <AnimatedPassRule
              passes={active.fourMillion.passes}
              windowFillPct={active.fourMillion.windowFillPct}
              tone="4m"
              reducedMotion={prefersReducedMotion}
              ariaLabel={`4M window (${active.fourMillion.models}): ${active.fourMillion.visibilityLabel}`}
            />

            <CrossResolveStack
              activeIdx={activeIdx}
              reducedMotion={prefersReducedMotion}
              enterDelayMs={200}
              className="mt-2.5"
              renderItem={(p) => (
                <p className="font-sans text-xs text-text-muted leading-relaxed">
                  {p.fourMillion.windowNote} — {p.fourMillion.callNote}.
                </p>
              )}
            />
          </div>
        </div>

        {/* Open 2-Column Editorial Footer (Zero-Jump Opacity Cross-Dissolve) */}
        <CrossResolveStack
          activeIdx={activeIdx}
          reducedMotion={prefersReducedMotion}
          enterDelayMs={230}
          className="pt-8 border-t border-border/40"
          renderItem={(p) => (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
              <div>
                <h5 className="font-heading text-sm font-medium text-text mb-2">
                  Swarm · {p.swarmMode}
                </h5>
                <p className="font-sans text-xs text-text-muted leading-relaxed">
                  {p.swarmDetail}
                </p>
              </div>
              <div className="md:border-l md:border-border/40 md:pl-8">
                <h5 className="font-heading text-sm font-medium text-text mb-2">
                  Fast &amp; Code pre-pass
                </h5>
                <p className="font-sans text-xs text-text-muted leading-relaxed">
                  {p.fastAndCode} {ENRICHMENT_SCALING_META.footerPayoff}
                </p>
              </div>
            </div>
          )}
        />
        </div>
      </div>
      </div>
    </div>
  );
}
