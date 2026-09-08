# R4 — Layout Engine & Density System

**Needs:** repo access + web (library evaluation).
**Output:** `R4_FINDINGS_layout-options.md` in this directory.
**Runs in parallel with:** R1–R3, R5, R6.
**Read first:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md)
§2 and §2.4, then
[`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md)
§3.4 and §3.5 — both are load-bearing for this brief.

> **Decided 2026-09-04 — do not re-open.** Free-form drag-and-drop
> arrangement and per-user layout persistence are **removed**. Compact is
> **a small window shape for the desktop app** carrying a reduced
> information set. See the README decision log.

---

## 1. Research question

**Given that free-form arrangement is gone, what should render the
dashboard's layout, and how should Standard and Compact share one
component tree without forking it?**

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

That fork is now closed: **arrangement is removed.** Most of
`react-grid-layout`, all of `useLayoutPersistence`, and the
`x`/`y`/`w`/`h` fields of `DashboardLayout` are therefore candidates for
deletion, and this brief should say precisely how much comes out.

The decisive evidence is in `00b` §3.4: the layout was hand-tuned by the
author over months, and **every one of these three defects survived the
tuning.** The 59% fill and the 288px hole were measured on the
hand-optimized layout, not the shipped default. Free positioning was
tested by the most motivated possible user and did not fix what it
was supposed to fix.

## 3. What is already known

Do not re-derive; all in the evidence pack:

- Fill rate, panel widths at three viewports, the clip and its
  persistence (40 samples / 40s), the three root causes above.
- `DEFAULT_LAYOUT` is `version: 21` — the schema has been migrated 21
  times, which is itself a signal about the cost of this model.
- Layout persists to `localStorage` **and** `ui_config.json`'s
  `module_layout`, reconciled by `savedAt`.
- **`AutoHeightPanel` exists** in `packages/ui/src/components/layout/`.
  `00b` §3.5 shows Knowledge Status needed a manual +37% height —
  find out why auto-height did not cover it. Content-derived height is
  the natural replacement for a drag handle.
- The frontend is 77,107 lines; `packages/ui` is consumed by the
  dashboard, the VS Code extension, and Storybook.

## 4. Lines of inquiry

### 4.1 What replaces the grid

Arrangement is gone, so the question is no longer "fix or replace" —
it is "what is the right renderer for a fixed, responsive, two-variant
layout", plus "what are the minimal fixes worth shipping *before* that
lands".

**Interim fixes.** These are shippable on the current engine, ahead of
any redesign. Specify each and flag it as independently shippable.
- The `useState(1200)` default: measure-before-paint (`useLayoutEffect`
  + a synchronous read), or an SSR-safe default, or `overflow-x: auto`
  as a backstop. Which is correct, and does the backstop mask the bug?
- The `maxColWidth` cap: is it removable without breaking the centring
  logic in `adjustLayoutForColChange()`?
- The independent-group stacking: can `compactType: 'vertical'` be made
  to compact across groups, or is the grouping load-bearing for
  something (column stability during drag)? Find out *why* it groups.

**The replacement.** With no free positioning, the field narrows
sharply. Evaluate: CSS Grid with named-area templates per breakpoint;
CSS Grid + container queries; flexbox column bands; a bespoke
composition with no layout library at all. For each: bundle cost,
accessibility, SSR/test friendliness, how it expresses the
Standard/Compact difference, and what it can't do.

Say explicitly how much code deletion each option enables. Removing
`react-grid-layout`, `react-resizable`, `useLayoutPersistence`,
`toGridLayout`/`fromGridLayout`/`reflowLayout`/`adjustLayoutForColChange`
and the `PanelPicker` is a large simplification and should be quantified
in lines and dependencies, not hand-waved.

**Do not propose reorder-only drag** (`dnd-kit`, Muuri) as a
consolation prize. The decision was to remove arrangement, not to
downgrade it.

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

Constrain your answer with two facts: Compact is a **small desktop-app
window**, and Eric has flagged a **VS Code panel (~320px)** as an
interesting adjacent surface. An approach that makes the ~320px case
merely difficult is acceptable; one that makes it impossible is not.

### 4.3 The density axis

Compact ≠ dense — Compact is a **small window shape with less
information**. A density control on Standard is a separate question and
may still be warranted.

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

### 4.5 Persistence — what is left after the deletion

Today the layout persists to **both** `localStorage`
(`prep_dashboard_layout`, via `useLayoutPersistence`) **and** the
backend (`ui_config.json` → `module_layout`, synced from `App.tsx:844`),
reconciled by a `savedAt` timestamp.

All of it is slated for removal. Enumerate what genuinely still needs to
persist in a fixed-layout world — candidates are the Standard/Compact
choice, theme, and possibly collapsed state of optional sections — and
specify where each should live. Argue for the smallest set. Note that
`ui_config.json` also holds `ui_preferences` and `pipeline_ui`; check
for overlap before adding anything new.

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

- Re-opening the arrangement or persistence decisions. They are made.
  If you find evidence that strongly contradicts them, record it as a
  note for Eric — do not design around it.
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
