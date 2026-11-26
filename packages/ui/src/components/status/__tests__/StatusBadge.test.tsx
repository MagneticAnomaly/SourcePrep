/**
 * Task 3 guard — the `dot` variant's tone map.
 *
 * vitest.config.ts sets `globals: false`, so describe/it/expect/afterEach are
 * imported explicitly. vitest.setup.ts pulls in
 * `@testing-library/jest-dom/vitest`, so `toBeInTheDocument` and
 * `toHaveAttribute` are available. The include glob matches a `__tests__/`
 * sibling under src, so no config change is needed.
 *
 * `STATUS_DOT_BASE` is read through a namespace import on purpose: a static
 * named import of an export that does not exist yet can fail the whole module at
 * link time, which would turn the red step's granular failures into a single
 * collection error. Through the namespace it is simply `undefined` until the
 * implementation lands.
 */
import type { ReactElement } from 'react';
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { StatusBadge } from '../StatusBadge';
import * as statusBadgeModule from '../StatusBadge';
import type { StatusState } from '../../../types';

afterEach(cleanup);

const ALL_STATES: StatusState[] = [
  'fresh',
  'stale',
  'building',
  'pending',
  'paused',
  'cancelled',
  'error',
  'disabled',
];

/**
 * The two tone strings ProjectRowIndicators paints on its activity dot. The
 * build-status dot sits immediately beside it, so no status tone may resolve to
 * either — two adjacent marks carrying the same classes read as a rendering bug,
 * not as two indicators.
 */
const ACTIVITY_TONES = ['bg-primary border-primary', 'bg-transparent border-text-subtle'];

/**
 * Geometry every dot keeps whatever its glyph. `rounded-full` is NOT in here:
 * the square and diamond glyphs legitimately override it, and `cn` is
 * twMerge(clsx(…)), so the later radius wins.
 */
const INVARIANT_GEOMETRY = [
  'inline-block',
  'w-2.5',
  'h-2.5',
  'border',
  'ring-1',
  'ring-surface',
  'shrink-0',
];

/**
 * WCAG 2.1 relative luminance, used to gate 1.4.11 (non-text contrast, 3:1).
 * Light is the app's default theme, so every tone is measured against BOTH
 * `--surface` grounds.
 */
const GROUNDS = {
  // tokens/index.css — light `--surface: 0 0% 100%`
  light: [255, 255, 255] as const,
  // tokens/index.css — dark `--surface: 232 48% 12%` (#10142d)
  dark: [16, 20, 45] as const,
};

/**
 * Tailwind 3.4.19 palette values for the eight shipped fills. Kept here rather
 * than imported so the test needs no build-tool resolution at runtime;
 * `packages/ui/scripts/check-dot-contrast.mjs` reads this table back and fails
 * if a Tailwind upgrade reshades any of them.
 */
const FILL_HEX: Record<string, string> = {
  'bg-emerald-600': '#059669',
  'bg-amber-600': '#d97706',
  'bg-cyan-600': '#0891b2',
  'bg-slate-500': '#64748b',
  'bg-violet-500': '#8b5cf6',
  'bg-fuchsia-600': '#c026d3',
  'bg-red-600': '#dc2626',
  'bg-zinc-500': '#71717a',
};

function channel(c: number): number {
  const s = c / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}
function luminance([r, g, b]: readonly number[]): number {
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}
function contrast(a: readonly number[], b: readonly number[]): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}
const toRgb = (hex: string): number[] => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

function classesOf(ui: ReactElement): string {
  const { container, unmount } = render(ui);
  const cls = (container.firstElementChild as HTMLElement).className;
  unmount();
  return cls;
}

const dotClasses = (status: StatusState) =>
  classesOf(<StatusBadge status={status} variant="dot" />);

const tokensOf = (status: StatusState) => dotClasses(status).split(/\s+/);
const fillOf = (status: StatusState) => tokensOf(status).find((t) => t.startsWith('bg-'));

