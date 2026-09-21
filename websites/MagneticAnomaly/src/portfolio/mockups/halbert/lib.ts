// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2024-2026 Eric Bintner and Halbert Contributors
//
// Vendored from the Halbert design system's src/lib.ts — only `cx`, the one
// helper the voice mark pulls in. The rest of that file (Slot and friends)
// has no consumer here.

/** Join class names, dropping falsy entries. No dependency needed for this. */
export function cx(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(' ')
}