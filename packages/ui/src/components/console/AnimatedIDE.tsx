"use client";

import { AnimatedDesktop } from './AnimatedDesktop';
import type { AnimatedDesktopProps } from './AnimatedDesktop';

/**
 * AnimatedIDE — legacy name, kept for every surface that imported it.
 *
 * The IDE split-pane animation was retired alongside the terminal one: the
 * canonical SourcePrep demo is now the Claude Desktop-style conversation,
 * rendered by the shared AnimatedDesktop engine.
 */
export function AnimatedIDE(props: AnimatedDesktopProps) {
  return <AnimatedDesktop {...props} />;
}

export type AnimatedIDEProps = AnimatedDesktopProps;
