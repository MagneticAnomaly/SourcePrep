import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { ArrowRight, Play, Save, Search } from 'lucide-react';
import { Button } from '../../components/primitives/Button';
import { Select } from '../../components/primitives/Select';
import { SearchableSelect } from '../../components/primitives/SearchableSelect';
import { Checkbox } from '../../components/primitives/Checkbox';
import { SlidingSwitch2, SlidingSwitch3 } from '../../components/primitives/SlidingSwitch';
import { InfoTooltip } from '../../components/primitives/InfoTooltip';
import { useToast } from '../../components/primitives/Toast';
import { CopyButton } from '../../components/context/CopyButton';
import { CitationBlock } from '../../components/context/CitationBlock';
import { Section } from '../../components/settings/Section';
import { SettingRow } from '../../components/settings/SettingRow';
import { Toggle } from '../../components/primitives/Toggle';
import { StatusBadge } from '../../components/status/StatusBadge';
import { PanelChrome } from '../../components/layout/PanelChrome';
import './DesignSystem.css';

const meta: Meta = {
  title: 'Demos/Design System',
  parameters: { layout: 'fullscreen' },
};
export default meta;

const swatches: [string, string][] = [
  ['background', 'Shell rail & canvas ground'],
  ['surface', 'Primary stage, cards, panels'],
  ['surface-raised', 'Raised controls, hover, inputs'],
  ['border', 'Structural hairlines'],
  ['border-subtle', 'Quiet inner dividers'],
  ['text', 'Primary ink'],
  ['text-muted', 'Secondary ink (>=6.8:1)'],
  ['text-subtle', 'Tertiary metadata (>=4.9:1)'],
  ['primary', 'Brand & primary action'],
  ['primary-foreground', 'Ink on primary action'],
  ['success', 'Fresh / passing state'],
  ['warning', 'Stale / paused state'],
  ['error', 'Failure / critical state'],
  ['info', 'Active / building state'],
];

const spacingScale = [1, 2, 3, 4, 6, 8, 12, 16];

const TEXT_COLOR = 'hsl(var(--text))';
const MUTED_COLOR = 'hsl(var(--text-muted))';

