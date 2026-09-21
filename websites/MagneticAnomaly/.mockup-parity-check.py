"""Mobile parity test for the portfolio panels' desktop mockup state.

INVARIANT (derived from SourcePrep, the template that renders correctly):
  On mobile (<768px), once a panel's inner-anim has fully revealed its
  desktop state, the DesktopFrame must be
    - the FULL width of the mockup column, and
    - TOP-FLUSH with the mockup column.
  SourcePrep satisfies this by construction (its DesktopFrame is a direct
  child of a `max-md:items-start` column). The two hybrids (Halbert =
  tablet->desktop, Applivation = phones->desktop) must match it.
"""
import json, sys
from playwright.sync_api import sync_playwright

URL = "http://localhost:5175/"
WIDTHS = [375, 390, 430, 540, 640, 767]
HEIGHT = 844
TOTAL_UNITS = 20
PANELS = {0: "halbert", 1: "applivation", 2: "sourceprep"}
TOL = 6.0  # px

MEASURE = r"""
(idx) => {
  const N = idx + 1;
  const panel = document.querySelector('.app-panel-' + N);
  if (!panel) return {error: 'no panel ' + N};
  const r = (el) => { const b = el.getBoundingClientRect();
    return {x:+b.x.toFixed(1), y:+b.y.toFixed(1), w:+b.width.toFixed(1),
            h:+b.height.toFixed(1), bottom:+b.bottom.toFixed(1)}; };
  const card = panel.querySelector('.payload-card');
  const row  = card.querySelector(':scope > div.relative.z-10');
  const mockCol = row.children[1];
  // the one DesktopFrame that is actually rendered on this breakpoint
  const dk = Array.from(panel.querySelectorAll('div[class*="aspect-[1078/799]"]'))
                  .filter(el => el.getBoundingClientRect().width > 0);
  if (dk.length !== 1) return {error: 'expected 1 rendered desktop, got ' + dk.length};
  // VISIBLE fraction: intersect the desktop's rect with every clipping ancestor.
  const el = dk[0]; let box = el.getBoundingClientRect();
  let t = box.top, b = box.bottom, l = box.left, rt = box.right;
  for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
    const cs = getComputedStyle(a);
    if (cs.overflow === 'hidden' || cs.overflowY === 'hidden' || cs.overflowX === 'hidden') {
      const ab = a.getBoundingClientRect();
      t = Math.max(t, ab.top); b = Math.min(b, ab.bottom);
      l = Math.max(l, ab.left); rt = Math.min(rt, ab.right);
    }
  }
  const visArea = Math.max(0, b - t) * Math.max(0, rt - l);
  const fullArea = box.width * box.height;
  return {col: r(mockCol), desktop: r(el), card: r(card),
          visible: fullArea ? +(visArea / fullArea).toFixed(4) : 0};
}
"""

def run():
    failures, rows = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for W in WIDTHS:
            pg = b.new_page(viewport={"width": W, "height": HEIGHT})
            pg.goto(URL, wait_until="load"); pg.wait_for_timeout(3500)
            st = pg.evaluate("() => { const t = window.__ST.getById('st-payloads');"
                             "return {start: t.start, end: t.end}; }")
            for i, nm in PANELS.items():
                y = st["start"] + ((i * 4 + 2.0) / TOTAL_UNITS) * (st["end"] - st["start"])
                pg.evaluate("(y) => { const sm = window.ScrollSmoother?.get?.();"
                            "sm ? sm.scrollTop(y, true) : window.scrollTo(0, y); }", y)
                pg.wait_for_timeout(900)
                m = pg.evaluate(MEASURE, i)
                if m.get("error"):
                    failures.append(f"[{W}px] {nm}: {m['error']}"); continue
                col, dkr, card = m["col"], m["desktop"], m["card"]
                dw, dy = dkr["w"] - col["w"], dkr["y"] - col["y"]
                vis = m["visible"]
                rows.append(f"  {W}px {nm:<12} col w={col['w']:>6.1f} y={col['y']:>6.1f} | "
                            f"desktop w={dkr['w']:>6.1f} y={dkr['y']:>6.1f} | "
                            f"Δw={dw:>+7.1f} Δy={dy:>+7.1f} vis={vis*100:>5.1f}%")
                if abs(dw) > TOL:
                    failures.append(f"[{W}px] {nm}: desktop width {dkr['w']:.1f} != column width "
                                    f"{col['w']:.1f} (Δ{dw:+.1f})")
                if abs(dy) > TOL:
                    failures.append(f"[{W}px] {nm}: desktop top {dkr['y']:.1f} != column top "
                                    f"{col['y']:.1f} (Δ{dy:+.1f} — sits low)")
                if vis < 0.995:
                    failures.append(f"[{W}px] {nm}: only {vis*100:.1f}% of the desktop is visible "
                                    f"— the rest is clipped by an overflow-hidden ancestor")
            pg.close()
        b.close()
    print("\n".join(rows))
    print()
    if failures:
        print(f"FAIL ({len(failures)}):"); [print("  -", f) for f in failures]; return 1
    print("PASS — all panels match the SourcePrep invariant."); return 0

sys.exit(run())
