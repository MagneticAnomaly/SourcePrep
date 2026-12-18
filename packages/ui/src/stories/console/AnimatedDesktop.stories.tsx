import type { Meta, StoryObj } from '@storybook/react';
import { useMemo, useState } from 'react';
import { AnimatedDesktop } from '../../components/console/AnimatedDesktop';
import type { CliScript } from '../../components/console/cli-types';
import { claudeDesktopDemo } from '../../components/console/demo-scripts';
import { TerminalDemoRenderer } from './TerminalDemoRenderer';
import { IDEDemoRenderer } from './IDEDemoRenderer';
import { variants, type DemoTool } from './demo-variants';

function getVariantScript(id: string): CliScript {
  const match = variants.find((v) => v.id === id);
  if (!match) {
    throw new Error(`Unknown demo variant: ${id}`);
  }
  return match.script;
}

const meta: Meta<typeof AnimatedDesktop> = {
  title: 'Website/Demos/AnimatedDesktop',
  component: AnimatedDesktop,
  parameters: {
    layout: 'centered',
    docs: {
      description: {
        component:
          'Single-pane Claude Desktop conversation playback showing stacked SourcePrep MCP tool disclosures and Markdown responses, plus the full curated demo variant gallery.',
      },
    },
  },
};

export default meta;
type Story = StoryObj<typeof AnimatedDesktop>;

