# R5 — Data Visualization: Opportunities, Salvage, and the Tremor Decision

**Needs:** repo access (`packages/ui/src/components/viz`, `architecture`,
`trace`, `src/prep/api/routers`) + web (library evaluation).
**Output:** `R5_FINDINGS_dataviz-plan.md` in this directory.
**Runs in parallel with:** R1–R4, R6.
**Read first:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) §4
and [`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md) §3.2.

> **Decided 2026-09-04 — do not re-open.** Free-form drag-and-drop
> arrangement and per-user layout persistence are **removed**. Compact is
> **a small window shape for the desktop app** carrying a reduced
> information set. See the README decision log.

---

## 1. Research question

**SourcePrep holds unusually rich structural data. What is worth
visualizing, what should stay as text, what do we do with the
visualizations already half-built, and do we keep Tremor?**

## 2. Why it matters

Three separate problems collide here.

**We built visualizations and shipped none of them.** `ActivityHeatmap`
(277 LOC), `IndexHealthPanel` (269), `TokenBudgetPanel` (104), the
`@xyflow/react` + `elkjs` architecture diagram, and `TraceGraph` are all
absent from the default layout or outright unwired
(`activity-heatmap` has no content entry at all). That is real work
sitting at zero utilisation — either it should ship, or it should be
deleted, and right now it is doing neither.

**We are paying for a charting library and using none of its charts.**
`@tremor/react` is imported 24 times across `packages/ui/src`, every
import for `Card` / `Flex` / `Text` / `Badge` / `Title` / `TextInput` /
`Switch` / `Divider` / `Table`. Zero chart components. It functions as a
second primitive system competing with our own `primitives/` (19
components).

**The backend collects history nobody sees.** `/pipeline/history`,
`/pipeline/runs/{run_id}`, `/pipeline/runs/{id}/stages/{sid}/manifest`
and `/observations/stats` have **zero** frontend consumers. Run-over-run
timings and per-stage manifests exist and are invisible.

There is also a trap to avoid: "dashboard" invites charts, and most of
them would be decoration. This brief must be as clear about what *not*
to visualize as about what to.

## 3. What is already known

Evidence §4 — the component inventory with LOC and ship status, the
full Tremor import audit, and the unconsumed-endpoint table. Do not
re-derive.

Also relevant: the project graph is ~31,874 nodes / 55,588 edges with
232 import cycles across 2,191 files, and the atlas produces 10
sub-atlases. Scale matters for any node-link proposal.

## 4. Lines of inquiry

### 4.1 Salvage assessment

For each existing viz component: is it worth shipping, reworking, or
deleting?

| Component | Questions |
|---|---|
| `ActivityHeatmap` (277) | GitHub-style contribution grid over indexing activity. Does `/projects/{id}/activity` return enough to fill it? Does anyone need per-day indexing history, or is this a vanity metric? Note it has **no `panelContent` entry** — was it ever wired? |
| `IndexHealthPanel` (269) | Overlaps `status` ("Knowledge Status") and `graph-structure`. Is this the *good* version of a panel we shipped a worse version of? Coordinate with R2's disposition table. |
| `TokenBudgetPanel` (104) | Reads `/pipeline/budget` + `/token-usage`. Budget is a real operational concern (see Phase 136 Part 09 on synthesis wall-time). Should this be ambient rather than a panel? |
| `ArchitectureDiagramDetail` (xyflow + elk) | The most capable thing in the codebase and it is not in the default layout. Why? Performance at 31k nodes? Incomplete? Find the reason before recommending. |
| `TraceGraph` | Overlaps the architecture diagram. Two graph renderers — do we need both? |

For each, state: ship as-is / rework / fold into another panel / delete.
Where you say delete, name what is lost.

### 4.2 The Tremor decision

Three coherent options; evaluate all three:

1. **Drop Tremor.** Replace 24 imports with `primitives/` equivalents.
   Removes a dependency and a competing primitive system. Cost: the
   replacement work, and we lose an easy path to charts later.
2. **Keep Tremor and actually use its charts.** It has area/bar/line/
   donut/spark components and a `Tracker`. Cost: we then have two
   primitive systems permanently, and Tremor's design opinions on our
   surfaces.
3. **Keep Tremor for charts only**, migrate the 24 primitive imports to
   `primitives/`. Clean separation. Cost: still a dependency, and a rule
   that must be enforced.

Check Tremor's current maintenance status and version (we are on
`^3.14.0`), its React 18/19 posture, bundle cost, and its licence.
If a different charting library is a better fit, evaluate it here —
consider Recharts, visx, Observable Plot, uPlot, and plain SVG. Weigh
that we already ship `@xyflow/react` + `elkjs`, so the bundle is not
pristine.

### 4.3 What is worth visualizing

Work from the data, not from chart types. Candidate territories:

- **Pipeline state.** The 15-stage state machine with per-stage
  progress, provenance (match/drift/self-healed) and pause state.
  Argue whether this is the product's **hero visualization** — the one
  picture that says "here is what SourcePrep is doing and how far along
  it is". It is currently a vertical list of stage rows.
- **Run history.** `/pipeline/history` + `/pipeline/runs/{id}`. Duration
  per stage, run over run. Answers "is it getting slower?" and "which
  stage regressed?" — currently unanswerable in the UI.
- **Freshness distribution.** Not "99.5% traced" as a single number but
  *where* the stale 0.5% is. The scalar hides the useful shape.
- **Coverage / knowledge depth per module.** The atlas has sub-atlases
  with per-module freshness (visible in the live Atlas panel). A
  treemap or small-multiples over modules may beat a list.
- **Graph shape.** 232 import cycles, hub files, coupling hotspots.
  At 31k nodes a node-link diagram of the whole graph is almost
  certainly useless — say so if you agree, and propose what replaces it
  (aggregated module-level graph, matrix, ranked list with sparklines).
- **Token/budget burn** over a run.
- **Concept and observation coverage.** `/concepts/stats`,
  `/observations/stats` — how much rationale exists, and where the gaps
  are.

For each: what question it answers (cross-reference R3's task list if
available; if not, state the question yourself), what data feeds it,
whether that data exists today, and which surface it belongs on
(Standard / Compact / detail view / nowhere).

### 4.4 What NOT to visualize

Explicitly list the charts that would be decoration. A "dashboard" pulls
toward sparklines and donuts for their own sake. A number with a good
label beats a gauge; a sorted list beats a bar chart of six categories.
Name the specific temptations here and rule them out, so `D1` has
cover to say no.

### 4.5 Micro-visualization for Compact

Compact is **a small desktop-app window** with a reduced information
set. It needs *micro*-viz: sparklines, a single progress bar, a status
dot row, a stage-tracker strip. Propose a small vocabulary — no more
than four or five marks — that Compact composes from.

Constraints: legible at a glance, correct in both themes, never
colour-alone, and each mark must still read at **~320px wide** (Eric has
flagged a VS Code panel as an interesting adjacent surface). A mark that
needs 600px is not in the vocabulary.

Note also `00b` §3.2: Codebase Atlas and Concepts — the richest
candidates for real visualization — currently sit starved at 16 rows,
below the fold, at the bottom of a 2.3-screen scroll. The redesign
frees that space. Say what you would do with it.

### 4.6 Accessibility and theming

The dashboard is theme-aware. Every proposal must work in light and
dark, and must not encode status in hue alone (the live UI uses
green/amber/red heavily for stage state). Specify redundant encodings —
shape, icon, position, or text. If a `dataviz` skill or a house
palette exists in the repo, use it and say so.

## 5. Deliverable

`R5_FINDINGS_dataviz-plan.md`:

1. **Salvage verdicts** (§4.1) — one row per existing component:
   ship / rework / fold / delete, with reasoning.
2. **Tremor decision** (§4.2) — a recommendation with the migration cost
   of each option, and the maintenance/licence facts you found.
3. **Visualization proposals** (§4.3) — each with the question answered,
   the data source, whether it exists today, the mark/form, and the
   target surface. Rank them.
4. **The hero-visualization argument** — what the one picture is, or a
   reasoned case that there shouldn't be one.
5. **Do-not-visualize list** (§4.4).
6. **Compact micro-viz vocabulary** (§4.5).
7. **Accessibility rules** (§4.6) that all of the above must satisfy.

## 6. Out of scope

- Building anything. Sketches and static mockups are welcome; production
  components are not.
- Layout placement beyond naming a target surface — `D1` places.
- Backend changes. If a proposal needs data that does not exist, say so
  and describe the shape needed; do not design the endpoint.

## 7. Quality bar

Every proposed visualization must name the question it answers and the
endpoint that feeds it. A proposal whose data does not exist must be
labelled as such. The do-not-visualize list must be non-empty — if
everything is worth charting, the analysis was not critical enough.
