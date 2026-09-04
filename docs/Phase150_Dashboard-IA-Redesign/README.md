# Phase 150 — Dashboard Information Architecture & Layout Redesign

> **The bet:** The dashboard is a *panel container* that has been
> mistaken for a *product*. Every question a user might ask got its own
> panel (29 registered), nothing was ever removed (4 are documented as
> "Sunset" in their own source comments, 4 more render nothing at all),
> and `react-grid-layout` treats all of them as equal peers on an
> infinite free-form canvas. The bet: the dashboard's problem is not
> visual design or any individual panel — it is that **free-form panel
> arrangement is currently doing the job of information architecture,
> and it cannot do that job.** Replace the canvas with a task-derived
> hierarchy and the density/readability problems largely dissolve as a
> side effect.

**Status:** Open — research phase. **No solution chosen.** This phase
records the audit, defines seven research paths, and will collect their
findings. The design pass (`D1`) is explicitly required to return
*competing* options, not a single recommendation.

**Owner:** Eric (created 2026-09-04).

**Deliverable of this phase:** two layout variants, decided together —
**Standard** (the explore surface) and **Compact** (a *monitor* surface
with a deliberately reduced information set, not a squeezed Standard).

**Primary code (candidate touch sites):**
`packages/ui/src/config/panelRegistry.ts` (the 29-panel registry),
`packages/ui/src/types/layout.ts` (`DEFAULT_LAYOUT`, `toGridLayout`,
`computeGridCols`, `adjustLayoutForColChange`),
`packages/ui/src/components/layout/` (`DashboardGrid`,
`ModularDashboard`, `PanelChrome`, `PanelPicker`, `AutoHeightPanel`,
`useLayoutPersistence`),
`packages/ui/src/components/navigation/` (`AppShell`, `Sidebar`,
`ProjectList`, `SidebarPipelineQueue`, `SidebarAIGateway`),
`packages/ui/src/components/viz/` (the three unused viz components),
`src/prep/dashboard/src/App.tsx` (1,352 lines),
`src/prep/dashboard/src/hooks/useDashboardPanels.tsx` (1,607 lines).

**Predecessors:** Phase 98 (`Dashboard-Optimization`, `UI-UPDATE` — the
last time layout was addressed), Phase 65 (panel sunsets that were
never removed from the registry), Phase 118 (`UISmoke` — the smoke
harness that should gain regression coverage for whatever we land),
Phase 145 (`Pipeline-UI-Reliability` — established that UI/API desync
is a first-class failure mode; several findings here are its
descendants).

**Related phases:** Phase 71 (architecture diagram — xyflow/elk stack
currently not in the default layout), Phase 74 (concepts panel), Phase
63 (opportunities panel — the merge target that was never finished),
Phase 104 (SubAtlas), Phase 117 (rebuild granularity — owns the
pipeline controls the Compact view must expose).

---

## Why this phase exists

A live audit of the running dashboard on 2026-09-04 (daemon up, real
SourcePrep project, measured at 1280×800 / 1600×1000 / 2560×1000)
produced findings that are not fixable panel-by-panel. Full numbers and
reproduction method in [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md).
The short version:

| Finding | Measurement |
|---|---|
| Canvas is mostly empty | **59% fill** at 1600×1000; 288px and 156px holes between column groups |
| Panels never widen | Still **392px** at a 2560px viewport; ~1000px of screen unused |
| Right column clipped | **200px overflow, no scrollbar**, persists 40s+ at 1280×800 |
| Registry bloat | **29 panels**; 10 visible by default, 3 of those collapsed to 64px stubs |
| Panels that render nothing | **4** registered with no content wired; one is user-toggleable |
| Truncation | Queue rows show **184px of a 727px** string — 25% |
| Contradictory panels | "99.5% traced · 0 stale" adjacent to "No project loaded · 0 Total" |
| Unused charting dep | `@tremor/react` imported 24× for **zero** chart components |
| Unrendered backend data | `/pipeline/history`, `/pipeline/runs/{id}`, `/observations/stats` have **0** frontend consumers |

The through-line: these are all downstream of one decision — that the
dashboard is an arrangement of independent panels rather than an
answer to a set of questions.