/** Canonical homepage demo — silent Invite teammate click traced to a two-hop seat-limit check */
export const CanonicalHomepage: Story = {
  args: {
    script: claudeDesktopDemo,
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Impact analysis — catches 7 active callers before deleting a "legacy" helper */
export const ImpactAnalysis: Story = {
  args: {
    script: getVariantScript('impact-delete-unused'),
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Stale memory detection — surfaces an active decision alongside a [stale] one */
export const StaleMemory: Story = {
  args: {
    script: getVariantScript('observe-caching-recall'),
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Architectural constraints — team-recorded rule surfaced before violating it */
export const ArchitecturalConcepts: Story = {
  args: {
    script: getVariantScript('concepts-transaction-rule'),
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

/** Graph-enriched audit — ranks findings by hub blast radius and concept rules */
export const AuditEnrichment: Story = {
  args: {
    script: getVariantScript('audit-pr-sanity-check'),
    autoPlay: true,
    className: 'w-full max-w-3xl',
  },
};

const TOOL_OPTIONS: Array<{ value: 'all' | DemoTool; label: string }> = [
  { value: 'all', label: 'All tools' },
  { value: 'prep', label: 'prep' },
  { value: 'prep_search', label: 'prep_search' },
  { value: 'prep_impact', label: 'prep_impact' },
  { value: 'prep_audit', label: 'prep_audit' },
  { value: 'prep_observe', label: 'prep_observe' },
  { value: 'prep_concepts', label: 'prep_concepts' },
  { value: 'ide', label: 'ide' },
];

const TOOL_BADGE: Record<DemoTool, string> = {
  prep: 'bg-blue-500/15 text-blue-300 ring-blue-500/30',
  prep_search: 'bg-purple-500/15 text-purple-300 ring-purple-500/30',
  prep_impact: 'bg-orange-500/15 text-orange-300 ring-orange-500/30',
  prep_audit: 'bg-red-500/15 text-red-300 ring-red-500/30',
  prep_observe: 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30',
  prep_concepts: 'bg-amber-500/15 text-amber-300 ring-amber-500/30',
  ide: 'bg-slate-500/15 text-slate-300 ring-slate-500/30',
};

type GalleryRenderer = 'desktop' | 'classic' | 'terminal' | 'ide';

function VariantGalleryView() {
  const [filter, setFilter] = useState<'all' | DemoTool>('all');
  const [renderer, setRenderer] = useState<GalleryRenderer>('desktop');

  const filtered = useMemo(
    () => (filter === 'all' ? variants : variants.filter((v) => v.tool === filter)),
    [filter],
  );

  const counts = useMemo(() => {
    const byTool = new Map<DemoTool, number>();
    for (const v of variants) byTool.set(v.tool, (byTool.get(v.tool) ?? 0) + 1);
    return byTool;
  }, []);

  return (
    <div className="w-full max-w-7xl rounded-2xl border border-slate-800 bg-slate-950 p-6 sm:p-10 text-slate-100">
      <header className="mb-10">
        <p className="mb-2 text-xs font-mono uppercase tracking-wider text-slate-500">
          curated demo catalog · {variants.length} scripts
        </p>
        <h1 className="mb-3 text-3xl font-semibold tracking-tight">Demo variants</h1>
        <p className="max-w-2xl text-sm leading-relaxed text-slate-400">
          Candidate scripts across all SourcePrep MCP tools and IDE workflows. Filter by tool or
          switch between the Claude Desktop, Terminal CLI, and IDE split-pane renderers.
        </p>

        <div className="mt-6 flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-sm">
            <span className="text-slate-400">Tool:</span>
            <select
              value={filter}
              onChange={(e) => setFilter(e.target.value as 'all' | DemoTool)}
              className="rounded border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm font-mono text-slate-200 focus:border-slate-500 focus:outline-none"
            >
              {TOOL_OPTIONS.map((opt) => {
                const count =
                  opt.value === 'all'
                    ? variants.length
                    : (counts.get(opt.value as DemoTool) ?? 0);
                return (
                  <option key={opt.value} value={opt.value}>
                    {opt.label} ({count})
                  </option>
                );
              })}
            </select>
          </label>

          <label className="flex items-center gap-2 text-sm">
            <span className="text-slate-400">Renderer:</span>
            <select
              value={renderer}
              onChange={(e) => setRenderer(e.target.value as GalleryRenderer)}
              className="rounded border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm font-mono text-slate-200 focus:border-slate-500 focus:outline-none"
            >
              <option value="desktop">Claude Desktop (IDE uses split-pane)</option>
              <option value="classic">Classic (Terminal CLI + IDE split-pane)</option>
              <option value="terminal">Terminal CLI only</option>
              <option value="ide">IDE split-pane only</option>
            </select>
          </label>

          <span className="text-xs text-slate-500">
            showing {filtered.length} of {variants.length}
          </span>
        </div>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {filtered.map((v) => {
          const useIde = renderer === 'ide' || (renderer !== 'terminal' && v.tool === 'ide');
          const useTerminal = renderer === 'terminal' || (renderer === 'classic' && v.tool !== 'ide');

          return (
            <article
              key={v.id}
              className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 shadow-sm"
            >
              <div className="mb-3 flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <span
                    className={`inline-block rounded px-2 py-0.5 text-xs font-mono ring-1 ring-inset ${TOOL_BADGE[v.tool]}`}
                  >
                    {v.tool}
                  </span>
                  <h2 className="mt-2 text-base font-medium text-slate-100">{v.label}</h2>
                </div>
                <code className="shrink-0 font-mono text-xs text-slate-500">{v.id}</code>
              </div>

              {v.note && (
                <p className="mb-4 text-xs italic leading-relaxed text-slate-400">{v.note}</p>
              )}

              <div className="mb-3 overflow-hidden rounded-md">
                {useIde ? (
                  <IDEDemoRenderer script={v.script} className="w-full" />
                ) : useTerminal ? (
                  <TerminalDemoRenderer
                    script={v.script}
                    theme="dark"
                    className="w-full"
                    contentClassName="min-h-[360px] max-h-[440px]"
                  />
                ) : (
                  <AnimatedDesktop script={v.script} className="w-full" />
                )}
              </div>

              <details className="group">
                <summary className="cursor-pointer select-none text-xs text-slate-500 hover:text-slate-300">
                  raw script
                </summary>
                <pre className="mt-2 max-h-80 overflow-auto rounded bg-slate-950/60 p-3 text-[11px] leading-relaxed text-slate-400">
                  {JSON.stringify(v.script, null, 2)}
                </pre>
              </details>
            </article>
          );
        })}
      </div>
    </div>
  );
}

/** Interactive gallery of all 32 demo variants with tool filter and renderer switcher */
export const VariantGallery: Story = {
  render: () => <VariantGalleryView />,
};
