/**
 * Task 1 guard — ProjectList colour classes.
 *
 * Source-inspection guard. Pattern: `trace/__tests__/statsSafeState.test.ts`
 * (anchor: `const SRC = readFileSync(`, hint `:24-27`) — the one test in
 * packages/ui that reads its own subject off disk, and the proof that
 * `__dirname` resolves under this vitest runner despite the package being
 * `"type": "module"` (package.json:5). `ModelCard.test.tsx` is NOT this
 * pattern: it imports and calls exported functions (hint `:16-17`).
 *
 * vitest.config.ts:14 sets `globals: false`, so describe/it/expect are imported.
 *
 * Two different defects are pinned here.
 *
 * 1. CLASSES THAT COMPILE TO NOTHING.
 *    `surface-elevated`, `surface-muted`, `surface-base`, `surface-sunken` are
 *    neither tokens in tokens/index.css nor colours in either tailwind.config.js.
 *    `destructive` IS a colour in packages/ui/tailwind.config.js (hint :127) and
 *    — after this same task's config fix — in src/prep/dashboard/tailwind.config.js
 *    too. This file still bans it, because contract §10's rule is unchanged:
 *    plan code writes `error`, and `--destructive` is literally `var(--error)`
 *    (tokens/index.css hint :200 light, :261 dark), so the two are the same
 *    colour and one spelling is enough.
 *    `var(--color-primary)` is dead everywhere: the token is `--primary`
 *    (tokens/index.css hint :191 light, :252 dark) and it holds a bare HSL
 *    triplet.
 *
 * 2. CLASSES THAT COMPILE BUT PAINT NOTHING.
 *    Swapping a dead class for a live one is not a fix if the live one resolves
 *    to the same colour as the ground beneath it. In dark, `--muted` is
 *    byte-identical to `--surface`; in light, `--muted` is byte-identical to
 *    `--surface-raised`. The second describe block therefore resolves the locked
 *    row's background class through the real token tables and asserts it differs
 *    from the list container's ground AND from the hover/selected ground, in
 *    BOTH themes.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const SRC = readFileSync(
  resolve(__dirname, '..', 'ProjectList.tsx'),
  'utf-8',
);

const CSS = readFileSync(
  resolve(__dirname, '..', '..', '..', 'tokens', 'index.css'),
  'utf-8',
);

/**
 * Merge every declaration block whose selector text contains `selector`, in
 * source order — the same way the cascade resolves them. tokens/index.css
 * declares `:root` eight times (hints `:24, :42, :73, :102, :117, :131, :149,
 * :168`) and the dark block once (`.dark,` / `[data-theme="dark"] {`, hints
 * `:228-229`). No block nests, so a flat brace scan is sufficient; verified
 * against the file's brace map.
 */
function tokenMap(selector: string): Record<string, string> {
  const map: Record<string, string> = {};
  let from = 0;
  for (;;) {
    const at = CSS.indexOf(selector, from);
    if (at === -1) break;
    const open = CSS.indexOf('{', at);
    const close = CSS.indexOf('}', open);
    if (open === -1 || close === -1) break;
    for (const line of CSS.slice(open + 1, close).split('\n')) {
      const decl = /^\s*(--[a-z0-9-]+)\s*:\s*([^;]+);/.exec(line);
      if (decl) map[decl[1]] = decl[2].trim();
    }
    from = close + 1;
  }
  return map;
}

const THEMES: Array<[string, Record<string, string>]> = [
  ['light', tokenMap(':root')],
  ['dark', tokenMap('[data-theme="dark"]')],
];

/** The bare `bg-*` class in a class string — ignores `hover:`/`focus:` variants. */
function bareBackground(classes: string): string | null {
  const m = /(?:^|\s)bg-([a-z-]+)(?:\/\d{1,3})?(?=\s|$)/.exec(classes);
  return m ? m[1] : null;
}

/**
 * The class string on the `isLocked &&` branch of the row's `cn(...)` call.
 * Single-quoted and containing a `bg-`, which distinguishes it from the two
 * double-quoted `isLocked && "opacity-40"` uses further down the file.
 */
const lockedBranch = /isLocked && '([^']*\bbg-[^']*)'/.exec(SRC)?.[1] ?? '';
const lockedBg = bareBackground(lockedBranch);

/** The ground class on the ProjectList container element. */
const containerBg = /flex flex-col h-full bg-([a-z-]+)/.exec(SRC)?.[1] ?? null;

const UNDEFINED_SURFACES = [
  'surface-elevated',
  'surface-muted',
  'surface-base',
  'surface-sunken',
];

describe('ProjectList colour classes compile', () => {
  for (const name of UNDEFINED_SURFACES) {
    it(`does not use the undefined class "${name}"`, () => {
      expect(SRC).not.toContain(name);
    });
  }

  it('still uses surface-raised, which is mapped in both tailwind configs', () => {
    expect(SRC).toContain('surface-raised');
  });

  it('uses no -destructive colour class (contract §10: plan code writes error)', () => {
    expect(SRC).not.toMatch(
      /\b(?:text|bg|border|ring|fill|stroke|from|via|to)-destructive\b/,
    );
  });

  it('references no var(--color-*) variable (the token is --primary)', () => {
    expect(SRC).not.toMatch(/var\(--color-[a-z-]+\)/);
  });
});

describe('ProjectList locked-row ground resolves to a visible token', () => {
  it('names a bare background class on the isLocked branch', () => {
    expect(lockedBranch).not.toBe('');
    expect(lockedBg).not.toBeNull();
  });

  it('names a bare background class on the list container', () => {
    expect(containerBg).not.toBeNull();
  });

  for (const [theme, tokens] of THEMES) {
    it(`resolves both grounds to declared tokens in the ${theme} theme`, () => {
      expect(tokens[`--${lockedBg}`]).toBeDefined();
      expect(tokens[`--${containerBg}`]).toBeDefined();
    });

    it(`keeps the locked ground distinct in the ${theme} theme`, () => {
      const locked = tokens[`--${lockedBg}`];
      expect(locked).toBeDefined();
      // Distinct from the list container's ground…
      expect(locked).not.toBe(tokens[`--${containerBg}`]);
      // …and from the hover / selected ground, or locked would read as selected.
      expect(locked).not.toBe(tokens['--surface-raised']);
    });
  }

  it('carries a non-transparent left rail, so the light theme has a cue too', () => {
    expect(lockedBranch).toContain('border-l-border');
  });
});
