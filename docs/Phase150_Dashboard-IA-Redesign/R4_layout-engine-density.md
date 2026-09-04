# R4 — Layout Engine & Density System

**Needs:** repo access + web (library evaluation).
**Output:** `R4_FINDINGS_layout-options.md` in this directory.
**Runs in parallel with:** R1–R3, R5, R6.
**Read first:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md),
especially §2 (layout measurements) and §2.4 (engine mechanics).

---

## 1. Research question

**What should render the dashboard's layout, and how should Standard and
Compact share one component tree without forking it?**

Plus: is a *density* axis warranted in addition to the
Standard/Compact information axis, and if so, how is it expressed?

## 2. Why it matters

Three of the worst measured defects are properties of the layout engine
and its configuration, not of any panel:

- **59% canvas fill** — caused by `toGridLayout()` stacking each
  `` `${x}:${w}` `` group independently, so holes cannot be backfilled
  (evidence §2.4).
- **392px panels on a 2560px screen** — caused by `computeGridCols()`
  capping column width at 120px and adding columns instead of widening
  them (evidence §2.2).
- **200px unreachable clip at 1280×800** — caused by
  `DashboardGrid.tsx:32` `useState(1200)` plus `overflow-x-hidden`
  (evidence §2.3).

Whether we fix these in place or replace the engine is a real fork, and
it interacts with the arrangeable-canvas product question (see README
open questions). If free-form arrangement goes away, most of
`react-grid-layout`, all of `useLayoutPersistence`'s conflict
resolution, and the `x`/`y`/`w`/`h` fields in `DashboardLayout` go with
it.

## 3. What is already known

Do not re-derive; all in the evidence pack:

- Fill rate, panel widths at three viewports, the clip and its
  persistence (40 samples / 40s), the three root causes above.
- `DEFAULT_LAYOUT` is `version: 21` — the schema has been migrated 21
  times, which is itself a signal about the cost of this model.
- `useLayoutPersistence` reconciles localStorage against the backend
  using a `savedAt` timestamp.
- The frontend is 77,107 lines; `packages/ui` is consumed by the
  dashboard, the VS Code extension, and Storybook.

## 4. Lines of inquiry

### 4.1 Fix-in-place vs replace

Cost out both, honestly.

**Fix in place.** For each of the three root causes, what is the minimal
change and what does it risk?
- The `useState(1200)` default: measure-before-paint (`useLayoutEffect`
  + a synchronous read), or an SSR-safe default, or `overflow-x: auto`
  as a backstop. Which is correct, and does the backstop mask the bug?
- The `maxColWidth` cap: is it removable without breaking the centring
  logic in `adjustLayoutForColChange()`?
- The independent-group stacking: can `compactType: 'vertical'` be made
  to compact across groups, or is the grouping load-bearing for
  something (column stability during drag)? Find out *why* it groups.

**Replace.** Candidates to evaluate — CSS Grid with container queries;
CSS Grid with a fixed named-area template per breakpoint;
`dnd-kit` for reorder-only (no free positioning); Muuri; a bespoke
flex/grid layout with no drag at all. For each: bundle cost,
accessibility, SSR/test friendliness, and what it can't do.

### 4.2 Standard and Compact sharing one tree

This is the brief's most consequential question. Enumerate the
approaches and their trade-offs:

1. **Two routes, shared panel components.** Each surface composes the
   same components in its own layout. Most freedom, most duplication.
2. **One layout, a `variant` prop threaded to every panel.** Least
   duplication, but every panel grows conditional logic and the two
   variants drift through neglect.
3. **Compact as a distinct set of small "summary" components** that read
   the same hooks as their full counterparts. A `PanelSummary` alongside
   each `Panel`. More components, but each is simple and independently
   testable.
4. **Container queries** — one component that adapts to its own width,
   so Compact is "the same panel in a narrow box". Elegant, but conflicts
   with the decision that Compact shows *less information*, not the same
   information smaller.

Note the tension in (4): our Compact is a **content** decision, not a
**width** decision. An approach that keys off width alone cannot express
it. Say clearly which approaches can express a genuine content
reduction and which cannot.

Also address: does Compact even use the panel system, or is it a purpose-
built component? Reusing the grid for a fixed six-item monitor view may
be over-engineering.

### 4.3 The density axis

Compact ≠ dense. We may still want a density control on Standard.

- Survey how design systems express density: a token scale (spacing,
  row height, type ramp, control size), a root class, a CSS custom
  property set, or a React context. Look at Carbon, Fluent, Primer,
  Atlassian, Material 3, shadcn/Radix practice.
- What is our current situation? Inspect the Tailwind config in
  `packages/ui`, the token files in `packages/ui/src/tokens` and
  `styles`, and how `primitives/` sizes controls (`size="sm"`,
  `"icon-sm"` appear in the code).
- Would a density token set fix the truncation in evidence §3.1, or is
  that purely a column-width problem? Answer this specifically — it
  determines whether density work is on the critical path.

### 4.4 Responsive strategy

- What breakpoints does the product need? Note that the sidebar is a
  fixed 280px (resizable 240–480) that eats the content column, so the
  meaningful measure is *content width*, not viewport width. Container
  queries are the natural fit; confirm browser-support and the Tauri
  webview's version.
- Define the minimum supported content width and what happens below it.
- Evidence §8 flags that nothing below 1280px was tested at all.

### 4.5 Persistence

If arrangement survives in any form, what persists, and where?
Currently: panel visibility, collapsed state, x/y/w/h, per user, in
localStorage *and* the backend, reconciled by timestamp. Enumerate what
a fixed-layout world would still need (probably: collapsed state and
which optional panels are on) and what disappears.

### 4.6 Migration

Whatever is proposed, existing users have a persisted `version: 21`
layout. Specify the migration: honoured, reset with notice, or silently
discarded. Note that `PanelPicker`'s reset uses `window.confirm` today.

## 5. Deliverable

`R4_FINDINGS_layout-options.md`:

1. **Root-cause confirmations** — for each of the three defects, the
   verified cause and the minimal fix, independent of the bigger
   decision. These are shippable now; flag them as such.
2. **Engine options table** — fix-in-place vs each replacement
   candidate: effort, risk, bundle cost, accessibility, what it enables,
   what it forecloses.
3. **Standard/Compact sharing options** (§4.2) — the four approaches
   with trade-offs, and an explicit note on which can express a content
   reduction.
4. **Density recommendation** — whether a density axis is warranted,
   and if so how it is expressed in tokens.
5. **Responsive strategy** with named breakpoints or container-query
   thresholds and a stated minimum supported width.
6. **Migration plan** for `version: 21` layouts.

Present options with trade-offs. You may state a preference; do not
collapse to a single answer — `D1` and Eric choose.

## 6. Out of scope

- Deciding whether free-form arrangement survives. That is a product
  call. Cost out **both** worlds.
- Actual implementation. No code changes; prototypes in a scratch
  directory are fine if they inform the evaluation.
- Panel-level visual design.

## 7. Quality bar

Every claim about the current engine must cite a file and line. Every
library recommendation must state bundle size, last release date, and
accessibility posture. "Use CSS Grid" is not a finding; "replace
`toGridLayout`'s group-stacking with a named-area template per
breakpoint, deleting the `x`/`w` fields, at the cost of losing free
positioning" is.
