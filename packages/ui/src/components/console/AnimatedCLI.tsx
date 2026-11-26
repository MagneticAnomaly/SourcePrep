"use client";

import { AnimatedDesktop } from './AnimatedDesktop';
import type { AnimatedDesktopProps } from './AnimatedDesktop';

/**
 * AnimatedCLI — legacy name, kept for every surface that imported it.
 *
 * The terminal and IDE animations were retired: the canonical SourcePrep
 * demo is now the Claude Desktop-style conversation. Both AnimatedCLI and
 * AnimatedIDE render the same AnimatedDesktop engine; the old `theme`
 * prop is accepted and ignored.
 */
export function AnimatedCLI({
  theme: _theme,
  contentClassName: _contentClassName,
  ...rest
}: AnimatedDesktopProps & { theme?: string; contentClassName?: string }) {
  return <AnimatedDesktop {...rest} />;
}

export type AnimatedCLIProps = AnimatedDesktopProps;