/** The glyph axis: which radius/rotation classes a state resolves to. */
const glyphOf = (status: StatusState) =>
  tokensOf(status)
    .filter((t) => t.startsWith('rounded') || t.startsWith('rotate'))
    .sort()
    .join(' ');

describe('StatusBadge dot variant', () => {
  it('renders no visible text', () => {
    render(<StatusBadge status="fresh" variant="dot" />);
    expect(screen.getByRole('img').textContent).toBe('');
  });

  it('names the state for assistive tech', () => {
    render(<StatusBadge status="stale" variant="dot" />);
    expect(screen.getByRole('img', { name: 'Stale' })).toBeInTheDocument();
  });

  it('lets labelOverride drive the accessible name', () => {
    render(<StatusBadge status="building" variant="dot" labelOverride="Swarming" />);
    expect(screen.getByRole('img', { name: 'Swarming' })).toBeInTheDocument();
  });

  it('sets no title attribute', () => {
    // A `title` on a non-focusable span is mouse-only, and duplicates the
    // accessible name aria-label already supplies.
    render(<StatusBadge status="fresh" variant="dot" />);
    expect(screen.getByRole('img')).not.toHaveAttribute('title');
  });

  it('exports the geometry the activity dot reuses', () => {
    // ProjectRowIndicators imports this instead of re-typing it. 10px with a
    // surface-coloured ring so two adjacent marks stay separable.
    expect(statusBadgeModule.STATUS_DOT_BASE).toBe(
      'inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0',
    );
  });

  it('applies the invariant geometry and still merges a caller className', () => {
    const cls = classesOf(<StatusBadge status="fresh" variant="dot" className="ml-1" />);
    for (const token of INVARIANT_GEOMETRY) {
      expect(cls.split(/\s+/)).toContain(token);
    }
    expect(cls.split(/\s+/)).toContain('ml-1');
  });

  it('gives every state a distinct class list', () => {
    const seen = new Map<string, StatusState>();
    for (const status of ALL_STATES) {
      const cls = dotClasses(status);
      const clash = seen.get(cls);
      expect(clash, `${status} renders the same dot as ${clash}`).toBeUndefined();
      seen.set(cls, status);
    }
    expect(seen.size).toBe(ALL_STATES.length);
  });

  it('gives every state a distinct fill class', () => {
    // pending/cancelled/disabled used to collapse onto one treatment. No two
    // tones may share a fill, so eight states means eight fills.
    const seen = new Map<string, StatusState>();
    for (const status of ALL_STATES) {
      const fill = fillOf(status);
      expect(fill, `${status} has no bg-* fill`).toBeTruthy();
      const clash = seen.get(fill as string);
      expect(clash, `${status} shares fill ${fill} with ${clash}`).toBeUndefined();
      seen.set(fill as string, status);
    }
    expect(seen.size).toBe(ALL_STATES.length);
  });

  it("never paints a dot in the selected row's own background", () => {
    // The selected row is `bg-surface-raised`. The pill map gives
    // pending/cancelled/disabled exactly that fill, which would make the most
    // common state invisible on the row it matters most on.
    for (const status of ALL_STATES) {
      expect(dotClasses(status)).not.toContain('bg-surface-raised');
    }
  });

  it('uses solid fills: no alpha, no opacity modifier, no pulse', () => {
    for (const status of ALL_STATES) {
      const cls = dotClasses(status);
      expect(cls, `${status} carries an alpha fill`).not.toMatch(/-\d{2,3}\/\d+\b/);
      expect(cls, `${status} carries an opacity modifier`).not.toMatch(/(?:^|\s|:)opacity-/);
      // animate-pulse drives opacity to .5 for half of every cycle, which
      // composites the fill toward the ground exactly like an alpha fill does.
      expect(cls, `${status} pulses`).not.toContain('animate-pulse');
    }
  });

  it('clears WCAG 1.4.11 (3:1 non-text) on both --surface grounds', () => {
    for (const status of ALL_STATES) {
      const fill = fillOf(status) as string;
      const hex = FILL_HEX[fill];
      expect(hex, `no verified hex recorded for ${fill} (${status})`).toBeTruthy();
      const rgb = toRgb(hex);
      expect(
        contrast(rgb, GROUNDS.light),
        `${status} (${fill}) on the light ground`,
      ).toBeGreaterThanOrEqual(3);
      expect(
        contrast(rgb, GROUNDS.dark),
        `${status} (${fill}) on the dark ground`,
      ).toBeGreaterThanOrEqual(3);
    }
  });

  it('never lets two of fresh/stale/error share a glyph', () => {
    // Green, amber and red converge under red-green colour blindness, so the
    // three health states are the pairs that most need a non-colour axis.
    const glyphs = (['fresh', 'stale', 'error'] as StatusState[]).map(glyphOf);
    expect(new Set(glyphs).size, `glyphs were ${JSON.stringify(glyphs)}`).toBe(3);
  });

  it('marks building with motion rather than with a tone change', () => {
    const cls = dotClasses('building');
    // A spin is a transform: unlike a pulse it never changes opacity, so the
    // measured 3:1 holds through the whole cycle. motion-safe: honours
    // prefers-reduced-motion, where the cyan square still reads on hue alone.
    expect(cls).toContain('motion-safe:animate-spin');
    expect(glyphOf('building')).not.toBe('rounded-full');
  });

  it('never collides with the activity dot beside it', () => {
    for (const status of ALL_STATES) {
      const tokens = new Set(tokensOf(status));
      for (const tone of ACTIVITY_TONES) {
        const wholeTone = tone.split(' ').every((t) => tokens.has(t));
        expect(wholeTone, `${status} collides with the activity dot`).toBe(false);
      }
    }
  });

  it('uses only colour utilities both tailwind configs resolve', () => {
    // The dashboard tailwind config maps no destructive/secondary/accent/input
    // colour, and surface-elevated/-muted/-base/-sunken exist in neither config.
    // A class naming one compiles to nothing in the shipped app while rendering
    // fine in Storybook. The default palette (emerald/amber/cyan/slate/violet/
    // fuchsia/red/zinc) survives in both, because both extend `theme.colors`
    // rather than replacing it.
    const UNMAPPED =
      /\b(?:bg|text|border|ring)-(?:destructive|secondary|accent|input|surface-elevated|surface-muted|surface-base|surface-sunken)\b/;
    for (const status of ALL_STATES) {
      expect(dotClasses(status)).not.toMatch(UNMAPPED);
    }
  });
});

