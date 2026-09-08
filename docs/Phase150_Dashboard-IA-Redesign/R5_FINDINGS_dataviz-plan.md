# R5 Findings — Data Visualization: Opportunities, Salvage, and the Tremor Decision

**Author:** R5 research agent
**Date:** 2026-09-04
**Brief:** [`R5_dataviz-opportunities.md`](R5_dataviz-opportunities.md)
**Evidence base:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) §4, plus independent source audit and web research documented inline.

> **Structure convention:** Sections 1–7 are observations (what is true).
> Section 8 is recommendations (what I think we should do). `D1` may
> disagree with §8 without discarding §1–7.

---

## 1. Salvage assessment — existing viz components

Each of the five visualization components was read in full. The verdicts
below are based on code quality, data availability, overlap with shipped
panels, and the cost of shipping vs deleting.

### 1.1 `ActivityHeatmap` (277 LOC) — `viz/ActivityHeatmap.tsx`

**What it is.** A GitHub-style contribution grid. 12 weeks × 7 days of
12×12px cells, colour-coded by activity type: cyan for embeddings, amber
for trace, green for mixed. Renders month/day labels, a legend, and
total badges. Has a Storybook story with a `generateSampleActivityData()`
faker. Uses Tremor primitives (`Card`, `Title`, `Flex`, `Text`, `Badge`).

**Data source.** `GET /projects/{id}/activity?weeks=N` returns
`{days: [{date, embeddings, trace, builds}], totals: {...}}`. The
backend (`project_helpers.py:642`) builds this payload by reading
**manifest timestamps** — the index manifest's `built_at` and the trace
manifest's `built_at`. It does not read a historical log of builds. For
a project that builds once a day, the payload has one day with data. For
a project that builds once a week, it has one day in the last 12 weeks.

**Verdict: DELETE.**

Reasoning:
- The data model is fundamentally mismatched to the visualization. A
  contribution grid implies per-day granularity over weeks. The backend
  can only produce 1–2 data points (the last build of each type), not a
  daily history. The grid would be 99% empty cells.
- Building the missing backend (a build-event log with per-day
  aggregation) is a non-trivial backend change that is out of scope for
  this phase and would serve a vanity metric. Per-day indexing history
  is not a question users ask; "when was the last build" is, and that is
  already a timestamp in three other panels.
- The colour encoding is hue-only (cyan/amber/green) with no redundant
  encoding — an accessibility failure (§7).
- It has **no `panelContent` entry** in `useDashboardPanels.tsx`. It was
  never wired. A user can toggle it on from the picker and get an empty
  panel body (evidence §1.1).

**What is lost:** The visual concept of a contribution grid. If a
build-event log is ever built, the grid can be recreated in ~100 LOC of
plain SVG (the Tremor dependency is not needed — it uses `Card`/`Flex`
for layout only).

### 1.2 `IndexHealthPanel` (269 LOC) — `viz/IndexHealthPanel.tsx`

**What it is.** A two-section health dashboard: "Embedded" (Fast Sync)
and "Augmented" (Deep Enrichment). Each section has a `ScoreRing` (SVG
donut showing a 0–100 score), a label (Healthy/Fair/Degraded/Critical),
and a 2-column metric grid (Chunks, Files, Nodes, Edges, Catalogued,
Stale / Enriched, Understanding, Modules, Converge, Knowledge, In
Modules). Has defensive `ratioChip()` clamping for over-coverage
anomalies. Has unit tests. Does **not** use Tremor — pure own-primitive
+ raw SVG.

**Overlap.** Overlaps the `status` panel ("Knowledge Status") and
`graph-structure` panel ("Graph Scope"). But `IndexHealthPanel` is the
**most information-dense** version: it combines both fast-sync and
deep-enrichment health in one view, with computed scores, whereas
`status` shows raw counters and `graph-structure` shows two progress
bars with conflicting units (evidence §3.3).

**Verdict: REWORK → fold into the consolidated health surface.**

Reasoning:
- This is the best health panel in the codebase. The `ScoreRing` is a
  genuine micro-visualization (not decoration) — it communicates a
  0–100 health score at a glance, which is exactly what a monitor
  surface needs.
- The scoring logic (`embeddedScore`, `augmentedScore`) is real
  domain logic, not just display code. It encodes what "healthy" means
  for a SourcePrep index. That knowledge should not be deleted.
- It should not ship as a standalone panel. R2's panel consolidation
  should fold it into whatever single health surface survives. The
  `ScoreRing` + metric grid is the content; the panel chrome is
  disposable.
- Accessibility: `ScoreRing` encodes score in both colour (green/yellow/
  orange/red) and the numeric value inside the ring — redundant
  encoding is present. The colour-only `text-gray-400` for "No Index"
  is a minor gap.

