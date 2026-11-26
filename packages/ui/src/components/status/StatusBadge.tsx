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

// Semantic status pill tokens (tokens/index.css) pair `-muted` backgrounds with
// `-foreground` text so every variant clears WCAG 2.2 AA (>=4.5:1) in BOTH
// Light Mode (6.06-6.64:1) and Dark Mode (7.13-9.92:1). Animations are guarded
// with `motion-safe:` so prefers-reduced-motion never pulses.
const statusConfig: Record<StatusState, { label: string; classes: string }> = {
  fresh: {
    label: 'Fresh',
    classes: 'bg-success-muted text-success-foreground border-success/35',
  },
  stale: {
    label: 'Stale',
    classes: 'bg-warning-muted text-warning-foreground border-warning/35',
  },
  building: {
    label: 'Building',
    classes: 'bg-info-muted text-info-foreground border-info/35 motion-safe:animate-pulse',
  },
  pending: {
    label: 'Pending',
    classes: 'bg-surface-raised text-text-muted border-border',
  },
  paused: {
    label: 'Paused',
    classes: 'bg-warning-muted text-warning-foreground border-warning/35',
  },
  cancelled: {
    label: 'Cancelled',
    classes: 'bg-surface-raised text-text-muted border-border line-through',
  },
  error: {
    label: 'Error',
    classes: 'bg-error-muted text-error-foreground border-error/35',
  },
  disabled: {
    label: 'Disabled',
    classes: 'bg-surface-raised text-text-subtle border-border',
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

// A dot has no text, so it uses solid palette fills calibrated to clear WCAG
// 1.4.11 (3:1 non-text) against BOTH `--surface` grounds — light (`#ffffff`)
// and dark (`232 48% 12%` / `#10142d`). Re-verify with
// `node packages/ui/scripts/check-dot-contrast.mjs`; StatusBadge.test.tsx
// asserts them on every run.
//
// SOLID FILLS ONLY. No `/alpha`, no `opacity-*`, and no `animate-pulse`: pulse
// drives opacity to .5 for half of every cycle, dropping below 3:1 on light.
// `building` signals progress with `motion-safe:animate-spin`, a transform
// that never touches opacity and honours prefers-reduced-motion.
//
// GLYPH AXIS (WCAG 1.4.1): Three glyphs carry a second channel — disc
// (`rounded-full`), square (`rounded-[2px]`), diamond (`rounded-[1px] rotate-45`)
// so fresh/stale/error never share a glyph.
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
 * Maps StatusState to WCAG 2.2 AA semantic theme colors in both Light and Dark modes.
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
        'inline-flex items-center justify-center rounded-full px-2.5 py-0.5 text-xs font-medium border leading-4',
        config.classes,
        className,
      )}
    >
      {showLabel && label}
    </span>
  );
}
