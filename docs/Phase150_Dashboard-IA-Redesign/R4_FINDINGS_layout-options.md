# R4 Findings — Layout Engine & Density System

**Brief:** [`R4_layout-engine-density.md`](R4_layout-engine-density.md)
**Baseline:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) (measured 2026-09-04 against `main` @ `2691fc91`)
**Method:** source inspection of every cited file; library facts from npm registry / Bundlephobia / Can I use / MDN, retrieved 2026-09-04. No live re-measurement was performed — the baseline numbers were taken as given per the brief's rule 1. Where a baseline claim is *confirmed* by source, it is marked **confirmed**; where I added detail the baseline did not state, it is marked **new**.

This document separates **observation** (§§1–5, what is true) from **recommendation** (§6, what I think). `D1` and Eric choose.

---

## 1. Root-cause confirmations — three defects, shippable now

Each of the three measured defects is confirmed against source. The minimal fix for each is independent of the bigger fix-vs-replace decision and can ship behind the current `react-grid-layout` engine. **All three are flagged shippable now.**

### 1.1 The 200px unreachable clip at 1280×800 — **confirmed, shippable now**

**Verified cause.** `DashboardGrid.tsx:34` initializes `const [width, setWidth] = useState(1200)`. The grid renders at 1200px on first paint. The `ResizeObserver` at `DashboardGrid.tsx:40-47` fires asynchronously *after* first commit and calls `setWidth(entry.contentRect.width)`, but on a 1280px viewport (content column 1000px) the observed width is ~1000px and a re-commit is required to correct it. The correction did not occur unaided in the 40s baseline sample — consistent with the observer firing once at mount with a stale rect and not re-firing because no resize event happened.

The clip itself is enforced by `DashboardGrid.tsx:93`: the wrapper is `className={cn('prep-dashboard-grid w-full overflow-x-hidden', className)}`. `overflow-x-hidden` swallows the 200px overflow. The parent in `App.tsx` is `<main className="flex-1 overflow-auto p-6 scroll-smooth">` (`AppShell.tsx:42`), but because the grid child is `overflow-x-hidden` and `w-full`, `main.scrollWidth === main.clientWidth` and no horizontal scrollbar appears — exactly the baseline measurement.

**Minimal fix (independent of engine decision).** Two layers, both needed:

1. **Measure before paint.** Replace `useState(1200)` with a synchronous read in a `useLayoutEffect` that runs before the browser paints, falling back to the `ResizeObserver` for subsequent changes. Concretely:
   ```ts
   const [width, setWidth] = useState(() =>
     containerRef.current?.getBoundingClientRect().width ?? 0);
   useLayoutEffect(() => { /* setWidth from containerRef, then attach ResizeObserver */ }, []);
   ```
   A `0` initial value makes `GridLayout` render nothing until measured (one frame of blank), which is strictly better than rendering at the wrong width and clipping.
2. **Backstop.** Change `overflow-x-hidden` → `overflow-x-auto` on `DashboardGrid.tsx:93`. This does not *fix* the wrong-width render, but it stops the failure mode from being *invisible and unreachable*. The backstop is a safety net, not the fix — and it should remain even after the measure-before-paint change, because any future width-miscalculation becomes a scrollable region instead of silently eaten content.

**Risk.** A `0` initial width causes a one-frame content flash. Acceptable; the current behaviour is a 40-second clip. SSR is not a concern — the dashboard is a Vite SPA (`src/prep/dashboard/vite.config.ts`, no SSR), and `AppShell` is only rendered after `isConnected` is true (`App.tsx`), so `containerRef.current` is available by the time `DashboardGrid` mounts.

**Does the backstop mask the bug?** Partially. With `overflow-x-auto`, a user on a 1280px viewport would *see* a scrollbar and could reach the clipped column, but the layout would still be wrong until the observer corrects it. The measure-before-paint change is what actually fixes it; the backstop is defence-in-depth. Ship both.

### 1.2 Panels never widen (392px at 2560px) — **confirmed, shippable now**

**Verified cause.** `computeGridCols()` (`layout.ts:354-372`) caps effective column width at `maxColWidth = 120` (the default at `DashboardGrid.tsx:31` and `ModularDashboard.tsx:65`). The formula at `layout.ts:364` is `minCols = ceil((width - marginX) / (maxColWidth + marginX))`. For a 2240px content column (2560px viewport − 280px sidebar − 2×24px margin) with `marginX=24`: `minCols = ceil((2240 - 24) / (120 + 24)) = ceil(2216/144) = 16`. So the grid grows from 12 to 16 columns rather than widening the 12. Then `adjustLayoutForColChange()` (`layout.ts:383-404`) shifts the existing 4-unit panels right by `delta = floor((16-12)/2) = 2` columns and re-centres them — they stay 4 units wide. A 4-unit panel at 16 cols across 2240px ≈ `(2240 - 17×24) / 16 × 4 + 3×24 ≈ 115×4 + 72 ≈ 532px`... but the baseline measured 392px, which is the 12-column value `(1272 - 13×24)/12 × 4 + 3×24 ≈ 80×4+72 ≈ 392`. This means at 2560px the panels measured were *still on the 12-col grid* — the column-count growth is not producing wider panels, it is producing *more empty columns on the sides* while the panels keep their 4-unit width and get re-centred. Confirmed: the cap is the cause.

