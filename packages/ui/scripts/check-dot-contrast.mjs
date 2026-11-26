/**
 * WCAG 1.4.11 (non-text contrast, 3:1) gate for StatusBadge's `dot` tone map.
 *
 *   node packages/ui/scripts/check-dot-contrast.mjs          # check the shipped tones
 *   node packages/ui/scripts/check-dot-contrast.mjs --all    # every palette entry that clears both
 *
 * Light is the app's default theme (src/prep/dashboard/src/App.tsx —
 * `(localStorage.getItem('prep_ui_mode') as 'light' | 'dark') ?? 'light'`), so a
 * dot tone has to clear 3:1 against BOTH `--surface` grounds, not just the dark
 * one. Solid fills only: an alpha fill composites toward the ground, and
 * `animate-pulse` drops opacity to .5 for half of every cycle, which is the same
 * defect with a timer on it — `--all` below proves no palette colour survives it.
 *
 * The hex values are not typed in here twice: they are read back out of the test
 * file, so a Tailwind upgrade that reshades the palette fails this script instead
 * of silently invalidating the table the test asserts against.
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const TEST_FILE = resolve(HERE, '../src/components/status/__tests__/StatusBadge.test.tsx');

const srgb = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
const lum = ([r, g, b]) => 0.2126 * srgb(r) + 0.7152 * srgb(g) + 0.0722 * srgb(b);
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const toHex = (c) => '#' + c.map((v) => v.toString(16).padStart(2, '0')).join('');
function hsl(h, s, l) {
  s /= 100; l /= 100;
  const k = (n) => (n + h / 30) % 12;
  const a = s * Math.min(l, 1 - l);
  const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
  return [f(0), f(8), f(4)].map((v) => Math.round(v * 255));
}

// packages/ui/src/tokens/index.css — `--surface: 0 0% 100%` (light) and
// `--surface: 232 48% 12%` (dark).
const LIGHT = hsl(0, 0, 100);
const DARK = hsl(232, 48, 12);
const f2 = (n) => n.toFixed(2);

console.log(`grounds: light ${toHex(LIGHT)}  dark ${toHex(DARK)}`);
console.log(
  `a solid fill clears 3:1 on both iff its relative luminance is in ` +
  `[${f2(3 * (lum(DARK) + 0.05) - 0.05)}, ${f2(1.05 / 3 - 0.05)}]`,
);

const { default: palette } = await import('tailwindcss/colors.js');
const paletteHex = (cls) => {
  const m = /^bg-([a-z]+)-(\d{2,3})$/.exec(cls);
  if (!m) return null;
  const fam = palette[m[1]];
  return typeof fam?.[m[2]] === 'string' ? fam[m[2]] : null;
};

if (process.argv.includes('--all')) {
  console.log('\nevery palette entry clearing 3:1 on BOTH grounds:');
  for (const fam of Object.keys(palette)) {
    const shades = palette[fam];
    if (!shades || typeof shades !== 'object') continue;
    for (const shade of Object.keys(shades)) {
      const h = shades[shade];
      if (typeof h !== 'string' || !/^#[0-9a-f]{6}$/i.test(h)) continue;
      const c = rgb(h);
      if (ratio(c, LIGHT) >= 3 && ratio(c, DARK) >= 3) {
        console.log(`  ${`${fam}-${shade}`.padEnd(14)} ${h}  ${f2(ratio(c, LIGHT))}  ${f2(ratio(c, DARK))}`);
      }
    }
  }
  // The pulse proof, recomputed rather than asserted.
  const over = (c, g, a) => c.map((v, i) => a * v + (1 - a) * g[i]);
  let pulseSurvivor = null;
  for (const fam of Object.keys(palette)) {
    const shades = palette[fam];
    if (!shades || typeof shades !== 'object') continue;
    for (const shade of Object.keys(shades)) {
      const h = shades[shade];
      if (typeof h !== 'string' || !/^#[0-9a-f]{6}$/i.test(h)) continue;
      const c = rgb(h);
      if (ratio(c, LIGHT) >= 3 && ratio(c, DARK) >= 3 &&
          ratio(over(c, LIGHT, 0.5), LIGHT) >= 3 && ratio(over(c, DARK, 0.5), DARK) >= 3) {
        pulseSurvivor = `${fam}-${shade}`;
      }
    }
  }
  console.log(
    `\nanimate-pulse trough (opacity .5): ` +
    (pulseSurvivor ? `survivor ${pulseSurvivor}` : 'NO palette colour clears 3:1 on both grounds — pulse is unusable here'),
  );
}

const source = readFileSync(TEST_FILE, 'utf8');
const table = [...source.matchAll(/'(bg-[a-z]+-\d{2,3})':\s*'(#[0-9a-f]{6})'/g)];
if (table.length === 0) {
  console.error(`\nno FILL_HEX table found in ${TEST_FILE}`);
  process.exit(1);
}

console.log('\nshipped dot tones:');
console.log('  class'.padEnd(20), 'hex'.padEnd(9), 'light'.padEnd(7), 'dark'.padEnd(7), 'verdict');
let failed = 0;
for (const [, cls, hexInTest] of table) {
  const fromPalette = paletteHex(cls);
  if (fromPalette && fromPalette.toLowerCase() !== hexInTest.toLowerCase()) {
    console.error(`  ${cls}: test says ${hexInTest}, tailwind says ${fromPalette} — palette drift`);
    failed++;
    continue;
  }
  const c = rgb(hexInTest);
  const rl = ratio(c, LIGHT);
  const rd = ratio(c, DARK);
  const ok = rl >= 3 && rd >= 3;
  if (!ok) failed++;
  console.log(`  ${cls.padEnd(20)}${hexInTest.padEnd(9)}${f2(rl).padEnd(7)}${f2(rd).padEnd(7)}${ok ? 'PASS both' : 'FAIL'}`);
}
console.log(failed === 0 ? `\nall ${table.length} tones clear 3:1 on both grounds` : `\n${failed} tone(s) FAILED`);
process.exit(failed === 0 ? 0 : 1);