export const Showcase: StoryObj = {
  name: 'Overview',
  render: () => (
    <div className="ds-showcase">
      <header className="ds-hero">
        <h1 style={{ color: TEXT_COLOR }}>SourcePrep Design System</h1>
        <p>
          Single source of truth for the SourcePrep application in Light and Dark modes. Dark mode
          anchors on the marketing site&apos;s midnight-indigo and Aurora cyan palette with calm
          Operate hairlines; Light mode pairs a cool-mineral rail with a pure stage canvas and deep
          oceanic cyan-teal actions. Use the Mode toggle in the toolbar to compare both themes.
        </p>
      </header>

      {/* COLOR */}
      <section className="ds-section">
        <div className="ds-section-head">
          <h2 style={{ color: TEXT_COLOR }}>Color Tokens</h2>
          <p>
            Semantic roles calibrated to pass WCAG 2.2 AA (&ge;4.5:1 text, &ge;3:1 UI) in both
            Light and Dark modes. Components reference roles, never hardcoded hex values.
          </p>
        </div>
        <div className="ds-swatches">
          {swatches.map(([token, label]) => (
            <div key={token} className="ds-swatch">
              <div className="ds-swatch-chip" style={{ background: `hsl(var(--${token}))` }} />
              <div className="ds-swatch-name">
                <code>--{token}</code>
              </div>
              <div className="ds-swatch-role">{label}</div>
            </div>
          ))}
        </div>
      </section>

      {/* TYPOGRAPHY */}
      <section className="ds-section">
        <div className="ds-section-head">
          <h2 style={{ color: TEXT_COLOR }}>Typography</h2>
          <p>
            <code>Inter</code> and <code>IBM Plex Sans</code> carry all interface copy, headings (
            <code>h1</code>–<code>h6</code>), navigation, and controls with a strict{' '}
            <code>12px</code> minimum floor. <code>JetBrains Mono</code> (<code>--font-mono</code>)
            is reserved strictly for code snippets, file paths, logs, and tabular metrics.
          </p>
        </div>
        <div className="ds-typography">
          <TypeRow label="Heading 1" meta="font-heading · 3xl · semibold">
            <span className="font-heading text-3xl font-semibold tracking-tight" style={{ color: TEXT_COLOR }}>
              Context, not just code.
            </span>
          </TypeRow>
          <TypeRow label="Heading 2" meta="font-heading · 2xl · semibold">
            <span className="font-heading text-2xl font-semibold tracking-tight" style={{ color: TEXT_COLOR }}>
              Workspace overview and active index
            </span>
          </TypeRow>
          <TypeRow label="Heading 3" meta="font-heading · lg · semibold">
            <span className="font-heading text-lg font-semibold" style={{ color: TEXT_COLOR }}>
              Agent supervision &amp; MCP telemetry
            </span>
          </TypeRow>
          <TypeRow label="Metric" meta="font-mono · 2xl · semibold · tabular-nums">
            <span className="font-mono text-2xl font-semibold tabular-nums" style={{ color: TEXT_COLOR }}>
              547
            </span>
            <span className="text-sm text-text-muted ml-2">files indexed</span>
          </TypeRow>
          <TypeRow label="Section title" meta="text-sm · semibold">
            <span className="text-sm font-semibold" style={{ color: TEXT_COLOR }}>
              Graph Enrichment Pipeline
            </span>
          </TypeRow>
          <TypeRow label="Body" meta="font-sans · text-sm · 14px">
            <span className="text-sm" style={{ color: TEXT_COLOR }}>
              Structural code intelligence built once and served cleanly to every MCP coding agent.
            </span>
          </TypeRow>
          <TypeRow label="Metadata" meta="font-sans · text-xs · 12px floor">
            <span className="text-xs" style={{ color: MUTED_COLOR }}>
              Fresh · 99.4% traced · Updated 3m ago
            </span>
          </TypeRow>
          <TypeRow label="File path" meta="font-mono · text-xs">
            <span className="font-mono text-xs" style={{ color: TEXT_COLOR }}>
              src/prep/core/atlas/generator.py
            </span>
          </TypeRow>
          <TypeRow label="Inline code" meta="font-mono · text-xs · pill">
            <code
              className="font-mono text-xs px-1.5 py-0.5 rounded border border-border-subtle"
              style={{
                background: 'hsl(var(--surface-raised))',
                color: TEXT_COLOR,
              }}
            >
              prep_search()
            </code>
          </TypeRow>
          <TypeRow label="Code block" meta="font-mono · text-sm · leading-normal">
            <pre
              className="font-mono text-sm leading-normal px-3 py-2 rounded-md border whitespace-pre-wrap"
              style={{
                background: 'hsl(var(--surface-raised))',
                borderColor: 'hsl(var(--border))',
                color: TEXT_COLOR,
                margin: 0,
              }}
            >
{`from prep.search import semantic_search
results = semantic_search("hub files", top_k=10)`}
            </pre>
          </TypeRow>
        </div>
      </section>

      {/* SPACING */}
      <section className="ds-section">
        <div className="ds-section-head">
          <h2 style={{ color: TEXT_COLOR }}>Spacing</h2>
          <p>4-pixel base scale. Multipliers (1, 2, 3, 4, 6, 8, 12, 16) cover the common rhythm.</p>
        </div>
        <div className="ds-spacing">
          {spacingScale.map((m) => (
            <div key={m} className="ds-spacing-row">
              <span className="ds-spacing-label">{m * 4}px</span>
              <div className="ds-spacing-bar" style={{ width: `${m * 4}px` }} />
            </div>
          ))}
        </div>
      </section>

      {/* BUTTONS */}
      <section className="ds-section">
        <div className="ds-section-head">
          <h2 style={{ color: TEXT_COLOR }}>Buttons</h2>
          <p>Consistent button shapes and semantic roles across Light and Dark surfaces.</p>
        </div>
        <div className="ds-grid">
          <div className="ds-row">
            <Button variant="default">Primary</Button>
            <Button variant="destructive">Destructive</Button>
            <Button variant="outline">Outline</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="link">Link</Button>
          </div>
          <div className="ds-row">
            <Button size="sm">Small</Button>
            <Button>Default</Button>
            <Button size="lg">Large</Button>
            <Button size="icon" aria-label="Continue">
              <ArrowRight className="h-4 w-4" />
            </Button>
            <Button>
              <Save className="h-4 w-4 mr-2" />
              Save changes
            </Button>
            <Button disabled>Disabled</Button>
          </div>
          <div className="ds-row">
            <Button variant="pill" tone="default">
              <Play className="w-3.5 h-3.5" />
              Run
            </Button>
            <Button variant="pill" tone="success">
              <Play className="w-3.5 h-3.5" />
              Run
            </Button>
            <Button variant="pill" tone="warning">
              <Play className="w-3.5 h-3.5" />
              Resume
            </Button>
            <Button variant="pill" tone="default" disabled>
              <Play className="w-3.5 h-3.5" />
              Disabled
            </Button>
          </div>
        </div>
      </section>

      {/* STATUS & FEEDBACK */}
      <section className="ds-section">
        <div className="ds-section-head">
          <h2 style={{ color: TEXT_COLOR }}>Status, Tooltips &amp; Toasts</h2>
          <p>
            WCAG 2.2 AA status pills (&ge;6:1 light, &ge;7:1 dark), non-color-only dot glyphs,
            z-[130] portaled tooltips, and unified light/dark toast notifications at z-[120].
          </p>
        </div>
        <div className="ds-grid">
          <div className="ds-row">
            <StatusBadge status="fresh" />
            <StatusBadge status="stale" />
            <StatusBadge status="building" />
            <StatusBadge status="paused" />
            <StatusBadge status="pending" />
            <StatusBadge status="cancelled" />
            <StatusBadge status="error" />
            <StatusBadge status="disabled" />
          </div>
          <div className="ds-row">
            <span className="text-xs text-text-muted">Dense dot glyphs:</span>
            <StatusBadge status="fresh" variant="dot" />
            <StatusBadge status="stale" variant="dot" />
            <StatusBadge status="building" variant="dot" />
            <StatusBadge status="paused" variant="dot" />
            <StatusBadge status="pending" variant="dot" />
            <StatusBadge status="cancelled" variant="dot" />
            <StatusBadge status="error" variant="dot" />
            <StatusBadge status="disabled" variant="dot" />
            <span className="text-xs text-text-muted ml-4 inline-flex items-center gap-1.5">
              Tooltip (z-130)
              <InfoTooltip content="Renders in a body portal at z-[130], above SettingsOverlay (z-[110]) and Toasts (z-[120])." />
            </span>
          </div>
          <ToastSpecimen />
        </div>
      </section>

      {/* SLIDING SWITCHES */}
      <section className="ds-section">
        <div className="ds-section-head">
          <h2 style={{ color: TEXT_COLOR }}>Sliding switches</h2>
          <p>Segmented controls for pipeline execution modes (Manual / Auto / Scheduled).</p>
        </div>
        <SlidingSwitchSpecimen />
      </section>

      {/* FORM ELEMENTS */}
      <section className="ds-section">
        <div className="ds-section-head">
          <h2 style={{ color: TEXT_COLOR }}>Form elements</h2>
          <p>Shared input controls used across settings pages and inline workspace bars.</p>
        </div>
        <div className="ds-form-grid">
          <div className="ds-form-cell">
            <span className="ds-form-label">Select</span>
            <Select
              defaultValue="ollama"
              options={[
                { value: 'ollama', label: 'Ollama (local)' },
                { value: 'openai', label: 'OpenAI' },
                { value: 'anthropic', label: 'Anthropic' },
              ]}
            />
          </div>
          <div className="ds-form-cell">
            <span className="ds-form-label">Searchable Select</span>
            <SearchableSelect
              options={[
                { value: 'qwen', label: 'qwen2.5:3b' },
                { value: 'llama', label: 'llama3.2:3b' },
                { value: 'mistral', label: 'mistral:7b' },
              ]}
              value="qwen"
              onChange={() => {}}
              placeholder="Pick a model…"
            />
          </div>
          <div className="ds-form-cell">
            <span className="ds-form-label">Toggle</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
              <Toggle checked onChange={() => {}} />
              <span style={{ fontSize: '0.875rem', color: MUTED_COLOR }}>Auto-rebuild</span>
            </div>
          </div>
          <div className="ds-form-cell">
            <span className="ds-form-label">Checkbox</span>
            <CheckboxSpecimen />
          </div>
          <div className="ds-form-cell">
            <span className="ds-form-label">Setting Row</span>
            <div
              style={{
                background: 'hsl(var(--surface))',
                border: '1px solid hsl(var(--border))',
                borderRadius: 6,
                padding: '0.75rem',
              }}
            >
              <SettingRow
                id="auto-rebuild"
                label="Auto-rebuild on file change"
                description="Re-runs the index when watched files change."
                control={<Toggle checked onChange={() => {}} />}
              />
            </div>
          </div>
        </div>
      </section>

      {/* PRIMITIVES */}
      <section className="ds-section">
        <div className="ds-section-head">
          <h2 style={{ color: TEXT_COLOR }}>Primitives in context</h2>
          <p>Citations, copy affordances, and section frames composed on semantic surfaces.</p>
        </div>
        <Section title="Search results">
          <CitationBlock sourcePath="src/prep/api/routes.py" span={{ start_line: 12, end_line: 28 }} score={0.84} />
          <div style={{ marginTop: '0.75rem', display: 'flex', justifyContent: 'flex-end' }}>
            <CopyButton text="Sample context block" label="Copy context" />
          </div>
        </Section>
      </section>

      {/* PANEL CHROME */}
      <section className="ds-section">
        <div className="ds-section-head">
          <h2 style={{ color: TEXT_COLOR }}>Panel chrome</h2>
          <p>Shared container framing preserved for embedded docs demos and legacy panels.</p>
        </div>
        <div style={{ maxWidth: '32rem' }}>
          <PanelChrome
            title="Search"
            icon={Search}
            description="Semantic search across your codebase knowledge — find code, docs, and plans by meaning."
          >
            <div style={{ padding: '1.25rem', color: MUTED_COLOR, fontSize: '0.875rem' }}>
              Inner panel content sits cleanly on the canonical surface token.
            </div>
          </PanelChrome>
        </div>
      </section>
    </div>
  ),
};