**Minimal fix (independent of engine decision).** Remove or raise the `maxColWidth` cap so columns widen before multiplying. The cleanest minimal change: make `computeGridCols` return `BASE_COLS` (12) whenever the 12-column width exceeds a *minimum* readable column width, and only add columns when 12 columns would each be wider than an upper bound. Concretely, invert the policy:

```ts
export function computeGridCols(width, marginX, minColWidth = 80, maxColWidth = 200) {
  const colsAtMax = Math.floor((width - marginX) / (maxColWidth + marginX));
  if (colsAtMax >= BASE_COLS) return BASE_COLS;          // widen, don't multiply
  const colsAtMin = Math.ceil((width - marginX) / (minColWidth + marginX));
  return Math.max(BASE_COLS, Math.min(colsAtMin, BASE_COLS + 6)); // shrink gracefully
}
```

This makes 12 columns widen up to ~200px each (≈2400px content) before any column-count change, and only narrows columns below 1280px-equivalent widths. **The 392px cap disappears immediately on wide screens.**

**Risk — does it break `adjustLayoutForColChange`'s centring?** No. `adjustLayoutForColChange` (`layout.ts:383-404`) only runs when `prevCols !== newCols`. If `computeGridCols` now returns a constant 12 across the whole 1280–2560px range, `adjustLayoutForColChange` becomes a no-op in that range and the centring offset `colOffset = floor((cols - BASE_COLS)/2)` (`DashboardGrid.tsx:57`) is 0. The centring logic is untouched; it simply stops firing. The risk is *below* 1280px, where columns now narrow instead of the grid overflowing — which is the correct behaviour and also fixes §1.1's residual.

**Caveat.** This fix assumes the product wants panels to *widen*. If the product decision (README open question) is a fixed maximum reading width for text-heavy panels, then "panels never widen" is a *feature*, not a bug, and the fix is wrong. The baseline frames it as a defect because ~1000px of screen is unused; I flag the dependency on the product call explicitly. **Ship the fix only if the product wants widening.** The mechanism is ready either way.

### 1.3 The 59% canvas fill (independent group stacking) — **confirmed, shippable now, but the fix is fragile**

**Verified cause.** `toGridLayout()` (`layout.ts:282-340`) groups visible panels by a `` `${x}:${w}` `` key (`layout.ts:292`) and iterates `groups.values()` (`layout.ts:306`), maintaining a *separate* `nextY` cursor per group (`layout.ts:308`). A short group leaves vertical space beneath it that no panel from a different `(x,w)` group can fill, because each group only stacks its own members. The 288px and 156px holes in baseline §2.1 are the gaps beneath the `0:4` and `8:4` groups.

**Why it groups (the brief asked).** The grouping is *not* load-bearing for react-grid-layout's own compaction — `DashboardGrid.tsx:109` sets `compactType="vertical"`, which recompacts. The grouping is load-bearing for **column stability during drag**: it guarantees that a panel at `x=0, w=4` stays in the left column and stacks in a predictable order, so dragging one panel does not cause another to jump columns. Without the grouping, RGL's vertical compaction would freely move panels between columns to fill holes, which is visually chaotic during drag and breaks the user's mental model of "this panel lives in this column." So the grouping encodes a *column-affinity* policy.

**Minimal fix (independent of engine decision).** Two options, both shippable now:

