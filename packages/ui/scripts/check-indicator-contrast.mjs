/**
 * WCAG 1.4.11 (non-text contrast, 3:1) gate for the project row's indicator strip.
 *
 *   node packages/ui/scripts/check-indicator-contrast.mjs
 *
 * Companion to check-dot-contrast.mjs, which gates StatusBadge's `dot` tone map.
 * That one measures raw Tailwind palette shades; this one measures the SEMANTIC
 * tokens ProjectRowIndicators paints with, read straight out of
 * src/tokens/index.css, so a token reshade fails here instead of silently
 * invalidating the table in the plan.
 *
 * Light is the app's default theme (src/prep/dashboard/src/App.tsx —
 * `(localStorage.getItem('prep_ui_mode') as 'light' | 'dark') ?? 'light'`), so
 * every mark is measured against BOTH themes. Grounds:
 *   - `--surface`        every dot: STATUS_DOT_BASE carries `ring-1 ring-surface`,
 *                        so the colour adjacent to a dot is --surface whatever the
 *                        row underneath is doing.
 *   - `--surface-raised` the selected row's ground; the lucide glyphs have no ring
 *   - `--background`     the locked row's ground after Task 1 (contract §4)
 *
 * Exits 1 on any mark below 3:1.
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const CSS = readFileSync(resolve(HERE, '../src/tokens/index.css'), 'utf8');

const DARK_AT = CSS.indexOf('[data-theme="dark"] {');
if (DARK_AT < 0) throw new Error('no [data-theme="dark"] block in tokens/index.css');

/** Last light declaration wins (the file layers several :root blocks); first dark one. */
function token(name) {
  const re = new RegExp(`--${name}:\\s*(\\d+(?:\\.\\d+)?)\\s+(\\d+(?:\\.\\d+)?)%\\s+(\\d+(?:\\.\\d+)?)%`, 'g');
  const grab = (text, last) => {
    let m, hit = null;
    while ((m = re.exec(text)) !== null) { hit = m; if (!last) break; }
    re.lastIndex = 0;
    return hit;
  };
  const l = grab(CSS.slice(0, DARK_AT), true);
  const d = grab(CSS.slice(DARK_AT), false);
  if (!l || !d) throw new Error(`--${name} is not a bare HSL triplet in both themes`);
  return { light: hsl(+l[1], +l[2], +l[3]), dark: hsl(+d[1], +d[2], +d[3]) };
}

function hsl(h, s, l) {
  s /= 100; l /= 100;
  const k = (n) => (n + h / 30) % 12;
  const a = s * Math.min(l, 1 - l);
  const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
  return [f(0), f(8), f(4)].map((v) => Math.round(v * 255));
}
const srgb = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
const lum = ([r, g, b]) => 0.2126 * srgb(r) + 0.7152 * srgb(g) + 0.0722 * srgb(b);
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const hex = (c) => '#' + c.map((v) => v.toString(16).padStart(2, '0')).join('');
/** An `opacity-*` modifier or an alpha fill composites the mark toward its ground. */
const over = (c, g, a) => c.map((v, i) => Math.round(a * v + (1 - a) * g[i]));

const GROUNDS = ['surface', 'surface-raised', 'background'].map((n) => [n, token(n)]);

// Every mark the strip paints. `ring` marks carry ring-1 ring-surface, so they are
// measured on --surface only; the lucide glyphs sit on the bare row ground.
const MARKS = [
  { mark: 'activity dot / active',   token: 'primary',     ring: true },
  { mark: 'activity dot / inactive', token: 'text-muted',  ring: true },
  { mark: 'lock glyph',              token: 'text-muted' },
  { mark: 'auto-build glyph',        token: 'text-muted' },
  { mark: 'priority glyph',          token: 'primary' },
  { mark: 'queued glyph',            token: 'error' },
  { mark: 'group hairline',          token: 'text-muted' },
];

// Tones this task measured and rejected, plus the two composites the row applies
// today. Recorded so every rejection stays checkable rather than becoming a claim
// in a plan document nobody can re-run.
const REJECTED = [
  { mark: 'inactive dot / lock: border-text-subtle', token: 'text-subtle', alpha: 1 },
  { mark: 'queued glyph: text-error opacity-60',     token: 'error',       alpha: 0.6 },
  { mark: 'hairline: bg-border',                     token: 'border',      alpha: 1 },
  // What ProjectList.tsx ships TODAY: opacity-60 on the <button> AND opacity-60
  // on the <Star> inside it, so the red is composited twice (0.6 * 0.6 = 0.36).
  { mark: 'queued star as shipped (.6 x .6)',        token: 'error',       alpha: 0.36 },
  // T4-TODO-5: the row's LEFT group is wrapped in opacity-40 on a locked row, and
  // every tone on this strip collapses there. This is why hand-off #8 puts the
  // strip in the RIGHT-hand group.
  { mark: 'locked opacity-40: --text-muted',         token: 'text-muted',  alpha: 0.4 },
  { mark: 'locked opacity-40: --primary',            token: 'primary',     alpha: 0.4 },
  { mark: 'locked opacity-40: --error',              token: 'error',       alpha: 0.4 },
];

const f2 = (n) => n.toFixed(2);
let failed = 0;

for (const [gname, ground] of GROUNDS) {
  console.log(`\nground --${gname}: light ${hex(ground.light)}  dark ${hex(ground.dark)}`);
  for (const m of MARKS) {
    if (m.ring && gname !== 'surface') continue;
    const c = token(m.token);
    const rl = ratio(c.light, ground.light);
    const rd = ratio(c.dark, ground.dark);
    const bad = rl < 3 || rd < 3;
    if (bad) failed++;
    console.log(
      `  ${m.mark.padEnd(26)} --${m.token.padEnd(12)} light ${f2(rl)}  dark ${f2(rd)}  ${bad ? 'FAIL' : 'ok'}`,
    );
  }
}

console.log('\nrejected tones (must stay below 3:1 on --surface, or this table is stale):');
for (const r of REJECTED) {
  const c = token(r.token);
  const g = token('surface');
  const rl = ratio(over(c.light, g.light, r.alpha), g.light);
  const rd = ratio(over(c.dark, g.dark, r.alpha), g.dark);
  console.log(`  ${r.mark.padEnd(40)} light ${f2(rl)}  dark ${f2(rd)}`);
}

console.log(
  failed === 0
    ? '\nall marks clear WCAG 1.4.11 (3:1) in both themes'
    : `\n${failed} mark/ground combination(s) below 3:1`,
);
process.exit(failed === 0 ? 0 : 1);