function ToastSpecimen() {
  const { push } = useToast();
  return (
    <div className="ds-row">
      <Button
        size="sm"
        variant="outline"
        onClick={() =>
          push({
            variant: 'info',
            title: 'Pipeline queued',
            body: 'SourcePrep will begin structural tracing after the active project completes.',
          })
        }
      >
        Preview Info Toast
      </Button>
      <Button
        size="sm"
        variant="outline"
        onClick={() =>
          push({
            variant: 'success',
            title: 'Index refreshed',
            body: '547 files traced and ready for MCP queries.',
          })
        }
      >
        Preview Success Toast
      </Button>
      <Button
        size="sm"
        variant="outline"
        onClick={() =>
          push({
            variant: 'warn',
            title: 'Auto-run paused',
            body: 'File watching is suspended until you resume.',
            action: { label: 'Resume', onClick: () => {} },
          })
        }
      >
        Preview Warning Toast
      </Button>
      <Button
        size="sm"
        variant="outline"
        onClick={() =>
          push({
            variant: 'error',
            title: 'LLM endpoint unreachable',
            body: 'Check Ollama or reset cloud concurrency in AI & Budget.',
          })
        }
      >
        Preview Error Toast
      </Button>
    </div>
  );
}

function TypeRow({
  label,
  meta,
  children,
}: {
  label: string;
  meta?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="ds-type-row">
      <div>
        <span className="ds-type-label">{label}</span>
        {meta && <span className="ds-type-meta">{meta}</span>}
      </div>
      <div>{children}</div>
    </div>
  );
}