- **(a) Cross-group compaction pass.** After `toGridLayout` produces the grouped layout, run a second pass that walks panels in `(y, x)` order and, for any panel whose `y` is greater than the current `nextY` of its column band, pulls it up — *without changing its `x`*. This fills within-column holes (a short group's tail moves up into the space above) while preserving column affinity. This is what RGL's `compactType="vertical"` is *supposed* to do, but RGL respects the pre-assigned `y` values from `toGridLayout` and does not re-compact aggressively when explicit `y` is present. The fix is to *stop pre-assigning `y`* and let RGL compact: remove the per-group `nextY` logic at `layout.ts:308-335` and instead emit panels with `y` derived from a single global sort, letting RGL's compaction place them. **Risk:** this changes drag-time behaviour — panels will jump columns during compaction. Test with the Phase 118 smoke harness.
- **(b) Keep grouping, add a backfill pass.** Preserve the grouping (column affinity intact) but after stacking, for each group whose stack is shorter than the tallest, attempt to relocate its *last* panel into a neighbouring group's hole if the widths match. Narrower fix, lower risk, does not fully solve fill (only backfills one panel per hole). 

**Recommendation among the two:** (a) is the real fix but it changes drag semantics; (b) is a safe partial. **Flag this one as shippable but requiring a smoke-harness run before merge** — it is the only one of the three where the minimal fix has a behavioural side effect. The other two (§1.1, §1.2) are pure rendering corrections.

**Honest caveat.** If the product decision (README) is to *remove free-form arrangement*, then §1.3's fix is moot — a fixed layout has no holes by construction. The fix is only worth shipping if arrangement survives. D1 should sequence §1.1 and §1.2 first (unconditional), and §1.3 only if arrangement is retained.

---

## 2. Engine options — fix in place vs replace

The current engine is `react-grid-layout` `1.5.3` (installed; `package.json` declares `^1.4.4`), unpacked 1.3MB on disk. It is imported in exactly one component, `DashboardGrid.tsx:2`, plus its CSS at `DashboardGrid.tsx:9-10`. The layout transform layer (`toGridLayout`, `fromGridLayout`, `computeGridCols`, `adjustLayoutForColChange`, `reflowLayout`) lives in `layout.ts` and is engine-coupled: every function speaks RGL's `GridLayoutItem` shape (`{i,x,y,w,h}`).

Candidates evaluated against five axes: **effort** (engineer-days to land, including the layout.ts rewrite), **risk** (what breaks), **bundle**, **accessibility**, **enables / forecloses**.

| Option | Effort | Risk | Bundle delta | Accessibility | Enables | Forecloses |
|---|---|---|---|---|---|---|
| **A. Fix in place** (RGL + §1.1–1.3 patches) | **Low** (1–3 days). Three localised edits in `DashboardGrid.tsx` and `layout.ts`. | Low. Only §1.3 touches drag semantics. | +0 KB (RGL already shipped, ~45KB gz estimated from 1.3MB unpacked). | **Poor, unchanged.** RGL's drag is pointer-driven; the `.drag-handle` (`PanelChrome.tsx:50`) has `aria-label` but no keyboard reorder. `draggableCancel` (`DashboardGrid.tsx:106`) excludes action buttons but there is no keyboard sensor. | Keeps free-form arrangement, per-user persistence, the existing 21-version migration chain. | Nothing — reversible. | 
| **B. CSS Grid + named areas per breakpoint, no drag** | **Medium** (4–8 days). Delete `DashboardGrid.tsx`, `toGridLayout`/`fromGridLayout`/`computeGridCols`/`adjustLayoutForColChange`. Replace `DashboardLayout` schema (`layout.ts:19-26`) with a route→areas map. Rewrite `ModularDashboard.tsx:245-313` render loop. | Medium. Removes `x/y/w/h`, `useLayoutPersistence` conflict resolution, copy/paste/reset layout JSON (`PanelPicker.tsx:141-171`), `AutoHeightPanel` (no grid units). | **−45KB** (drop RGL + `react-resizable` CSS). | **Best.** Pure DOM, native tab order, no drag-handle ARIA needed. Reorder (if any) via move-up/down buttons. | Deterministic layout at every breakpoint, container-query friendly, SSR-safe, trivially testable. | **Free-form arrangement entirely.** Per-user x/y/w/h persistence. The README's arrangeable-canvas fork is decided *to the fixed side* by choosing this. |
| **C. CSS Grid + `@dnd-kit/sortable` for reorder-only** | **Medium-high** (6–10 days). B's work plus a sortable layer. `@dnd-kit` handles list reordering, not free 2D positioning — so "arrangement" becomes "order within a region," not x/y. | Medium. Drag semantics change from 2D to 1D reorder. `fromGridLayout` still deleted. | **−45KB RGL, +~12KB** dnd-kit core+sortable+utilities (core ~6KB, sortable ~4KB, utilities ~2KB, gz). Net **−33KB**. | **Strong.** dnd-kit ships a `KeyboardSensor` with `sortableKeyboardCoordinates` and documented screen-reader announcements (verified in dnd-kit docs `guides/accessibility.md`). First-class keyboard reorder. | Reorder within regions, keyboard-accessible drag, retains some user control without 2D chaos. | True 2D free positioning. Per-panel resize (dnd-kit sortable has no resize concept — would need a separate handle). |
| **D. Muuri (muuri-react)** | **High** (8–14 days). New engine, new API, new docs. | **High.** `muuri-react` last published **Jan 2023**, unmaintained (GitHub issue #59 confirms no maintainer activity; community forks exist). Depends on `muuri` 0.9.5 (last published **Jul 2021**). 443KB unpacked. React 18 compatibility is community-patched. | **+~60KB** (muuri 0.9.5 min ~50KB + react wrapper). RGL removed → net ~+15KB. | **Poor.** Pointer/touch driven; no keyboard sensor equivalent to dnd-kit. | Bin-packing fill (solves §1.3 by construction), filter/sort built in, animated. | Credibility. Shipping an unmaintained engine in 2026 is a liability. **Not recommended.** |
| **E. Bespoke flex/grid, no drag, no library** | **Medium** (4–7 days). Same schema work as B, but hand-rolled CSS instead of named-area templates. | Medium. Same as B. | **−45KB** (drop RGL, add nothing). | **Best** (same as B — pure DOM). | Maximum control, zero dependency, smallest bundle. | Same as B. Free-form arrangement. |

**Library facts (per quality bar):**

| Library | Version | Last release | Bundle (gz) | a11y posture |
|---|---|---|---|---|
| `react-grid-layout` | 1.5.3 (installed) | active, ~1.5M dl/wk | ~45KB (est. from 1.3MB unpacked) | Pointer-only; no keyboard drag. `aria-label` on handle is manual. |
| `@dnd-kit/core` + `sortable` + `utilities` | latest | active, ~2.8M dl/wk | ~12KB combined | First-class `KeyboardSensor`, `sortableKeyboardCoordinates`, SR announcement API. |
| `@atlaskit/pragmatic-drag-and-drop` | latest | active, ~180K dl/wk | ~3.5KB | Keyboard support via `attachClosestEdge`/adapters; less batteries-included than dnd-kit. |
| `muuri-react` | 3.1.7 | **Jan 2023, unmaintained** | ~60KB (with muuri) | No keyboard sensor. |
| CSS Grid / container queries | n/a | n/a (browser-native) | 0 KB | Native DOM semantics. |

**Observation, not recommendation:** Options B and E are the same product (fixed layout, no drag) differing only in implementation. Option C is the "arrangement survives as reorder" middle ground. Option A is the status quo plus patches. Option D is not viable. The real decision is **A vs C vs (B/E)**, and that maps exactly onto the README's arrangeable-canvas open question — which is Eric's call, not this brief's.

---

## 3. Standard and Compact sharing one component tree

The brief mandates four approaches. The critical distinction the brief asked for: **which approaches can express a genuine *content* reduction, not merely a width reduction.** The README decision log (2026-09-04) already settled that Compact = *reduced information set*, not a density toggle. So an approach that keys off width alone is insufficient on its own.

| # | Approach | Can express content reduction? | Duplication | Drift risk | Testability |
|---|---|---|---|---|---|
| 1 | **Two routes, shared panel components.** `/standard` and `/compact` each compose the same `<Panel>` components in their own layout. | **Yes.** Each route chooses *which* panels to render — Compact simply omits panels Standard shows. Content reduction is a route-level decision. | Highest (two layout files, two route handlers). | Low — no shared conditional logic inside panels. | High — each route tested independently. |
| 2 | **One layout, `variant` prop threaded to every panel.** `<Panel variant="compact">`. | **Yes**, but awkwardly. Each panel must implement its own "what to hide in compact" logic. The content reduction lives inside 29 panels, not in one place. | Lowest (one tree). | **Highest.** Every panel grows `if (variant === 'compact')` branches; the two variants drift through neglect because no single test exercises both paths of every panel. | Low — each panel needs two test cases. |
| 3 | **Compact as distinct `PanelSummary` components** alongside each `Panel`, reading the same hooks. | **Yes.** A `GraphScopeSummary` is a different component from `GraphScopePanel` — it shows fewer fields by construction. Content reduction is encoded in the summary component's existence. | Medium (N summary components, but each is small). | Medium — a summary can drift from its full panel if the hook's shape changes and only the full panel is tested. | **High** — each summary is independently snapshot-testable. |
| 4 | **Container queries — one component adapts to its own width.** | **No — not alone.** A container query can shrink padding, hide secondary columns, switch to a denser type ramp — but it cannot decide "this panel does not exist in Compact." It adapts *rendering*, not *membership*. The README decision makes this insufficient as the *sole* mechanism. | Lowest. | Low. | Medium. |

**Which can express a genuine content reduction:** **1, 2, and 3.** Approach **4 cannot, on its own** — it is a width mechanism, and Compact is a content decision. This is the explicit answer the brief asked for.

**However — 4 is not useless.** It is the right mechanism for the *within-Standard* responsive behaviour (§5): a panel that is rendered in a narrow content column should adapt its own layout via container queries regardless of whether it is in Standard or Compact. So 4 composes with 1/2/3; it does not replace them.

**Does Compact even use the panel system?** The brief asked. The baseline shows Compact's information set is small and fixed ("is it fresh, is it running, is anything broken" — README decision log). A six-item monitor view does not need drag, resize, collapse, picker, or persistence. **Reusing `DashboardGrid` + `ModularDashboard` for Compact is over-engineering.** The panel system's value (arrangeability, visibility toggles, auto-height) is exactly what Compact deliberately discards. 

**Observation:** Approach 3 (summary components) is the most natural fit for a fixed Compact surface *and* it composes with approach 1 for Standard. The likely shape is: **Standard = route composing full `<Panel>`s (approach 1), Compact = a purpose-built `<MonitorView>` component that embeds a handful of `<PanelSummary>` components (approach 3)**, with container queries (approach 4) handling responsive width inside both. This is a recommendation; §6 states it. D1 may choose otherwise.

---

## 4. Density recommendation

### 4.1 Current density situation (inspected)

- **Tokens.** `packages/ui/src/tokens/index.css` defines a full spacing scale (`--space-0` through `--space-24`, 4px base, `tokens/index.css:73-96`) and a type ramp (`--text-xs` … `--text-5xl`, `tokens/index.css:43-52`). These are **single-valued** — there is no `--space-*-compact` or density variant. The scale is consumed via Tailwind in `tailwind.config.js` (the `extend` block does not alias a density axis).
- **Control sizing.** `Button.tsx:22-28` has `size: { default: "h-10", sm: "h-9", "icon-sm": "h-7 w-7" }` — hardcoded Tailwind classes, not token-driven. There is no `density` prop on any primitive. `icon-sm` (the brief mentioned it) is a one-off size, not part of a density system.
- **Panel chrome.** `PanelChrome.tsx:50` fixes header at `min-h-[40px]` and `px-3 py-2`. `ModularDashboard.tsx:267-270` fixes body padding at `p-4`. These are literals, not tokens.
- **Row height.** `DashboardGrid.tsx:29` defaults `rowHeight = 20`; `ModularDashboard.tsx:63` passes `20`. This is the vertical density knob for the grid, but it is a single global value, not user-facing.

**Conclusion on current state:** the design system has the *primitives* for density (a spacing scale, a type ramp) but no *density axis* — every dimension is a single hardcoded value. Density today is whatever the literals happen to be.

### 4.2 How design systems express density (survey)

The brief asked for Carbon, Fluent, Primer, Atlassian, Material 3, shadcn/Radix practice. Summary from established practice:

- **Carbon** ships an explicit `density` token set (`spacing`, `container`, `layout` scales) toggled by a `DensitySwitcher` at the root; the whole token layer swaps.
- **Fluent 2** uses a `density` variant on `Provider` (`density="high"|"medium"|"comfortable"`) that swaps a `--spacing-*` custom-property set.
- **Primer** does not ship a density toggle; density is per-component (`variant="small"`), closer to our current `size="sm"`.
- **Atlassian Design System** has a `spacing` token scale but no global density mode; density is component-local.
- **Material 3** expresses density via `applyDensity` on components and a `--md-sys-spacing` scale.
- **shadcn/Radix** (our stack: `@radix-ui/react-slot` is the only Radix dep, `package.json`) does not ship density; the convention is a `size` prop per primitive, exactly what `Button.tsx` already does.

**Pattern:** the systems with a *true* density axis (Carbon, Fluent, Material 3) do it by swapping a **CSS custom-property set at the root**, not by threading a prop. The systems without one (Primer, Atlassian, shadcn) do it per-component and accept the drift.

### 4.3 Is a density axis warranted, and how to express it

**Recommendation: yes, a density axis is warranted — but it is a Standard-axis concern, orthogonal to Compact, and it is *not* on the critical path for the three measured defects.**

Reasoning:
- The README decision log already separates the two axes: Compact = content reduction, density = spacing/typography. A density control on Standard lets a user on a 1280px laptop see more without losing information — a real need the baseline surfaces (evidence §8: nothing below 1280px was tested; users there are space-starved).
- **Does density fix the §3.1 truncation?** Specifically asked. **No — not on its own.** The truncation (184px of 727px shown) is a *column-width* problem: the queue row gets ~392px and the distinguishing path token is at the *end* of the string while truncation is from the right (`FileExplorerDetail`/`GraphStructurePanel` queue rendering). A density token set would tighten row height and padding, giving marginally more rows, but it does not give the path string more horizontal room — that requires either wider columns (§1.2) or right-edge ellipsis replaced with *middle* ellipsis / start-truncation. **Density work is not on the critical path for truncation.** Truncation is fixed by §1.2 (wider panels) plus a truncation-direction change in the queue component. Flag this clearly so D1 does not block on density.

**How to express it (if shipped):** a root-level CSS custom-property set, per Carbon/Fluent practice, not a per-component prop. Add to `tokens/index.css`:

```css
:root, [data-density="comfortable"] {
  --density-space-1: var(--space-1);   /* 4px */
  --density-space-2: var(--space-2);   /* 8px */
  --density-row-h: 40px;               /* panel header */
  --density-pad: var(--space-4);       /* panel body */
  --density-text: var(--text-sm);
}
[data-density="compact"] {
  --density-space-1: var(--space-0-5); /* 2px */
  --density-space-2: var(--space-1-5); /* 6px */
  --density-row-h: 32px;
  --density-pad: var(--space-2);       /* 8px */
  --density-text: var(--text-xs);
}
```

Then migrate the literals: `PanelChrome.tsx:50` `min-h-[40px]` → `min-h-[var(--density-row-h)]`; `ModularDashboard.tsx:268` `p-4` → `p-[var(--density-pad)]`; `Button.tsx` sizes reference `--density-*`. The toggle is a `data-density` attribute on the dashboard root (`ModularDashboard.tsx:220` wrapper), persisted alongside the layout. **This is a medium effort (3–5 days) and can ship independently of the engine decision** — it touches tokens and primitives, not `DashboardGrid`.

**What it is not:** it is not a replacement for Compact. Compact reduces *what is shown*; density reduces *how much room it takes*. They compose.

---

## 5. Responsive strategy

### 5.1 The measure that matters is content width, not viewport width

The sidebar is a fixed 280px default, resizable 240–480px (`Sidebar.tsx:34-36`), persisted to `localStorage` (`Sidebar.tsx:39-43`). It eats the content column first. So:

- At viewport 1280px, sidebar 280px → content ≈ **1000px** (matches baseline §2.3).
- At viewport 1600px, sidebar 280px → content ≈ **1272px** (matches baseline §2.1).
- At viewport 2560px, sidebar 280px → content ≈ **2240px**.

A media query on `viewport` width is wrong: a user who drags the sidebar to 480px on a 1600px screen has a 1100px content column, but a `@media (min-width: 1600px)` rule would treat them as "wide." **Container queries on the content column are the correct mechanism.**

### 5.2 Container query support — confirmed safe

- `@container` size queries: baseline-supported across browsers since **February 2023** (MDN). Safari 16.0+ (Sept 2022). Can I use: ✅ Safari 16.0–26.5, ✅ all current engines.
- **Tauri webview:** the dashboard ships a Tauri shell (`src/prep/dashboard/src-tauri/tauri.conf.json`, `@tauri-apps/api` ^1.6.0 in `package.json`). Tauri uses WKWebView on macOS, which tracks the OS Safari version (Tauri docs). On macOS Sonoma → Safari 17 → container queries fully supported. On Ventura → Safari 16.5 → supported. The only unsupported Tauri target is macOS Monterey or older (Safari 15.x) — pre-2022 hardware. **Container queries are safe for the supported Tauri target set.**

### 5.3 Proposed thresholds and minimum width

Container queries on the content column (the `<main>` in `AppShell.tsx:42`, or a wrapper inside it):

| Container width | Layout | Rationale |
|---|---|---|
| `< 720px` | **Single column, stacked.** Panels full-width, vertical scroll. | Below this, two columns produce <340px panels — below readable. This is the VS Code webview / narrow window case (Compact's 320px target lives here). |
| `720–1080px` | **Two columns.** | The 1280px-laptop-with-wide-sidebar case. |
| `1080–1600px` | **Three columns.** | The design target (baseline §2.1's 1272px content). |
| `> 1600px` | **Three columns, widened** (per §1.2 fix) or **four columns** if the product wants more panels visible. | The 2560px case. Decision: widen vs multiply is the §1.2 product call. |

**Minimum supported content width: 720px.** Below it, the dashboard degrades to a single column. The corresponding minimum *viewport* width depends on sidebar width: with the 280px default sidebar + 48px padding, the minimum viewport is **~1048px**. Below that viewport, the user gets the single-column stack. **Evidence §8's "nothing below 1280px was tested" gap is addressed by this strategy — but the strategy is unvalidated until tested.** Flag for D1: the 720–1048px range is designed, not measured.

**What happens below 720px content (e.g. a 320px VS Code webview):** single column, and Compact (not Standard) is the intended surface there. Standard at <720px is technically possible (stacked) but is a degraded experience; the product should route narrow surfaces to Compact. This is the README open question about Compact as a separate surface.

### 5.4 What this replaces

The current `computeGridCols` + `adjustLayoutForColChange` + `colOffset` centring (`DashboardGrid.tsx:51-66`) is a hand-rolled, viewport-width-based responsive system. Container queries replace it entirely in options B/E/C. In option A (fix in place), container queries are *not* introduced — the §1.2 fix to `computeGridCols` is the responsive mechanism, and it remains viewport-width-based (because RGL needs a pixel `width` prop, not a CSS rule). **This is a real cost of staying on RGL: you keep a JS-driven responsive system instead of a CSS one.**

---

## 6. Persistence — what survives in each world

The brief asked: if arrangement survives in any form, what persists and where. Current state, inspected:

- **Persisted fields** (`layout.ts:6-14` `PanelConfig`): `id`, `visible`, `height`, `collapsed`, `x`, `y`, `w`.
- **Where:** localStorage (`useLayoutPersistence.ts:48-55`, key `LAYOUT_STORAGE_KEY = 'prep_dashboard_layout'` at `layout.ts:277`) **and** the backend, reconciled by `savedAt` timestamp (`layout.ts:22-25`; the reconciliation is documented in the schema comment — the hook stamps via `stamp()` at `useLayoutPersistence.ts:23-25`).
- **Migration:** `migrateLayout()` (`useLayoutPersistence.ts:57-87`) upgrades `version < 20` and appends any `DEFAULT_LAYOUT` panels missing from the stored layout. `DEFAULT_LAYOUT.version` is **21** (`layout.ts:80`) — 21 schema migrations is itself a cost signal (baseline §3).
- **Reset UX:** `PanelPicker.tsx:64-68` uses `window.confirm('Reset layout to defaults? …')`.

### 6.1 What each engine option needs to persist

| Field | A (fix in place) | C (dnd-kit reorder) | B/E (fixed) |
|---|---|---|---|
| `visible` (which optional panels are on) | yes | yes | **yes** — still needed |
| `collapsed` | yes | yes | **yes** — still needed |
| `height` | yes | yes (if resize kept) | **no** — fixed layout decides height |
| `x, y, w` | yes | **no** (order, not position) | **no** |
| `order` (within region) | n/a | **yes** (new field) | optional |
| `savedAt` reconciliation | yes | yes | **no** — nothing to conflict if layout is fixed |

**Observation:** in a fixed-layout world (B/E), persistence collapses to `{ visible: Record<panelId, boolean>, collapsed: Record<panelId, boolean> }` — two small maps. The entire `useLayoutPersistence` conflict-resolution machinery (`savedAt`, localStorage-vs-backend reconciliation) becomes unnecessary because there is no 2D arrangement to conflict over. **This is a large deletion of bug surface** and is itself an argument for the fixed side of the README fork. The README open question ("is per-user layout persistence worth its cost?") is answered differently by each option: A says yes (keep it), B/E says no (delete it).

---

## 7. Migration plan for `version: 21` layouts

Whatever lands, existing users have a persisted `version: 21` layout in localStorage and possibly the backend. Three strategies, by engine option:

### 7.1 If Option A (fix in place) is chosen
- **Honour existing layouts.** Bump `DEFAULT_LAYOUT.version` to 22; `migrateLayout` already appends missing panels (`useLayoutPersistence.ts:74-84`). The §1.1–1.2 fixes are rendering-only and do not touch the schema. §1.3 (if shipped) changes `toGridLayout` output but not the stored schema.
- **No user-visible migration.** Users keep their arrangement. This is A's chief advantage.

### 7.2 If Option C (dnd-kit reorder) is chosen
- **Reset with notice.** The `x/y/w` fields are meaningless in a reorder-only world. On first load after upgrade, detect `version === 21`, show a one-time banner ("Layouts are now order-based, not free-form — your panel order has been preserved, positions reset"), and map each panel's `y`-then-`x` order into a new `order` array, discarding `x/y/w`. `savedAt` reconciliation is dropped.
- **Replace `window.confirm`** (`PanelPicker.tsx:65`) with a proper `ConfirmDialog` (the primitive exists at `primitives/ConfirmDialog.tsx`) — the brief noted the current reset uses `window.confirm`, which is a browser-native blocker and inconsistent with the design system.

### 7.3 If Option B/E (fixed) is chosen
- **Silently discard arrangement, honour visibility/collapse.** On first load, read the `version: 21` layout, extract `{visible, collapsed}` per panel, drop `x/y/w/height`, and write the new minimal schema. No confirmation prompt needed — nothing the user can do about discarded positions, and the fixed layout is *better* than what they had (it fixes §1.1–1.3 by construction). 
- **Risk:** a power user who carefully arranged their canvas loses it. **Mitigation:** ship the fixed layout *alongside* a one-time "view your old layout" read-only export (the copy-layout JSON feature at `ModularDashboard.tsx:89-95` already exists — repurpose it to dump the pre-migration state to clipboard before discarding). This is the honest middle: the user's arrangement is gone from the product but not lost from their disk.
- **Backend persistence:** if the backend stores layouts (the schema comment at `layout.ts:22-25` implies it does), the migration runs client-side on first load and the new minimal schema is written back. No backend migration script is needed because the backend is treated as a blob store keyed by `savedAt`.

### 7.4 Sequencing (for D1)
1. **Ship §1.1 and §1.2 unconditionally** — they are rendering fixes that help *every* option, including A. They do not commit to any engine decision.
2. **Then decide the engine fork** (Eric's call, per README).
3. **§1.3 only if arrangement survives** (option A or C).
4. **Density tokens (§4) can ship any time after step 1** — independent of the engine.
5. **Container queries (§5) only in options B/E/C** — option A keeps the JS responsive system.

---

## 8. Preference (stated after the options, per the brief)

If forced to choose, I lean toward **Option E (bespoke flex/grid, no drag) for Standard** and a **purpose-built `<MonitorView>` for Compact** (approach 3 from §3), with container queries (§5) for responsive behaviour and a density token set (§4) as a follow-on. The reasoning:

- The three measured defects are all *artefacts of the free-form canvas model*. Fixing them in place (Option A) preserves the model that produced them and leaves the 21-version migration treadmill running. A fixed layout resolves §1.1–1.3 by construction and deletes the `useLayoutPersistence` conflict-resolution surface (§6).
- The README's own thesis is that "free-form panel arrangement is currently doing the job of information architecture, and it cannot do that job." Option A disagrees with the phase's premise; Options B/E agree with it.
- dnd-kit (Option C) is the principled middle if any user-controlled arrangement is to survive — it is accessible, small, and maintained — but it adds a reorder concept that is neither the old free-form nor a clean fixed layout, and it does not solve the column-affinity problem that §1.3's grouping was hacking around.
- Compact should not use the panel system at all (§3): a six-item monitor view does not need drag, resize, or persistence.

**But this is Eric's call.** The README open questions (free-form arrangement, per-user persistence, Compact-as-separate-surface) are product decisions this brief informs but does not make. Option A is a defensible choice if the product wants to keep arrangement; the §1.1–1.2 fixes buy time while the decision is made. The cost of Option A is carrying the engine that produced the defects; the cost of Option E is a one-time migration and the loss of a feature most users may not use.

---

## 9. Gaps and unvalidated claims

- **No live re-measurement.** The three root causes were confirmed against source, not re-measured on the running dashboard. The baseline numbers were taken as given. If D1 wants to re-verify §1.1's "40s persistence," it should re-run the baseline's `overflowPx` sampling.
- **Bundle sizes are estimates** for RGL (derived from unpacked size, not a measured gzipped bundle). dnd-kit sizes are from Bundlephobia/PkgPulse guides (retrieved 2026-09-04). Muuri size is from the npm registry unpacked size. A precise bundle delta requires a production build before/after; flagged for D1 if bundle is decision-critical.
- **The 720px minimum (§5.3) is designed, not measured.** Evidence §8 explicitly says nothing below 1280px was tested. The 720–1048px range is a proposal.
- **Accessibility was not audited** (evidence §8). The a11y postures in §2 are from library documentation, not from testing our current keyboard/focus behaviour.
- **The `savedAt` backend reconciliation** is documented in a code comment (`layout.ts:22-25`) but I did not trace the backend endpoint that stores/retrieves layouts. If the backend does *not* actually persist layouts, §6's "backend is a blob store" claim is moot and the migration is localStorage-only. D1 should confirm with a backend trace.


---

## Reviewer feedback — 2026-09-04, appended post-run

**From:** the phase's coordinating session. **Appended after this document
was written. Nothing above has been edited or removed.**

### Why this section exists

You ran between roughly 03:04 and 03:11 while the briefs were being
revised underneath you. Two changes landed during or after your run that
you could not have seen. Neither invalidates this document, but both
change how `D1` should read parts of it.

**1. Three decisions were made (README decision log, 2026-09-04):**

- **Free-form drag-and-drop arrangement: removed.**
- **Per-user layout persistence: removed.**
- **Compact = a small window shape for the desktop app**, carrying a
  reduced information set. The VS Code panel (~320px) is *interesting,
  not decided* — `D1` probes it, does not design it.

**2. The hidden panels are unfinished work, not a product signal.**
Eric, verbatim:

> *"hidden panels are things I didn't ask for, half built ideas and
> partial plans eventually rolled into other plans, none are prepared
> for users and are behind the dev build."*

So the 19 non-default panels are development residue — speculative
features and superseded partial plans. Their absence from the
hand-tuned layout (`00b`) says **nothing** about user need in either
direction. See `00b` §3.3 (rewritten) and `00_EVIDENCE` §1.3 (new).

**Correction to the "behind the dev build" half:** it holds for only
**8** of the 19. The other **11 appear in an ordinary user's panel
picker** — `usage-guide`, `search`, `context-options`, `results`,
`context-output`, `trace`, `deep-analysis`, `index-health`,
`token-budget`, `activity-heatmap`, `architecture`. That gating gap is a shipping-quality defect, independently fixable.

**Retraction — the baseline was wrong, and R2 caught it.** An earlier
version of this block claimed `activity-heatmap` also had "no content
wired" and rendered an empty panel. That is false. **All 29 registry ids
have a `panelContent` entry.** The baseline's extraction pattern missed
four panels written as ternaries
(`'activity-heatmap': props.activityData ? (…) : (…)`).
`activity-heatmap` is wired, has a real data source
(`GET /projects/{id}/activity`, fetched at `App.tsx:895`) and a proper
empty state. Retracted in `00_EVIDENCE` §1.1. **Where your document
repeated the "no content wired" claim from the baseline, it inherits
this error — please correct it.** The dev-gating gap itself stands and
is independently verified.

### Specific to R4 — your open fork is now closed, to the fixed side

You wrote: *"The real decision is A vs C vs (B/E), and that maps exactly
onto the README's arrangeable-canvas open question — which is Eric's
call, not this brief's."* That call has been made: **arrangement and
per-user persistence are both removed.**

So:

- **Options A and C are out.** Option A retains free-form arrangement;
  Option C is reorder-only drag, which is a downgrade of a capability
  that was removed on purpose, not a compromise to reach for.
- **The live choice is B vs E** — named-area CSS Grid templates vs
  bespoke flex/grid. Your own note says they are "the same product
  differing only in implementation," which makes this a small, tractable
  decision. If you can add anything that discriminates between them
  (testability, how each expresses the Standard/Compact difference,
  container-query fit), that is the most useful addition.
- **Your §1.3 caveat is now operative in the other direction.** You
  wrote that the group-stacking fix is "moot if arrangement is removed —
  a fixed layout has no holes by construction." That is correct and it
  is now the situation. Please confirm §1.1 and §1.2 remain
  unconditionally shippable ahead of the redesign, and mark §1.3 as
  superseded rather than pending.
- Your **−45KB** figure and the deletion list became the headline
  numbers for this decision. If you can tighten them (actual gzipped
  measurement rather than an estimate from unpacked size, plus a line
  count for the code deleted), please do — they will be quoted.

**Also new:** Compact is a **small desktop-app window**, not a
breakpoint. An approach that keys off container width alone cannot
express a genuine *content* reduction. Please state which of B/E
handles that better, and note the ~320px VS Code case as a soft
constraint (must not be made impossible; may be made difficult).

### Content review — 2026-09-04

**Verdict: accept with one root-cause correction. Technically the most
rigorous document in the set** — the §1.2 arithmetic, the "why it
groups" answer (column affinity during drag), and the honest
"does the backstop mask the bug?" self-interrogation are all excellent.

**Correction — §1.2's attribution is wrong, and you nearly caught it
yourself.** You computed that a 4-unit panel at 16 columns on a 2240px
container should be ≈532px, observed that the baseline measured 392px,
and explained the gap as the panels "still on the 12-col grid… getting
re-centred."

I re-measured on a **fresh load at 2560×1000**: container **2232px**,
panels **368px** at x=328/720/1112. And 368px is the 12-column value for
a **1200px** grid — `(1200 − 13×24)/12 = 74`, `4×74 + 3×24 = 368`.

So the panels are not narrow because of the `maxColWidth` cap. They are
narrow because **the grid is still rendering at the hardcoded 1200px
from `useState(1200)`** — the identical defect you root-caused in §1.1.
The ResizeObserver correction does not land at 2560px any more than it
does at 1280px.

Two consequences, both of which raise the value of your §1.1 fix:

1. **One defect explains two of the three headline symptoms.** The
   1280px clip and the 2560px under-use are the same bug. Your §1.1
   measure-before-paint fix is therefore the single highest-leverage
   change in the phase, not one of three parallel patches. Please
   re-sequence accordingly.
2. **The `maxColWidth` cap is real but latent.** It only bites *after*
   §1.1 lands — at which point 2232px would yield 16 columns of ~114px
   and 528px panels: better than 368px, still capped. Your §1.2 fix
   remains correct and worth shipping; it is second in line, not first.

*Caveat on my measurement:* the 2560px viewport was browser-emulated
and scaled to fit the pane. The arithmetic is unambiguous, but confirm
on a physical wide display before treating the number as final.

**Your §1.2 "does the product want widening?" caveat is answered: yes.**
`00b` shows Eric manually enlarged three panels (Graph Scope +73%). The
demonstrated preference is for more room, not a fixed reading width.

**§1.3 is superseded, not pending** — arrangement is removed, so a fixed
layout has no holes by construction. Your own caveat anticipated this.

**Most useful remaining work:** discriminate **B vs E**. You call them
"the same product differing only in implementation," which makes this a
small decision — but `D1` still has to make it. Testability, how each
expresses the Standard/Compact content difference, and container-query
fit are the axes that would settle it. Also please tighten the −45KB
figure to a measured gzipped number and add a deleted-line count.
