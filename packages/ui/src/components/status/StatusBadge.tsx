import type { StatusState } from '../../types';
import { cn } from '../../lib/utils';

export interface StatusBadgeProps {
  status: StatusState;
  className?: string;
  showLabel?: boolean;
  labelOverride?: string;
  /**
   * 'badge' (default) is the labelled pill. 'dot' is the dense-row form: a
   * wordless 10px indicator whose label moves to `aria-label`, so the state is
   * still announced even though no text is painted.
   */
  variant?: 'badge' | 'dot';
}

// Tones use the Tailwind palette directly (emerald/amber/sky/red) with the
// text at the 300 shade (~75% lightness) so it stays legible on the faint
// /10 tinted backgrounds in dark mode. The semantic `--success` etc. tokens
// resolve to medium-lightness greens (~50%) which produced unreadable
// green-on-green when paired with their own /10 tint; using a paired shade
// from the same hue family fixes the contrast without theme work.
// Trade-off: status tones are no longer remapped by theme switches — if we
// want themable status colors later, introduce per-tone `--{tone}-foreground`
// tokens and swap back to the semantic class names.
const statusConfig: Record<StatusState, { label: string; classes: string }> = {
  fresh: {
    label: 'Fresh',
    classes: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/40'
  },
  stale: {
    label: 'Stale',
    classes: 'bg-amber-500/10 text-amber-300 border-amber-500/40'
  },
  building: {
    label: 'Building',
    classes: 'bg-sky-500/10 text-sky-300 border-sky-500/40 animate-pulse'
  },
  pending: {
    label: 'Pending',
    classes: 'bg-surface-raised text-text-muted border-border'
  },
  paused: {
    label: 'Paused',
    classes: 'bg-amber-500/10 text-amber-300 border-amber-500/40'
  },
  cancelled: {
    label: 'Cancelled',
    classes: 'bg-surface-raised text-text-muted border-border line-through'
  },
  error: {
    label: 'Error',
    classes: 'bg-red-500/10 text-red-300 border-red-500/40'
  },
  disabled: {
    label: 'Disabled',
    classes: 'bg-surface-raised text-text-subtle border-border opacity-60'
  },
};

/**
 * Geometry for the `dot` variant, exported so the project row's activity
 * indicator imports this one string instead of re-typing it. The two dots sit
 * side by side and must stay the same size and shape while never sharing a
 * tone, so tone is deliberately NOT part of this constant.
 *
 * 10px rather than 8px, and `ring-1 ring-surface` rather than nothing, so two
 * adjacent marks stay separable at the row's density. `border` stays in the
 * base because the activity dot's inactive tone is an outline
 * (`bg-transparent border-text-subtle`) and needs a width to paint.
 */
export const STATUS_DOT_BASE =
  'inline-block w-2.5 h-2.5 rounded-full border ring-1 ring-surface shrink-0';

// A dot has no text, so it cannot reuse `statusConfig.classes`: those tones put
// the colour in `text-*-300` over a 10% fill (see the comment above), which on a
// childless span leaves a near-invisible wash — and pending/cancelled/disabled
// all collapse onto `bg-surface-raised`, which is the selected row's own
// background. Hence a second map rather than a refactor of the first: every
// string above stays byte-identical.
//
// CONTRAST. Light is the app's default theme, so each fill must clear WCAG
// 1.4.11 (3:1 non-text) against BOTH `--surface` grounds — white and
// `217 33% 17%`. That band is narrow (relative luminance 0.16–0.30) and the
// semantic tokens miss it: `--success` is 2.30:1 on white, `--warning` 2.13:1,
// `--info` 2.86:1, `--text-subtle` 2.71:1, `--border` 1.33:1. These tones are
// therefore palette shades picked by measurement, not tokens picked by name.
// Re-derive the numbers with `node packages/ui/scripts/check-dot-contrast.mjs`;
// the test asserts them on every run.
//
// SOLID FILLS ONLY. No `/alpha`, no `opacity-*`, and no `animate-pulse`: pulse
// drives opacity to .5 for half of every cycle, and no palette colour clears 3:1
// on both grounds once composited at .5 (the script's `--all` mode proves it).
// `building` therefore signals progress with `motion-safe:animate-spin`, a
// transform that never touches opacity.
//
// GLYPH AXIS. Colour alone would be WCAG 1.4.1. Three glyphs carry a second
// channel — disc (`rounded-full`, inherited from the base), square
// (`rounded-[2px]`), diamond (`rounded-[1px] rotate-45`) — assigned so that no
// two states a colour-blind reader could confuse share one: fresh/stale/error
// (green/amber/red, the classic red-green collapse) get three different glyphs,
// and the two greys (pending slate, disabled zinc) sit in different groups.
//
// No tone here uses `primary`, and none is `bg-transparent`: those are the
// activity dot's two tones and it sits immediately beside this one.
const statusDotConfig: Record<StatusState, string> = {
  // disc — settled
  fresh: 'bg-emerald-600 border-emerald-600',
  paused: 'bg-violet-500 border-violet-500',
  disabled: 'bg-zinc-500 border-zinc-500',
  // square — a job exists
  stale: 'bg-amber-600 border-amber-600 rounded-[2px]',
  building: 'bg-cyan-600 border-cyan-600 rounded-[2px] motion-safe:animate-spin',
  cancelled: 'bg-fuchsia-600 border-fuchsia-600 rounded-[2px]',
  // diamond — blocked or failed
  pending: 'bg-slate-500 border-slate-500 rounded-[1px] rotate-45',
  error: 'bg-red-600 border-red-600 rounded-[1px] rotate-45',
};

/**
 * StatusBadge - Displays index/build status
 * 
 * Maps StatusState to appropriate semantic theme colors.
 */
export function StatusBadge({
  status,
  className,
  showLabel = true,
  labelOverride,
  variant = 'badge',
}: StatusBadgeProps) {
  const config = statusConfig[status];
  const label = labelOverride ?? config.label;

  if (variant === 'dot') {
    return (
      <span
        role="img"
        aria-label={label}
        className={cn(STATUS_DOT_BASE, statusDotConfig[status], className)}
      />
    );
  }

  return (
    <span
      className={cn(
        'inline-flex items-center justify-center rounded-full px-2.5 py-0.5 text-xs font-medium border',
        config.classes,
        className
      )}
    >
      {showLabel && label}
    </span>
  );
}