### 1.3 `TokenBudgetPanel` (104 LOC) — `viz/TokenBudgetPanel.tsx`

**What it is.** A progress bar showing token budget consumption, with
remaining/window stats, a status pill (Available/Warning/Exhausted), and
an exhausted-state warning message. Does **not** use Tremor. Clean,
focused, 104 lines.

**Data source.** `/pipeline/budget` + `/token-usage`. Already fetched
(evidence §4.3 lists these as "fetched, but only for non-visual
purposes" — this panel is the intended consumer that was never placed
in the default layout).

**Verdict: SHIP — as ambient, not a panel.**

Reasoning:
- Token budget is a real operational concern (Phase 136 Part 09
  documents synthesis wall-time blowups when budget is exceeded). The
  panel is small, focused, and already complete.
- It should not be a draggable panel. It is a single progress bar with
  a status pill — that is an **ambient indicator**, not a panel. It
  belongs in the sidebar (R6's territory) or the Compact view's status
  row, not in the grid.
- The `∞` empty-state for unlimited budget is good design.
- Accessibility: encodes state in both colour (emerald/amber/red) and
  text label (Available/Warning/Exhausted) — redundant encoding present.

### 1.4 `ArchitectureDiagramDetail` (419 LOC) — `architecture/ArchitectureDiagramDetail.tsx`

**What it is.** A full `@xyflow/react` + `elkjs` interactive graph
canvas. Module/file/external-ref/annotation/entry-point nodes with
custom renderers, dependency edges with arrow markers, ELK layered
auto-layout with architecture-layer partitioning, breadcrumb navigation,
drill-into modules, position persistence (drag-save), minimap, zoom
controls. A sidebar shows selected-node details with notes, ACRs, and
issue links. 12 supporting component files (`ModuleNode`, `FileNode`,
`DependencyEdge`, `BreadcrumbNav`, `DiagramToolbar`, `DiagramSidebar`,
etc.).

**Why it is not in the default layout.** No comment in the code says
why. The component is complete and functional — it handles loading,
empty, and error states. The likely reason is **scale**: the full
project graph is ~31,874 nodes / 55,588 edges. The component takes an
`ArchGraphResponse` with `modules`, `files`, `external_refs`, and
`edges` — if the backend returns the full graph, ELK layout of 31k
nodes would freeze the browser. The architecture endpoint likely
returns a **layer-0 module-level graph** (10 sub-atlases → ~10–50
module nodes), which is tractable. The drill-into pattern
(`onDrillInto(moduleId)`) confirms this is designed for hierarchical
navigation, not full-graph rendering.

**Verdict: SHIP — as a detail view, not a default-layout panel.**

Reasoning:
- This is the most capable visualization in the codebase. It is the
  only thing that answers "show me the architecture" interactively.
- It is already built, tested through dogfooding (Phase 71), and has
  position persistence. The work is done.
- It belongs in a detail view (expanded panel or dedicated route), not
  in the default grid. A graph canvas needs space — 392px is useless
  for a node-link diagram. The current default-layout panels are all
  392px wide (evidence §2.1).
- The `colorMode="dark"` hardcode on line 374 is a bug — it should
  respect the theme. This is a one-line fix.
- The minimap node colours (`#3b82f6`, `#6b7280`, `#a855f7`) are
  hardcoded hex, not design tokens. Minor.

### 1.5 `TraceGraph` (114 LOC) — `trace/TraceGraph.tsx`

**What it is.** Despite the name, this is **not a graph renderer**. It
is a vertical list of node cards, each showing a name, kind badge
(file/symbol/endpoint), language, and in/out degree counts. Uses Tremor
(`Badge`, `Flex`, `Text`). `TraceGraphMini` is a decorative SVG with
five hardcoded Bézier paths and five hardcoded circles — pure
decoration, no data binding.

**Overlap.** Overlaps `ArchitectureDiagramDetail` (which is an actual
graph renderer) and `TraceExplorer` (which is the actual trace search
UI). `TraceGraph` is a node list that adds nothing the explorer doesn't
already provide.

**Verdict: DELETE.**

Reasoning:
- The name is misleading — it implies graph rendering, delivers a list.
- `TraceGraphMini` is decoration with no data — the kind of thing §5
  (do-not-visualize) exists to prevent.
- The Tremor imports here are part of the 24-import count. Deleting this
  file removes 1 import.
- What is lost: nothing. `TraceExplorer` + `NodeDetailPanel` cover the
  trace interaction surface. `ArchitectureDiagramDetail` covers graph
  rendering.

### 1.6 Salvage summary

| Component | LOC | Verdict | Rationale |
|---|---|---|---|
| `ActivityHeatmap` | 277 | **Delete** | Data model mismatched (1–2 data points, not daily history); hue-only encoding; never wired |
| `IndexHealthPanel` | 269 | **Rework → fold** | Best health panel; scoring logic is domain knowledge; fold into consolidated health surface |
| `TokenBudgetPanel` | 104 | **Ship (ambient)** | Complete, focused, real operational concern; belongs in sidebar/Compact, not grid |
| `ArchitectureDiagramDetail` | 419 | **Ship (detail view)** | Most capable viz; already built; needs space; fix `colorMode` hardcode |
| `TraceGraph` | 114 | **Delete** | Not a graph renderer — it's a list; `TraceGraphMini` is decoration; overlaps TraceExplorer |

**Net: 2 ship, 1 rework/fold, 2 delete. 391 LOC deleted, 373 LOC
reworked/shipped.**

---

## 2. The Tremor decision

### 2.1 Facts

| Fact | Source |
|---|---|
| Installed version | `^3.14.0` (`packages/ui/package.json:44`) |
| Latest npm version | 3.18.7, published **2025-01-13** — no release in ~20 months |
| License | Apache 2.0 |
| Unpacked size | 482.8 KB, 436 files |
| React 19 support | **Open issue #1072**, opened May 2024, still unresolved as of June 2026. Depends on `@headlessui/react` 2.x bump (Tremor is on 1.x). |
| Maintenance status | **Effectively abandoned.** Vercel acquired Tremor in 2025. A Tremor co-founder confirmed on the community forum: "You can continue to use our components and blocks, but net-new development will be happening in shadcn/ui." Community sentiment: "Another dead project." |
| Weekly downloads | ~257K (inertia — large installed base, not active growth) |
| Chart components available | Area, Bar, Line, Donut, Sparkline, Tracker — **zero imported by this codebase** |
| Primitive components imported | `Card`, `Flex`, `Text`, `Badge`, `Title`, `TextInput`, `Select`, `SelectItem`, `Switch`, `Divider`, `Table`, `TableBody` — all duplicated by `primitives/` (19 components) |

### 2.2 The 24 imports by category

| Tremor primitive | Own `primitives/` equivalent | Import count |
|---|---|---|
| `Card` | `PanelChrome` / `PanelLoading` / plain `<div>` | 10 |
| `Flex` | `cn('flex ...')` | 9 |
| `Text` | `<span>` / `<p>` with token classes | 7 |
| `Badge` | `StatusBadge` (`status/StatusBadge.tsx`) | 8 |
| `Title` | `<h2>` / `<h3>` with token classes | 6 |
| `TextInput` | `primitives/PathInput.tsx`, `SearchableSelect.tsx` | 2 |
| `Select` / `SelectItem` | `primitives/Select.tsx`, `SearchableSelect.tsx` | 1 |
| `Switch` | `primitives/Toggle.tsx`, `SlidingSwitch.tsx` | 1 |
| `Divider` | `border-t border-border` | 1 |
| `Table` / `TableBody` | (stories only — `SearchComponents.stories.tsx`) | 1 |

Every Tremor primitive has a direct equivalent in the project's own
system. The replacement is mechanical.

### 2.3 Alternative charting libraries evaluated

| Library | Bundle | React-native | TS | Best for | Fit for SourcePrep |
|---|---|---|---|---|---|
| **Recharts** | ~380 KB | Yes (JSX) | Built-in | Standard charts (bar/line/area/pie) | **Best fit** — covers all chart types we'd need; shadcn/ui standard; React 19 compatible; well-maintained (27k stars, 48M weekly DL) |
| visx | ~450 KB | Yes (primitives) | Excellent | Custom/bespoke viz | Overkill — we need ~3 chart types, not a viz toolkit |
| Observable Plot | ~180 KB | No (`useRef`) | Excellent | Exploratory analysis | Wrong paradigm — not React-native, grammar-of-graphics is overkill |
| uPlot | ~50 KB | No (imperative) | Requires @types | High-perf time-series | Only relevant for run-history sparklines; too niche as a primary dep |
| Nivo | ~420 KB | Yes | Good | Themed dashboards | Heavier than Recharts, less community support |
| Apache ECharts | ~1 MB | No (wrapper) | Good | Large datasets, complex interactions | Massive overkill for 3 charts |
| Plain SVG | 0 KB | Yes | N/A | Simple bars, progress, sparklines | **Already used** — `IndexHealthPanel`'s `ScoreRing`, `StageProgressBar`, `TokenBudgetPanel` all use plain SVG/CSS. Sufficient for most proposals in §3. |

### 2.4 Observation: the bundle is not pristine

The project already ships `@xyflow/react` (~200 KB) + `elkjs` (~300 KB)
for the architecture diagram. Adding Recharts (~380 KB) would bring the
total viz-related bundle to ~880 KB. This is acceptable for a
developer tool (not a consumer-facing app), and the architecture diagram
already justifies the xyflow/elk cost.

---

## 3. Visualization proposals

Ranked by value. Each entry names the question, the data source, whether
the data exists today, the mark/form, and the target surface.

### 3.1 Pipeline stage tracker (rank 1)

**Question.** "What is SourcePrep doing right now, how far along is it,
and is anything broken?" — the single most important question the
dashboard answers.

**Data source.** `/pipeline/status` (already polled by
`GraphEnrichmentPipeline`). Per-stage: state (running/complete/stale/
error/idle), progress %, provenance (match/drift/self-healed),
pause state, duration.

**Data exists today?** Yes. This is the most data-rich surface in the
product. The `GraphEnrichmentPipeline` component (444+ LOC) already
consumes it.

**Current form.** A vertical list of 15 stage rows, grouped into three
collapsible sections (Fast Sync / Deep Enrichment / Finalize). Each row
has an icon, label, state badge, progress bar (`StageProgressBar`), and
provenance chip. The list is scannable but **long** — 15 rows at ~40px
each is 600px of vertical space.

**Proposed form.** A **horizontal stage strip** for the Compact/monitor
surface: 15 small cells in a row, each coloured by state (with redundant
shape/icon encoding — §7), clickable to expand the full stage list in
Standard view. The current vertical list remains in Standard as the
expanded form. The strip is the micro-viz; the list is the detail.

**Target surface.** Compact (strip) + Standard (list, as today).

**Why rank 1.** This is the product's hero visualization candidate (§4).
It is the one picture that says "here is what SourcePrep is doing."

### 3.2 Run history timeline (rank 2)

**Question.** "Is it getting slower? Which stage regressed?" —
currently unanswerable in the UI.

**Data source.** `GET /projects/{id}/pipeline/history` — returns runs
with `run_id`, `group`, `status`, `started_at`, `finished_at`,
`elapsed_seconds`, `total_stages`, `completed_stages`, `failed_stages`.
`GET /projects/{id}/pipeline/runs/{run_id}` — full run metadata with
per-stage detail.

**Data exists today?** Yes. The backend stores run history in SQLite
(`pipeline_run_history` table, `pipeline_history.py:112`). The endpoint
is live and tested. **Zero frontend consumers** (evidence §4.3).

**Proposed form.** A **horizontal bar chart** — one bar per run, bar
length = `elapsed_seconds`, bar colour = status (completed/failed, with
redundant encoding). Grouped by `group` (fast_sync / deep_enrichment /
finalize). Hover/click a bar to see per-stage breakdown. 20 runs
default (the API default limit). No need for Recharts — this is a simple
bar chart renderable in ~80 LOC of plain SVG + `map()`.

**Target surface.** Standard (detail view, expanded from the pipeline
panel). Not Compact — this is an explore question, not a monitor
question.

### 3.3 Freshness distribution (rank 3)

**Question.** "Where is the stale 0.5%?" — the scalar `99.5% traced`
hides the useful shape. Are the stale files in one module (a localized
problem) or scattered across twenty (a systemic problem)?

**Data source.** The trace index knows per-file `is_stale`. The atlas
has per-module freshness (visible in the live Atlas panel). A
per-module stale-file count would need to be aggregated from the trace
index + module map.

**Data exists today?** Partially. The `/projects/{id}/atlas` endpoint
returns sub-atlases with module-level metadata. Per-file stale status
exists in the trace index but is not exposed as a per-module aggregate
endpoint. **A new aggregation would be needed** — group stale files by
module, return `{module_id, module_name, total_files, stale_files}`.

**Proposed form.** A **sorted horizontal bar list** — one row per
module, bar shows `stale_files / total_files`, sorted descending by
stale count. Modules with 0 stale are omitted. A 20-row sorted list
beats a treemap here: the user wants to know *which* modules to look at,
not the proportion. A treemap would show area; a sorted list shows
priority.

**Target surface.** Standard (health/detail view). Compact: a single
"X files stale in Y modules" line if stale > 0.

### 3.4 Token/budget burn (rank 4)

**Question.** "How much budget has this run consumed, and will it
exhaust before finishing?"

**Data source.** `/pipeline/budget` (current window: `tokens_used`,
`max_tokens`, `remaining`, `window_resets_in`). `/token-usage`
(per-project token usage history).

**Data exists today?** Yes. Both endpoints are live. `TokenBudgetPanel`
already consumes `/pipeline/budget`. `/token-usage` is fetched but has
no visual consumer.

**Proposed form.** The existing `TokenBudgetPanel` progress bar is
sufficient for the current-window question. For run-over-run burn, a
**sparkline** of token usage per run (from `/token-usage` history)
would answer "is consumption trending up?" — but this is a nice-to-have,
not a must-have. Ship the progress bar as ambient (§1.3); defer the
sparkline until run-history is visualized (§3.2) and the two can share
the same timeline x-axis.

**Target surface.** Compact (progress bar, ambient) + Standard
(sparkline in detail, deferred).

### 3.5 Module coverage treemap (rank 5)

**Question.** "Which modules have the most code? Which have the most
concepts/observations?" — a size-and-coverage overview.

**Data source.** `/projects/{id}/atlas` (sub-atlases with module
metadata: file_count, node_count). `/concepts/stats` (concept count +
module coverage %). `/observations/stats` (observation count).

**Data exists today?** Yes. All three endpoints are live. The atlas
panel already shows module-level data as a list.

**Proposed form.** A **treemap** — area = file_count (or node_count),
colour = concept coverage % (light = uncovered, dark = well-covered).
Click a cell to drill into the module. This is one of the few cases
where a treemap beats a list: the user wants to see *relative size* and
*coverage* simultaneously, which a sorted list cannot do in one
dimension.

**Target surface.** Standard (detail view, expanded from atlas or
concepts panel). Not Compact.

### 3.6 Graph shape — coupling hotspots (rank 6)

**Question.** "Where are the coupling hotspots and import cycles?" —
232 cycles, hub files, fan-in/fan-out extremes.

**Data source.** `/projects/{id}/audit` (audit findings with coupling
hotspots, hub files, cycle detection). `/projects/{id}/trace/graph`
(symbol graph with in/out degree).

**Data exists today?** Yes. The audit endpoint is live and the audit
panel already renders findings as a list.

**Proposed form.** **Not a node-link diagram.** At 31k nodes, a
full-graph node-link diagram is useless — it produces a hairball. The
architecture diagram (§1.4) handles the *module-level* graph, which is
tractable (~10–50 nodes). For coupling hotspots, a **ranked list with
sparkline-style degree indicators** is better: top-20 files by
fan-in+fan-out, each with a horizontal bar showing in-degree (left) and
out-degree (right). This is the audit panel's existing list format with
a visual degree indicator added.

**Target surface.** Standard (audit panel, enhanced). Not Compact.

### 3.7 Concept and observation coverage (rank 7)

**Question.** "How much rationale exists, and where are the gaps?"

**Data source.** `/concepts/stats` (concept count, coverage_pct,
total_modules, covered_modules). `/observations/stats` (observation
count, per-file/symbol breakdown).

**Data exists today?** Yes. Both endpoints are live.

**Proposed form.** A **single number with a label** for Compact
("X concepts · Y% module coverage"). For Standard, a small-multiples
grid: one card per module, showing concept count and observation count,
sorted by coverage ascending (gaps first). This is a sorted list, not a
chart.

**Target surface.** Compact (scalar) + Standard (sorted list in a
detail view).

### 3.8 Proposal summary

| Rank | Visualization | Question | Data exists? | Form | Surface |
|---|---|---|---|---|---|
| 1 | Pipeline stage tracker | What's running, how far, what's broken? | Yes | Horizontal strip (Compact) + vertical list (Standard) | Compact + Standard |
| 2 | Run history timeline | Is it getting slower? Which stage regressed? | Yes | Horizontal bar chart, 20 runs | Standard detail |
| 3 | Freshness distribution | Where is the stale 0.5%? | Partial (needs aggregation) | Sorted horizontal bar list | Standard detail |
| 4 | Token/budget burn | Will budget exhaust before finishing? | Yes | Progress bar (now) + sparkline (deferred) | Compact (ambient) + Standard |
| 5 | Module coverage treemap | Which modules are biggest / least covered? | Yes | Treemap (area=size, colour=coverage) | Standard detail |
| 6 | Coupling hotspots | Where are the cycles and hubs? | Yes | Ranked list with degree bars | Standard (audit) |
| 7 | Concept/obs coverage | How much rationale exists, where are gaps? | Yes | Scalar (Compact) + sorted list (Standard) | Compact + Standard |

---

## 4. The hero-visualization argument

**The pipeline stage tracker is the hero visualization.** It is the one
picture that says "here is what SourcePrep is doing and how far along it
is."

Reasoning:
- The pipeline is the product. SourcePrep's core loop is "index → trace
  → enrich → synthesize." The 15-stage state machine is that loop. A
  visualization that shows where the pipeline is in that loop is a
  visualization of the product itself.
- It is the most data-rich surface. Every stage has state, progress,
  provenance, duration, and pause status — more dimensions than any
  other data source in the product.
- It answers the monitor question ("is it running, is anything broken")
  and the explore question ("how far along is it, what did each stage
  use") in the same frame, at different zoom levels (strip vs list).
- It is already the most prominent panel in the default layout
  (`trace-pipeline` / "Graph Enrichment" is visible on first run). The
  proposal is not to invent a hero — it is to **recognize** that the
  stage tracker is already the hero and give it the visual form that
  role deserves.

**What the hero is NOT:**
- Not the architecture diagram. That is an explore tool, not a status
  tool. It answers "what does the codebase look like," not "what is
  SourcePrep doing."
- Not a dashboard of charts. A gauge cluster would be decoration. The
  hero is a single, information-dense strip that compresses 15 stages
  into one glanceable row.

---

## 5. Do-not-visualize list

These are the specific temptations that a "dashboard" pulls toward, and
the reasoning for ruling them out. `D1` has cover to say no to any of
these.

| Temptation | Why it's decoration | What to do instead |
|---|---|---|
| **Donut chart of stage distribution** (X complete, Y running, Z stale) | A pipeline is sequential, not a distribution. 15 stages in a row is a sequence, not a pie. A donut loses ordering. | The stage strip (§3.1) preserves sequence. |
| **Gauge for "health score"** | A gauge is a donut with one needle. The `ScoreRing` in `IndexHealthPanel` is already the right form — a radial score with a number inside. A gauge adds a needle and adds nothing. | Keep `ScoreRing`; do not add gauges. |
| **Contribution heatmap of indexing activity** | The data doesn't support it (§1.1). Per-day indexing history is a vanity metric — nobody asks "how many files did I embed on Tuesday." | Delete `ActivityHeatmap`. Show "last built: Xh ago" as a timestamp. |
| **Node-link diagram of the full 31k-node graph** | A hairball. Unreadable, unperformant, unactionable. | Module-level architecture diagram (§1.4) + ranked coupling list (§3.6). |
| **Sparkline on every panel header** | Sparklines everywhere is the classic "dashboard disease." A sparkline on a panel that shows a single current value (e.g., "31,874 nodes") is decoration — the trend is not interesting. | Sparklines only where the trend answers a question (run history §3.2, token burn §3.4). |
| **Animated count-up on metric numbers** | Animation that delays information delivery. The number is the point; the count-up is a performance. | Show the final number immediately. |
| **World-map / geographic visualization** | No geographic data exists. No user asks "where are my nodes located geographically." | N/A — ruled out preemptively. |
| **Funnel chart of pipeline stages** | A funnel implies drop-off between stages. The pipeline doesn't lose items between stages — it transforms them. A funnel misrepresents the process. | The stage strip (§3.1) shows progression, not drop-off. |
| **`TraceGraphMini` decorative SVG** | Five hardcoded Bézier paths with no data binding. Pure ornament. | Delete with `TraceGraph` (§1.5). |

---

## 6. Compact micro-viz vocabulary

Compact is a monitor surface. It needs to answer "is it fresh, is it
running, is anything broken" at a glance. Proposed vocabulary: **five
marks, no more.**

| Mark | Form | Encodes | Redundant encoding |
|---|---|---|---|
| **Stage strip** | Row of 15 small cells (8×16px), one per pipeline stage | Stage state (running/complete/stale/error/disabled) | Cell fill colour + cell fill pattern (solid/diagonal-hatch/empty) + icon glyph on error states |
| **Status dot** | 8px circle | Project health (healthy/degraded/critical) | Colour + ring style (solid/dashed) + optional icon inside |
| **Progress bar** | 2px horizontal bar, 0–100% fill | Single-stage or overall pipeline progress | Fill width + numeric % label on hover |
| **Sparkline** | 40×12px line, last N runs | Run duration trend (up = slower) | Line direction + optional min/max labels |
| **Scalar with label** | `<number> <unit>` text, e.g., "2,190 files" | A single current value | N/A — text is already accessible |

**Composition rules:**
- Compact composes from these five marks only. No charts, no treemaps,
  no node-link diagrams.
- The stage strip is the hero mark — it gets the most pixels.
- Status dots are for ambient indicators (project health, budget state,
  watcher status) that don't need a bar.
- Progress bars are for active operations only — when nothing is
  running, they are absent, not empty.
- Sparklines are for the run-history timeline only. One sparkline per
  group (fast_sync / deep_enrichment), not per stage.
- Scalars are for "last built Xh ago", "Y files traced", "Z concepts" —
  numbers that don't need a visual form.

**Legibility constraints (§7):** every mark must work in light and dark
themes, and must not rely on colour alone. The stage strip's redundant
encoding (fill pattern + icon) is the critical one — it is the hero
mark and it currently relies on green/amber/red in the existing UI.

---

## 7. Accessibility and theming rules

All proposals in §3 and all marks in §6 must satisfy these rules.

### 7.1 Redundant encoding (no colour-alone)

The existing UI uses green/amber/red heavily for stage state. This is a
colour-only encoding that fails for:
- Deuteranopia / protanopia (red-green colour blindness, ~8% of men)
- High-contrast mode (Windows) which may override colours
- Monochrome screenshots / printing

**Rule:** every state encoded in colour must also be encoded in shape,
pattern, icon, or text. Specifically:

| State | Colour | Redundant encoding |
|---|---|---|
| Complete / fresh | Green | Solid fill + checkmark icon |
| Running | Blue | Diagonal-stripe fill + spinner/pulse animation |
| Stale | Amber | Dotted fill + clock icon |
| Error / failed | Red | Crosshatch fill + alert icon |
| Disabled / not built | Gray | Empty (border only) + dash icon |

This applies to the stage strip, status dots, progress bars, and any
bar chart that encodes status in colour.

### 7.2 Theme parity

The design token system (`tokens/index.css`) defines semantic colours
for both light and dark modes:
- `--success`, `--warning`, `--error`, `--info` (with `-muted` variants)
- `--surface`, `--surface-raised`, `--border`, `--text`, `--text-muted`

**Rule:** all visualizations must use these tokens, not hardcoded hex
values. Current violations found:
- `ArchitectureDiagramDetail.tsx:374` — `colorMode="dark"` hardcoded
- `ArchitectureDiagramDetail.tsx:378–383` — minimap/controls use
  hardcoded `#27272a`, `#3b82f6`, `#6b7280`, `#a855f7`, `!bg-zinc-900`
- `ActivityHeatmap.tsx:41–60` — hardcoded `bg-cyan-*`, `bg-amber-*`,
  `bg-green-*` (moot — component is deleted)
- `TokenBudgetPanel.tsx:36–40` — hardcoded `bg-red-500`, `bg-amber-500`,
  `bg-emerald-500` (should be `bg-success`, `bg-warning`, `bg-error`)

### 7.3 No house dataviz palette exists

There is no `dataviz` skill, no chart-specific palette, and no
`viz-palette` token set in the repo. The only related file is
`goalposts/RoadmapTimeline.tsx` which mentions "data-viz approach" in a
comment but defines no palette.

**Rule:** if D1 introduces charts that need a categorical palette (e.g.,
the treemap's coverage gradient), it should define a `--viz-*` token
family in `tokens/index.css` with light/dark variants, rather than
hardcoding chart colours. The semantic tokens (`--success`/`--warning`/
`--error`/`--info`) are sufficient for sequential/diverging encodings.

### 7.4 Reduced motion

`tokens/index.css:319` already defines a `prefers-reduced-motion` media
query that zeroes animation/transition durations. Visualizations must
respect this — no custom animations that bypass the media query. The
stage strip's "running" pulse and the progress bar's fill transition
are covered by the existing rule.

### 7.5 Keyboard accessibility

The architecture diagram's xyflow canvas is keyboard-navigable
(xyflow supports arrow-key node navigation). The stage strip's cells
must be focusable (`tabindex`) and activatable (Enter/Space to expand
to the full stage list). Bar charts and treemaps should have a
text-based fallback (the sorted list) that is keyboard-navigable, per
§3.3 and §3.6.

---

## 8. Recommendations

> `D1` may disagree with these without discarding §1–7.

### 8.1 Tremor: drop it

**Recommendation: Option 1 — Drop Tremor.** Replace all 24 imports with
`primitives/` equivalents or plain HTML + token classes.

Rationale:
- Tremor is effectively abandoned (Vercel acquisition, no releases in
  20 months, React 19 unresolved, co-founder confirmed development
  moved to shadcn/ui).
- Zero chart components are imported. The dependency's actual purpose
  is unused.
- Every Tremor primitive has a direct `primitives/` equivalent (§2.2).
  The migration is mechanical.
- Adding a charting library later (Recharts, if run-history or treemap
  proposals are accepted) is independent of this decision. Dropping
  Tremor now does not foreclose charts later.

**Migration cost:** ~24 files, each a 1–3 line import swap + className
adjustment. Estimated 2–4 hours of mechanical work. No logic changes.
The `Table`/`TableBody` import in `SearchComponents.stories.tsx` is
stories-only and can be replaced with a plain `<table>`.

**What we lose:** an easy path to Tremor's chart components. But we
were never using them, and Tremor's charts are not coming (the library
is abandoned). Recharts is a strictly better path if charts are needed.

### 8.2 Charting library: Recharts (if needed)

**Recommendation: add Recharts only when the first chart proposal from
§3 is actually implemented.** Do not add it speculatively.

Rationale:
- Most proposals in §3 are plain SVG or sorted lists (§3.2 bar chart,
  §3.3 sorted list, §3.6 ranked list, §3.7 scalar/list). Recharts is
  only needed for the treemap (§3.5) — and even that can be done in
  plain SVG for a small number of modules.
- The project already ships xyflow + elkjs; adding Recharts (~380 KB)
  is acceptable but not free. Defer until a chart actually needs it.
- Recharts is the shadcn/ui standard, React 19 compatible, and the
  pragmatic React charting default (27k stars, 48M weekly downloads).

### 8.3 Salvage actions

| Action | Component | Effort |
|---|---|---|
| Delete | `ActivityHeatmap.tsx`, its Storybook story, its registry entry | 1 file + 1 story + 1 registry line |
| Delete | `TraceGraph.tsx`, its Storybook story | 1 file + 1 story |
| Fold | `IndexHealthPanel` content into consolidated health surface (R2 decides target) | Move `ScoreRing` + scoring logic + metric grid; delete panel chrome |
| Ship as ambient | `TokenBudgetPanel` → sidebar or Compact status row (R6 places) | Move from panel registry to ambient slot; no code changes to the component itself |
| Ship as detail | `ArchitectureDiagramDetail` → detail view / expanded route | Fix `colorMode="dark"` hardcode (1 line); replace hardcoded minimap hex with tokens (~5 lines); keep in detail view, not default grid |

### 8.4 The hero visualization

**Recommendation: the pipeline stage tracker is the hero.** Design the
Compact surface around the stage strip (§6). Design the Standard
surface around the expanded stage list (today's `GraphEnrichmentPipeline`,
reworked per R4's density findings). Do not add a competing hero
(gauge cluster, donut, etc.).

### 8.5 What to build first

If D1 accepts these proposals, the implementation priority is:
1. Drop Tremor (mechanical, unblocks R4's primitive consolidation)
2. Pipeline stage strip for Compact (§3.1 / §6) — the hero mark
3. Run history bar chart (§3.2) — highest-value unrendered data
4. Fold `IndexHealthPanel` into the health surface (§1.2)
5. Ship `TokenBudgetPanel` as ambient (§1.3)
6. Ship `ArchitectureDiagramDetail` as a detail view (§1.4)
7. Delete `ActivityHeatmap` + `TraceGraph` (§1.1, §1.5)
8. Freshness distribution (§3.3) — needs a backend aggregation endpoint
9. Module coverage treemap (§3.5) — needs Recharts or custom SVG
10. Coupling hotspot degree bars (§3.6) — enhancement to existing audit panel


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

### Specific to R5

- **"Drop Tremor" (§8.1) is unaffected** by the decisions and stands.
- **Your salvage verdicts gain context.** Per Eric's correction, the
  unshipped viz components (`ActivityHeatmap`, `IndexHealthPanel`,
  `TokenBudgetPanel`, and the `architecture` diagram) are unfinished
  work, not deliberately-withheld features. Where you recommended
  "rework", weigh that as *building something new that reuses code*
  rather than *finishing something nearly done* — the effort estimates
  may need adjusting upward.
- **Correction (mine, not yours):** an earlier version of this note
  said `activity-heatmap` has no content wired. That was a baseline
  error, since retracted. It **is** wired, with a real data source and a
  proper empty state. Treat it as a working component that is simply
  absent from the default layout — which, if anything, strengthens a
  "ship it" verdict.
- **Compact is a small desktop-app window.** Your micro-viz vocabulary
  should state the actual pixel budget it targets, and each mark should
  still read at ~320px (the VS Code case, flagged as interesting but
  not decided).

### Content review — 2026-09-04

**Verdict: accept.**

**Your Tremor maintenance claim was independently verified.** Installed
`3.18.7`; npm's latest is also `3.18.7`, last published `2025-01-13` —
20 months stale as of today. Your "no releases in 20 months" is exact.
(Note the baseline said "we are on `^3.14.0`"; that is the declared
range, resolving to 3.18.7. No conflict.)

**"Drop Tremor; add Recharts only when a chart proposal is actually
implemented" is the right shape of answer** — it separates the
dependency-hygiene decision from the charting decision, so neither
blocks the other. The 2–4 hour mechanical migration estimate is
credible given the imports are all primitives.

**Note the retraction above changes one input.** `activity-heatmap` is
wired and working, with a real endpoint and a proper empty state. If
your salvage verdict discounted it as unreachable, it deserves
re-weighting — it is a finished component that is simply absent from the
default layout, which is the cheapest possible "ship it".

**For `D1`:** your §3 proposals converge with R3's finding that the
steady-state user is supervising an agent rather than watching a build.
A visualization that answers *"is my agent getting good context?"* would
be the highest-value new chart in the set, and it is not currently on
your ranked list. Worth adding.
