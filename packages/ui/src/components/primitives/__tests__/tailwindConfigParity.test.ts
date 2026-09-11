/**
 * Task 1 guard — the two Tailwind colour maps must agree on `destructive`.
 *
 * Same source-inspection pattern as ProjectList.tokens.test.ts (precedent:
 * trace/__tests__/statsSafeState.test.ts). It reads text off disk rather than
 * importing the configs, because they live outside this package's Vite root and
 * a dynamic import across that boundary is a resolution risk the guard does not
 * need to take.
 *
 * WHY THIS EXISTS. The shipped dashboard compiles packages/ui's classes with
 * src/prep/dashboard/tailwind.config.js (its content globs include
 * "../../../packages/ui/src/**", hint :7). Storybook compiles them with
 * packages/ui/tailwind.config.js. The two maps had silently diverged, so
 * `variant="destructive"` rendered correctly in Storybook and emitted no CSS at
 * all in the product — proven by compiling the class list through the real
 * config with tailwindcss 3.4.19. ConfirmDialog's confirm button defaults to
 * that variant and is this plan's delete/archive confirmation surface
 * (contract §8), so the divergence has to be closed and then held closed.
 *
 * `__dirname` -> packages/ui/src/components/primitives/__tests__, so six `..`
 * reach the repo root.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const REPO = resolve(__dirname, '..', '..', '..', '..', '..', '..');
const UI_CONFIG = readFileSync(resolve(REPO, 'packages/ui/tailwind.config.js'), 'utf-8');
const APP_CONFIG = readFileSync(resolve(REPO, 'src/prep/dashboard/tailwind.config.js'), 'utf-8');
const TOKENS = readFileSync(resolve(__dirname, '..', '..', '..', 'tokens', 'index.css'), 'utf-8');
const BUTTON = readFileSync(resolve(__dirname, '..', 'Button.tsx'), 'utf-8');
const DIALOG = readFileSync(resolve(__dirname, '..', 'ConfirmDialog.tsx'), 'utf-8');

const DESTRUCTIVE_BLOCK =
  /destructive:\s*\{\s*DEFAULT:\s*'hsl\(var\(--destructive\)\)',\s*foreground:\s*'hsl\(var\(--destructive-foreground\)\)',\s*\}/;

describe('ConfirmDialog still depends on the destructive Button variant', () => {
  it("ConfirmDialog's confirm button defaults to variant='destructive'", () => {
    expect(DIALOG).toMatch(/variant\s*=\s*'destructive'/);
    expect(DIALOG).toContain('variant={variant}');
  });

  it('the destructive variant paints with bg-destructive / text-destructive-foreground', () => {
    const variant = /destructive:\s*"([^"]*)"/.exec(BUTTON)?.[1] ?? '';
    expect(variant).toContain('bg-destructive');
    expect(variant).toContain('text-destructive-foreground');
  });
});

describe('both Tailwind configs map destructive', () => {
  it('packages/ui/tailwind.config.js maps it', () => {
    expect(UI_CONFIG).toMatch(DESTRUCTIVE_BLOCK);
  });

  it('src/prep/dashboard/tailwind.config.js maps it too', () => {
    expect(APP_CONFIG).toMatch(DESTRUCTIVE_BLOCK);
  });
});

describe('the tokens the mapping points at are declared in both themes', () => {
  for (const name of ['--destructive', '--destructive-foreground']) {
    it(`${name} is declared twice (light :root and the dark block)`, () => {
      const hits = TOKENS.match(new RegExp(`^\\s*${name}:`, 'gm')) ?? [];
      expect(hits.length).toBeGreaterThanOrEqual(2);
    });
  }
});