---

## Scope

**In scope**
- Information architecture: what surfaces exist, what belongs on each
- Two layout variants (Standard + Compact) and how they share a component tree
- Panel consolidation: which of the 29 survive, merge, or die
- The left sidebar and the pipeline queue as a first-class surface
- Data visualization: what to render, and what to do with the half-built viz
- The layout engine itself (`react-grid-layout` vs alternatives)
- Density system (tokens, type ramp, spacing scale)

**Out of scope for this phase**
- Visual aesthetics: color palette, brand, iconography, illustration
- The settings overlay's internal design (its *contents* are in scope
  only where they duplicate a panel)
- Marketing/docs sites (`websites/apps/*`)
- The VS Code extension webview (noted as a future consumer of Compact;
  not designed here)
- Backend/API changes, except where a brief identifies a needed endpoint

---

## The seven briefs

Six research briefs run **in parallel** — none depends on another. `D1`
consumes all six plus the evidence pack.

| # | Brief | Needs | Output |
|---|---|---|---|
| — | [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) | — | Shared facts. **Every agent reads this first.** |
| R1 | [Competitive teardowns](R1_competitive-teardowns.md) | Web | `R1_FINDINGS_competitive-patterns.md` |
| R2 | [Panel census & internal audit](R2_panel-census-internal.md) | Repo | `R2_FINDINGS_panel-disposition.md` |
| R3 | [Task model / JTBD](R3_task-model-jtbd.md) | Repo + product judgment | `R3_FINDINGS_task-model.md` |
| R4 | [Layout engine & density tech](R4_layout-engine-density.md) | Repo + web | `R4_FINDINGS_layout-options.md` |
| R5 | [Data visualization opportunities](R5_dataviz-opportunities.md) | Repo + web | `R5_FINDINGS_dataviz-plan.md` |
| R6 | [Sidebar & pipeline queue](R6_sidebar-and-queue.md) | Repo | `R6_FINDINGS_sidebar-queue.md` |
| D1 | [Design pass](D1_design-pass-brief.md) | All of the above | `D1_DESIGN_standard-and-compact.md` |

### Running the handoff

Each brief is self-contained: research question, why it matters, what is
already known, method, explicit deliverable, output filename, and what
is out of scope. An agent should be able to execute one without reading
the others.

Two rules that apply to every brief:

1. **Start from `00_EVIDENCE_baseline.md`.** Do not re-derive the
   baseline measurements. If you believe a baseline fact is wrong, say
   so explicitly in your findings with your own measurement — do not
   silently substitute it.
2. **Separate observation from recommendation.** Findings docs must
   keep "what is true" and "what I think we should do" in distinct
   sections. `D1` needs to be able to disagree with a recommendation
   without discarding the evidence under it.

---

## Decision log

Decisions made so far, and by whom. Append; do not rewrite.

| Date | Decision | Rationale |
|---|---|---|
| 2026-09-04 | Compact = **reduced information set**, not a density toggle | Compact answers "is it fresh, is it running, is anything broken" — a *monitor* view. Standard is the *explore* view. Density is a separate, orthogonal axis (see R4). |
| 2026-09-04 | Seven briefs + shared evidence pack | Six parallel research paths avoid re-deriving the same baseline; `D1` synthesises. |
| 2026-09-04 | `D1` must return 2–3 **competing** layout options | The cohesive plan is chosen *after* research, by Eric. A single recommendation dressed as options forecloses that. |

### Open questions for Eric (not for the research agents)

These are product calls that research can inform but not make. `D1`
should present them as explicit forks:

- **Is free-form drag-and-drop panel arrangement a keeper?** It is
  currently the primary organizing principle. Retaining it as a
  power-user escape hatch inside a fixed route is a different product
  than retaining it as the top-level model.
- **Is per-user layout persistence worth its cost?** `useLayoutPersistence`
  spans localStorage + backend with conflict resolution via `savedAt`.
  A fixed layout deletes that entire class of bug.
- **Does Compact ship as a mode of the dashboard, or as the seed of a
  separate surface** (VS Code webview / menubar)? The information design
  is the same either way; the delivery is not.