describe('StatusBadge badge variant uses WCAG 2.2 AA semantic tokens', () => {
  it('still renders a labelled pill by default', () => {
    render(<StatusBadge status="fresh" />);
    expect(screen.getByText('Fresh')).toBeInTheDocument();
  });

  it('still honours labelOverride', () => {
    render(<StatusBadge status="building" labelOverride="Swarming" />);
    expect(screen.getByText('Swarming')).toBeInTheDocument();
  });

  it('still renders an empty pill when showLabel is false', () => {
    const { container } = render(<StatusBadge status="fresh" showLabel={false} />);
    expect((container.firstElementChild as HTMLElement).textContent).toBe('');
  });

  it('uses semantic Light/Dark status tokens and motion-safe pulse', () => {
    expect(classesOf(<StatusBadge status="fresh" />)).toContain(
      'bg-success-muted text-success-foreground border-success/35',
    );
    expect(classesOf(<StatusBadge status="stale" />)).toContain(
      'bg-warning-muted text-warning-foreground border-warning/35',
    );
    expect(classesOf(<StatusBadge status="error" />)).toContain(
      'bg-error-muted text-error-foreground border-error/35',
    );
    const building = classesOf(<StatusBadge status="building" />);
    expect(building).toContain('bg-info-muted text-info-foreground border-info/35');
    expect(building).toContain('motion-safe:animate-pulse');
    expect(classesOf(<StatusBadge status="fresh" />)).toContain('text-xs');
  });
});
