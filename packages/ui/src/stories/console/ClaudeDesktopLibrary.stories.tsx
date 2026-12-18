import type { Meta, StoryObj } from '@storybook/react';
import { useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { AnimatedDesktop } from '../../components/console/AnimatedDesktop';
import {
  CLAUDE_DEMO_LIBRARY,
  UX_PROTOTYPER_DEMOS,
  ENGINEER_DEMOS,
  uxBillingDrawerPrototypeDemo,
  uxInviteButtonSilentClickDemo,
  uxOnboardingStepMergeDemo,
  uxEmptyStateCtaAuditDemo,
  uxSaveSpinnerClassicDemo,
  engTransitiveImpactGuardrailDemo,
  engStaleObservationClueDemo,
  engDiGatewayMismatchDemo,
  engPrePrHubAuditDemo,
  type ClaudeDemoEntry,
  type ClaudeDemoPersona,
} from '../../components/console/claude-demo-library';

type PersonaFilter = 'all' | ClaudeDemoPersona;

const PERSONA_BADGE_STYLES: Record<ClaudeDemoPersona, string> = {
  'ux-prototyper': 'bg-amber-500/15 text-amber-600 dark:text-amber-300 ring-amber-500/30',
  engineer: 'bg-sky-500/15 text-sky-600 dark:text-sky-300 ring-sky-500/30',
};

const meta: Meta<typeof AnimatedDesktop> = {
  title: 'Website/Demos/Claude Desktop Library',
  component: AnimatedDesktop,
  parameters: {
    layout: 'padded',
    docs: {
      description: {
        component:
          'Single-pane Claude Desktop MCP workflow library featuring UX Designer, Prototyper, and Software Engineer scenarios.',
      },
    },
  },
};

export default meta;
type Story = StoryObj<typeof AnimatedDesktop>;

function InteractiveLibraryView() {
  const [personaFilter, setPersonaFilter] = useState<PersonaFilter>('all');
  const [activeId, setActiveId] = useState<string>(CLAUDE_DEMO_LIBRARY[0]?.id ?? '');
  const [replayNonce, setReplayNonce] = useState(0);
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const tabs: Array<{ id: PersonaFilter; label: string }> = useMemo(
    () => [
      { id: 'all', label: `All (${CLAUDE_DEMO_LIBRARY.length})` },
      { id: 'ux-prototyper', label: `UX Designer & Prototyper (${UX_PROTOTYPER_DEMOS.length})` },
      { id: 'engineer', label: `Software Engineer (${ENGINEER_DEMOS.length})` },
    ],
    [],
  );

  const filtered: ClaudeDemoEntry[] = useMemo(() => {
    if (personaFilter === 'all') return CLAUDE_DEMO_LIBRARY;
    return CLAUDE_DEMO_LIBRARY.filter((entry) => entry.persona === personaFilter);
  }, [personaFilter]);

  const activeIndex = useMemo(() => {
    const idx = filtered.findIndex((entry) => entry.id === activeId);
    return idx >= 0 ? idx : 0;
  }, [filtered, activeId]);

  const active = filtered[activeIndex] ?? CLAUDE_DEMO_LIBRARY[0];

  function selectPersona(next: PersonaFilter) {
    setPersonaFilter(next);
    const nextList =
      next === 'all'
        ? CLAUDE_DEMO_LIBRARY
        : CLAUDE_DEMO_LIBRARY.filter((entry) => entry.persona === next);
    if (nextList.length > 0 && !nextList.some((entry) => entry.id === activeId)) {
      setActiveId(nextList[0].id);
      setReplayNonce(0);
    }
  }

  function selectScenario(entry: ClaudeDemoEntry) {
    setActiveId(entry.id);
    setReplayNonce(0);
  }

  function handleStep(delta: -1 | 1) {
    if (filtered.length === 0) return;
    const nextIndex = (activeIndex + delta + filtered.length) % filtered.length;
    setActiveId(filtered[nextIndex].id);
    setReplayNonce(0);
  }

  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>, currentIndex: number) {
    let nextIndex = -1;
    if (event.key === 'ArrowRight') nextIndex = (currentIndex + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') nextIndex = (currentIndex - 1 + tabs.length) % tabs.length;
    else if (event.key === 'Home') nextIndex = 0;
    else if (event.key === 'End') nextIndex = tabs.length - 1;

    if (nextIndex !== -1) {
      event.preventDefault();
      selectPersona(tabs[nextIndex].id);
      tabRefs.current[nextIndex]?.focus();
    }
  }

  if (!active) return null;

  return (
    <div className="w-full max-w-5xl mx-auto rounded-2xl border border-border bg-surface p-5 sm:p-8 text-text shadow-sm">
      <header className="mb-6">
        <p className="mb-1.5 font-mono text-xs uppercase tracking-wider text-text-subtle">
          Claude Desktop &middot; SourcePrep MCP Library
        </p>
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-text">
          Workflow Scenarios by Role
        </h1>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-text-muted">
          Pick a UX design, prototyping, or engineering prompt to see how Claude Desktop calls
          SourcePrep over MCP and returns grounded answers in a single-pane chat window.
        </p>

        <div
          role="tablist"
          aria-label="Filter scenarios by persona"
          className="mt-5 flex flex-wrap gap-2 border-b border-border pb-3"
        >
          {tabs.map((tab, idx) => {
            const selected = personaFilter === tab.id;
            return (
              <button
                key={tab.id}
                ref={(el) => {
                  tabRefs.current[idx] = el;
                }}
                type="button"
                role="tab"
                id={`persona-tab-${tab.id}`}
                aria-selected={selected}
                aria-controls="claude-demo-library-panel"
                tabIndex={selected ? 0 : -1}
                onClick={() => selectPersona(tab.id)}
                onKeyDown={(e) => handleTabKeyDown(e, idx)}
                className={`rounded-lg px-3.5 py-2 text-xs sm:text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                  selected
                    ? 'bg-primary text-primary-foreground shadow-sm'
                    : 'bg-surface-raised text-text-muted hover:text-text border border-border-subtle'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </header>

      <div
        role="tabpanel"
        id="claude-demo-library-panel"
        aria-labelledby={`persona-tab-${personaFilter}`}
      >
        <div className="mb-6 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((entry) => {
            const isSelected = entry.id === active.id;
            return (
              <button
                key={entry.id}
                type="button"
                aria-pressed={isSelected}
                onClick={() => selectScenario(entry)}
                className={`flex flex-col items-start gap-2 rounded-xl border p-3.5 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                  isSelected
                    ? 'border-primary bg-primary-muted/30 ring-1 ring-primary/40 shadow-sm'
                    : 'border-border bg-surface-raised/60 hover:border-text-subtle/50 hover:bg-surface-raised'
                }`}
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <span
                    className={`inline-flex whitespace-nowrap shrink-0 items-center rounded-md px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${PERSONA_BADGE_STYLES[entry.persona]}`}
                  >
                    {entry.personaLabel}
                  </span>
                  <span className="font-mono text-[11px] text-text-subtle truncate">
                    {entry.script.title ?? entry.title}
                  </span>
                </div>
                <span className="text-sm font-semibold leading-snug text-text">
                  {entry.title}
                </span>
                <div className="mt-auto flex flex-wrap gap-1.5 pt-1">
                  {entry.tools.map((tool) => (
                    <span
                      key={tool}
                      className="rounded bg-background/80 px-1.5 py-0.5 font-mono text-[11px] text-text-muted border border-border-subtle"
                    >
                      {tool}
                    </span>
                  ))}
                </div>
              </button>
            );
          })}
        </div>

        <div className="max-w-3xl mx-auto">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs font-mono text-text-muted">
              <span>
                {activeIndex + 1} / {filtered.length}
              </span>
              <span aria-hidden="true">&middot;</span>
              <span className="text-text font-medium">{active.title}</span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => handleStep(-1)}
                className="rounded-lg border border-border bg-surface-raised px-3 py-1.5 text-xs font-medium text-text hover:border-text-subtle transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Prev
              </button>
              <button
                type="button"
                onClick={() => setReplayNonce((n) => n + 1)}
                className="rounded-lg border border-border bg-surface-raised px-3 py-1.5 text-xs font-medium text-text hover:border-text-subtle transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Replay
              </button>
              <button
                type="button"
                onClick={() => handleStep(1)}
                className="rounded-lg border border-border bg-surface-raised px-3 py-1.5 text-xs font-medium text-text hover:border-text-subtle transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Next
              </button>
            </div>
          </div>

          <AnimatedDesktop key={`${active.id}-${replayNonce}`} script={active.script} className="w-full" />

          <div className="mt-4 rounded-xl border border-border bg-surface-raised/70 p-4 text-sm">
            <p className="leading-relaxed text-text">{active.summary}</p>
            <p className="mt-2 leading-relaxed text-text-muted">
              <span className="font-semibold text-text">Why SourcePrep:</span>{' '}
              {active.whySourcePrep}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

/** Interactive library browser with persona filter tabs, scenario selector, playback controls, and rationale card */
export const InteractiveLibrary: Story = {
  render: () => <InteractiveLibraryView />,
};

/** Continuous rotation through all five UX Designer and Prototyper workflows */
export const UxAndPrototyperRotation: Story = {
  args: {
    scripts: UX_PROTOTYPER_DEMOS.map((d) => d.script),
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Continuous rotation through all four Software Engineer workflows */
export const SoftwareEngineerRotation: Story = {
  args: {
    scripts: ENGINEER_DEMOS.map((d) => d.script),
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** UX Designer — prototyping a billing slide-over surfaces the ModalSheet guardrail before building */
export const UxBillingDrawerPrototype: Story = {
  args: {
    script: uxBillingDrawerPrototypeDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** UX Designer — silent Invite teammate click traced to a two-hop seat-limit exit */
export const UxInviteButtonSilentClick: Story = {
  args: {
    script: uxInviteButtonSilentClickDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Prototyper — merging onboarding steps checks dependent UI surfaces and stale notes */
export const UxOnboardingStepMerge: Story = {
  args: {
    script: uxOnboardingStepMergeDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** UX Designer — pre-launch audit finds two views missing primary empty-state CTAs */
export const UxEmptyStateCtaAudit: Story = {
  args: {
    script: uxEmptyStateCtaAuditDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Prototyper — settings Save spinner caused by a PUT vs POST route mismatch */
export const UxSaveSpinnerClassic: Story = {
  args: {
    script: uxSaveSpinnerClassicDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Software Engineer — impact analysis and concept guardrail before editing auth session lookup */
export const EngTransitiveImpactGuardrail: Story = {
  args: {
    script: engTransitiveImpactGuardrailDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Software Engineer — stale observation flag points directly to the duplicate payouts regression */
export const EngStaleObservationClue: Story = {
  args: {
    script: engStaleObservationClueDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Software Engineer — resolves runtime gateway mismatch registered dynamically via decorator */
export const EngDiGatewayMismatch: Story = {
  args: {
    script: engDiGatewayMismatchDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Software Engineer — pre-PR hub audit prioritizes findings by caller blast radius */
export const EngPrePrHubAudit: Story = {
  args: {
    script: engPrePrHubAuditDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};