function CheckboxSpecimen() {
  const [a, setA] = useState(true);
  const [b, setB] = useState(false);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
      <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.875rem', color: MUTED_COLOR }}>
        <Checkbox checked={a} onCheckedChange={setA} />
        Threshold trigger
      </label>
      <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.875rem', color: MUTED_COLOR }}>
        <Checkbox checked={b} onCheckedChange={setB} size="sm" />
        Schedule (size=&quot;sm&quot;)
      </label>
      <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.875rem', color: MUTED_COLOR, opacity: 0.6 }}>
        <Checkbox checked disabled onCheckedChange={() => {}} />
        Disabled
      </label>
    </div>
  );
}

function SlidingSwitchSpecimen() {
  const [auto, setAuto] = useState(true);
  const [mode, setMode] = useState<'manual' | 'auto' | 'scheduled'>('auto');
  return (
    <div className="ds-grid">
      <div className="ds-row">
        <span style={{ fontSize: '0.75rem', color: MUTED_COLOR, minWidth: '8rem' }}>Two-state</span>
        <SlidingSwitch2 value={auto} onChange={setAuto} />
        <span style={{ fontSize: '0.75rem', color: MUTED_COLOR }}>{auto ? 'Auto' : 'Manual'}</span>
      </div>
      <div className="ds-row">
        <span style={{ fontSize: '0.75rem', color: MUTED_COLOR, minWidth: '8rem' }}>Three-state</span>
        <SlidingSwitch3
          value={mode}
          options={[
            { label: 'Manual', value: 'manual' },
            { label: 'Auto', value: 'auto' },
            { label: 'Scheduled', value: 'scheduled' },
          ]}
          onChange={setMode}
        />
        <span style={{ fontSize: '0.75rem', color: MUTED_COLOR }}>{mode}</span>
      </div>
    </div>
  );
}
