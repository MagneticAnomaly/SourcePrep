# Phase 150 — Baseline Evidence

**Measured:** 2026-09-04, against `main` @ `2691fc91`, daemon running on
:8400, dashboard dev server on :5174, real SourcePrep project
(`f1636374-abc6-410d-99ee-822120379e79`, 2,191 files / 31,874 nodes).

**Purpose.** This is the shared factual ground for briefs R1–R6 and D1.
**Read it before starting your brief. Do not re-derive these numbers.**
If you believe one is wrong, state your own measurement explicitly in
your findings and flag the disagreement — do not silently substitute it.

> **Important scoping correction.** The live measurements in §2 and §3
> were taken against **Eric's hand-tuned saved layout**, not the shipped
> `DEFAULT_LAYOUT`. The dashboard loads the persisted layout from
> `localStorage`, so that is what rendered. This makes the findings
> *stronger*, not weaker — see
> [`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md) §3.4.
> §1 (the panel census) is read from source and describes the shipped
> default correctly.

**Reproduction.** Everything below was measured either by reading source
or by executing JavaScript against the live page. Where a number came
from the live page, the method is given so you can re-run it.

---

## 1. Panel census

29 panels in `PANEL_REGISTRY` (`packages/ui/src/config/panelRegistry.ts`).
21 appear in `DEFAULT_LAYOUT` (`packages/ui/src/types/layout.ts:79`).
10 are visible on first run; 3 of those 10 are collapsed to 64px stubs.
25 have content wired in `useDashboardPanels.tsx`; 7 have an expanded
"details" view.

| id | title | category | devOnly | in layout | visible | collapsed | content | details |
|---|---|---|---|---|---|---|---|---|
| `log-console` | Process Logs | status | – | Y | ✔ | **collapsed** | ✔ | – |
| `usage-guide` | Quick Start | status | – | Y | ✘ | ✔ | ✔ | – |
| `mcp-snippet` | MCP Setup Snippet | config | – | Y | ✔ | **collapsed** | ✔ | – |
| `status` | Knowledge Status | status | – | Y | ✔ | – | ✔ | – |
| `build` | Rebuild Knowledge | status | **Y** | **NO** | – | – | ✔ | – |
| `llm-status` | AI Gateway | status | **Y** | Y | ✘ | – | ✔ | ✔ |
| `search` | Search | search | – | Y | ✘ | – | ✔ | – |
| `context-options` | Context Assembler | context | – | Y | ✘ | ✔ | ✔ | – |
| `results` | Retrieved Context | search | – | Y | ✘ | ✔ | ✔ | – |
| `context-output` | Prompt Buffer | context | – | Y | ✘ | ✔ | ✔ | – |
| `file-tree` | Knowledge Scope | search | – | Y | ✔ | – | ✔ | ✔ |
| `trace` | Code Graph Explorer | search | – | Y | ✘ | – | ✔ | – |
| `deep-analysis` | Deep Analysis | config | – | Y | ✘ | – | ✔ | – |
| `trace-pipeline` | Graph Enrichment | status | – | Y | ✔ | – | ✔ | – |
| `graph-structure` | Graph Scope | status | – | Y | ✔ | – | ✔ | ✔ |
| `index-health` | Knowledge Health | status | – | **NO** | – | – | ✔ | – |
| `atlas` | Codebase Atlas | status | – | Y | ✔ | – | ✔ | – |
| `token-budget` | Token Budget | config | – | Y | ✘ | – | ✔ | – |
| `audit` | Codebase Audit | status | – | Y | ✔ | – | ✔ | – |
| `spaghetti` | Spaghetti Finder | status | **Y** | **NO** | – | – | ✔ | – |
| `activity-heatmap` | Knowledge Activity | status | – | **NO** | – | – | **NO** | – |
| `goalposts` | Goalposts | status | **Y** | **NO** | – | – | **NO** | – |
| `health_scanner` | Health Scanner | status | **Y** | **NO** | – | – | ✔ | – |
| `advisor` | Advisor | status | **Y** | **NO** | – | – | **NO** | – |
| `roadmap` | Roadmap | status | **Y** | **NO** | – | – | **NO** | – |
| `opportunities` | Opportunities | status | **Y** | **NO** | – | – | ✔ | – |
| `agent-ops` | Agent Operations | config | – | Y | ✔ | **collapsed** | ✔ | ✔ |
| `architecture` | Architecture | context | – | **NO** | – | – | ✔ | ✔ |
| `concepts` | Concepts | context | – | Y | ✔ | – | ✔ | ✔ |

### 1.1 Derived facts

- ~~**4 panels are registered with no content wired**~~ — **RETRACTED
  2026-09-04.** This was wrong. R2's findings disputed it, and R2 was
  right. **All 29 registry ids have a `panelContent` entry.**

  The error was mine and it was a regex artifact: `activity-heatmap`,
  `advisor`, `goalposts` and `roadmap` are written as *ternaries*
  (`'activity-heatmap': props.activityData ? (…) : (…)`), and the
  extraction pattern required `:` followed directly by `(`. Re-run with
  a corrected pattern: 29 content keys, 29 registry ids, **zero
  unwired**.

  `activity-heatmap` in particular has a proper empty state — *"No
  activity data available yet. Build your index to see activity."* —
  and a real data source (`GET /projects/{id}/activity`, fetched in
  `App.tsx:895`). It is not an empty panel; it is an empty *state*
  before the first build. The claimed defect does not exist.

  What the four do share is a **loading/empty placeholder** until their
  backing hook resolves, which is ordinary behaviour, not a defect.
- **2 `DEFAULT_LAYOUT` entries have no registry definition**:
  `agent-scope`, `watch`. Dangling.
- **8 registry panels have no default position** at all.
- **5 panels are marked "Sunset" in their own source comments** and are
  still registered: `llm-status` (Phase 74), `spaghetti` (Phase 65),
  `goalposts` (Phase 65), `health_scanner` (Phase 65), `advisor`
  (Phase 65). Three of them — `spaghetti`, `health_scanner`, `advisor` —
  say their functionality "merged into Opportunities panel".
  `opportunities` is itself `devOnly` and absent from the default
  layout, **so the merge target ships to nobody.** `goalposts`' comment
  is different: "future revisit with roadmap_layout_concept.png".
- **Category distribution is degenerate**: `status` 17, `search` 4,
  `context` 4, `config` 4. 59% of panels are one category.
- **`getPanelsByCategory()` is exported from the package index and
  called by nothing.** The `category` field is written 29 times and read
  zero times for UI purposes. `PanelPicker` renders
  `panelDefinitions.map(...)` as a flat list.
- The live picker showed **21 items**, flat, unsearchable, in a 256px
  dropdown. 21 is exactly the non-`devOnly` set — dev panels were off in
  that session, so this is what an ordinary user is offered.

### 1.3 The dev gate does not cover the unfinished panels

**Eric, 2026-09-04:** *"hidden panels are things I didn't ask for, half
built ideas and partial plans eventually rolled into other plans, none
are prepared for users and are behind the dev build."*

The first half is authoritative product context. The second half is not
true of most of them.

Of the 19 panels that are not visible by default, only **8 carry
`devOnly: true`**. The other **11 appear in an ordinary user's panel
picker**:

| Offered to users, not ready for them | Dev-gated (correctly hidden) |
|---|---|
| `usage-guide` — Quick Start | `build` — Rebuild Knowledge |
| `search` — Search | `llm-status` — AI Gateway |
| `context-options` — Context Assembler | `spaghetti` — Spaghetti Finder |
| `results` — Retrieved Context | `goalposts` — Goalposts |
| `context-output` — Prompt Buffer | `health_scanner` — Health Scanner |
| `trace` — Code Graph Explorer | `advisor` — Advisor |
| `deep-analysis` — Deep Analysis | `roadmap` — Roadmap |
| `index-health` — Knowledge Health | `opportunities` — Opportunities |
| `token-budget` — Token Budget | |
| `activity-heatmap` — Knowledge Activity | |
| `architecture` — Architecture | |

*(An earlier draft called `activity-heatmap` the worst case on the
grounds that it also had no content wired. That was wrong — see the
retraction in §1.1. It renders correctly and has a proper empty state.
The gating gap below is unaffected and independently verified.)*

**The gating gap is a shipping-quality defect, not just a design
problem.** The
intent — unfinished work stays behind the dev build — is correct and
already expressed in the `devOnly` mechanism; it simply was not applied
to 11 panels. It is independently fixable ahead of any redesign: set
`devOnly: true` on the 11, or delete them. R2 owns the
gate-or-delete call per panel.

### 1.2 Naming collisions

- Four `Knowledge *`: Status, Scope, Health, Activity.
- Three graph panels: Graph Scope, Graph Enrichment, Code Graph Explorer.
- **`file-tree` ("Knowledge Scope") and `graph-structure` ("Graph Scope")
  map to the identical `<FileExplorerDetail>` with identical props** in
  `useDashboardPanels.tsx` (the two `panelDetails` entries are
  character-for-character the same call). Two names, one detail view.
- The search flow is split across four independently draggable panels:
  `search` → `results` → `context-options` → `context-output`
  ("Search" → "Retrieved Context" → "Context Assembler" → "Prompt
  Buffer"). **All four are `visible: false` by default.**

---

## 2. Layout measurements

Method: JavaScript executed against the live page; panel geometry read
from `.react-grid-item` bounding rects; fill rate computed as
Σ(panel w×h) ÷ (grid width × canvas height).

### 2.1 At 1600×1000 — the design target

*(Rendering Eric's saved layout. Panel heights confirm it: Graph Scope
1120px = `26 × 20 + 25 × 24`; Graph Enrichment 1384px = `32 × 20 + 31 × 24`.)*

- Sidebar 280px; content column **1272px**; canvas **2,264px tall**
  (2.3 screens of scroll).
- Three top panels at **392px each**.
- **Fill rate: 59%.** 41% of the canvas is empty.
- Dead zones: **288px** vertical hole in column 1 (between `audit` and
  `atlas`); **156px** in column 3 (between `status` and the bottom row).
- Three collapsed 64px stubs sit *between* the two content clusters:
  Agent Operations (392×64), MCP Setup Snippet (392×64), Process Logs
  (**808×64** — a full-width strip that is only a title bar).
- Three different column rhythms stacked vertically: `3×392`, then
  `392 + 808`, then `2×600`.

### 2.2 At 2560×1000 — a normal developer monitor

- Panels are **still 392px**, occupying x=328…1552.
- Roughly **1000px of horizontal screen is unused.**
- **Root cause corrected 2026-09-04** (re-measured on a fresh load;
  R4's §1.2 arithmetic prompted the recheck). Fresh load at 2560×1000:
  container **2232px**, panels **368px** at x=328/720/1112. 368px is the
  12-column value for a **1200px** grid — `(1200 − 13×24)/12 = 74`,
  `4×74 + 3×24 = 368`.

  So the panels are narrow for the **same reason as §2.3**: the grid is
  still rendering at the hardcoded `useState(1200)` because the
  `ResizeObserver` correction does not land. **One defect explains both
  the 1280px clip and the 2560px under-use.**

  The `computeGridCols()` cap (`layout.ts:354`, `maxColWidth = 120`) is
  real but **latent** — it only bites once the width bug is fixed, at
  which point 2232px yields 16 columns of ~114px and 528px panels:
  better than 368px, still capped. Fix the width bug first; the cap is
  second in line.

  *Caveat:* the 2560px viewport was browser-emulated and scaled to fit
  the pane. The arithmetic is unambiguous but should be confirmed on a
  physical wide display.

### 2.3 At 1280×800 — a common laptop

- Content column 1000px, but the grid renders at **1200px**.
- **200px of the right column overflows and is unreachable**:
  `main.scrollWidth === main.clientWidth === 1000`, so there is no
  horizontal scrollbar, and `.prep-dashboard-grid` is `overflow-x-hidden`.
- **Persistence measured: 40 samples at 500ms intervals over 40 seconds,
  `overflowPx: 200` on every sample.** It does not self-correct. It
  corrected only after dispatching a synthetic `window.resize`.
- Root cause: `DashboardGrid.tsx:32` — `const [width, setWidth] =
  useState(1200)`. The grid renders at a hardcoded 1200px until a
  `ResizeObserver` callback lands and a layout pass re-commits; on a
  1280px viewport that correction did not occur unaided.

### 2.4 Layout engine mechanics

`toGridLayout()` (`layout.ts:271`) groups panels by a `` `${x}:${w}` ``
key and stacks **each group independently** with its own `nextY`
cursor. A short group leaves a hole beneath it that no panel from
another group can fill. This is the mechanical cause of §2.1's 288px
and 156px gaps and of the 59% fill rate — it is not a tuning problem.

---

## 3. Readability

### 3.1 Truncation

12 leaf text nodes clipped at 1600×1000. Worst case: **184px shown of
727px needed (25%)**. The Graph Scope queue lists document paths
truncated from the *right*, but the distinguishing token is at the end:

```
docs/Phase145_Pipeline-UI-Reliability/PROPOSAL_a…   ← renders
docs/Phase145_Pipeline-UI-Reliability/PROPOSAL_a…   ← renders identically
docs/Phase145_Pipeline-UI-Reliability/PROPOSAL_r…   ← renders identically
```

Meanwhile the low-information `Created: 12d ago` column gets a
guaranteed ≈90px of the 392px row.

### 3.2 ~~Panels contradicting each other on screen~~ — RETRACTED 2026-09-08; reframed as a labeling problem

**Retraction.** This section originally called the two panels below
"contradictory". Eric corrected it: they are **two different tools with
two different denominators, by design.** Confirmed against
`IndexStatusCard.tsx:224-246`:

- **Code / Docs** read `stats.build.chunks_code` / `chunks_docs` — the
  **manually-included scope** (the Knowledge Scope file-tree selection,
  with weights). A 2026-05 comment there says exactly this: after the
  user empties their scope, Code must read 0, and the code deliberately
  stopped falling back to the pipeline's count.
- **Graph** reads `traceStatus.counts.nodes` — the **pipeline's** trace
  graph (31.9k).
- **Graph Scope** reads `/trace/coverage` — the **pipeline's** file
  coverage (99.5%).

So `0 Code · 0 Docs` with nothing manually included is **correct**, and
`99.5% traced` beside it is also correct. Not a contradiction, not a
bug.

What was captured, for the record:

| Graph Scope | Knowledge Status |
|---|---|
| `2190/2201 files traced` · **99.5%** | `No project loaded` · `Stats stale` |
| `2190 traced & embedded` · `0 stale` | `0 Code · 0 Docs · 31.9k Graph · 0 Total` |

**What the real finding is.** The reviewer — reading the two panels
cold — could not tell that one reports the manual scope and the other
reports pipeline coverage. Nothing in either title or label states the
denominator, and `No project loaded` is an `index_dir` fallback string
(`IndexStatusCard.tsx:145`), not a state. **That is a labeling defect,
and it lands in the naming work D1 already owns** (four `Knowledge *`
panels; "Knowledge Status" vs "Knowledge Scope" vs "Graph Scope"). The
fix is names and captions that state the denominator — not a data or
polling change.

Downstream: `FINDING_status-no-idle-recovery.md` root-caused a *no idle
re-poll* mechanism on the premise that the display was wrong. The
mechanism may still be a robustness gap, but the premise is retracted
and the item is demoted from "defect" to "optional". The 2026-09-08
sidebar handoff's Q3 inherits the same premise.

### 3.3 Competing units in one panel

`Graph Scope` stacks two progress bars under one heading with no
distinguishing label:

- `2190/2201 files traced` → **99.5%**
- `0/7767 nodes enriched & embedded` → **0%**

Different units (files vs nodes), different denominators, adjacent bars.

---

## 4. Data visualization inventory

### 4.1 What exists

| Component | LOC | Panel id | Shipped by default? |
|---|---|---|---|
| `viz/ActivityHeatmap.tsx` | 277 | `activity-heatmap` | **No** — wired and working, but absent from `DEFAULT_LAYOUT` |
| `viz/IndexHealthPanel.tsx` | 269 | `index-health` | **No** — not in `DEFAULT_LAYOUT` |
| `viz/TokenBudgetPanel.tsx` | 104 | `token-budget` | **No** — `visible: false` |
| `architecture/ArchitectureDiagramDetail.tsx` | — | `architecture` | **No** — not in `DEFAULT_LAYOUT` |
| `trace/TraceGraph.tsx` | — | `trace` | **No** — `visible: false` |

**Every visualization component in the product is invisible on first
run.** The architecture diagram runs a real graph-layout stack
(`@xyflow/react` + `elkjs`).

### 4.2 The Tremor situation

`@tremor/react` is a **charting** library. It is imported 24 times
across `packages/ui/src`. Every single import pulls layout/typography
primitives — `Card`, `Flex`, `Text`, `Badge`, `Title`, `TextInput`,
`Select`, `SelectItem`, `Switch`, `Divider`, `Table`, `TableBody`.
**Zero chart components are imported anywhere.**

Consequence: two overlapping primitive systems (Tremor's + the
project's own `primitives/`, 19 components) coexist, and the dependency's
actual purpose is unused. This is a live decision for R5 — adopt Tremor's
charts, or drop Tremor and consolidate primitives.

### 4.3 Backend data with no frontend consumer

Endpoints that exist and are never fetched by `packages/ui/src` or
`src/prep/dashboard/src`:

| Endpoint | What it holds |
|---|---|
| `GET /projects/{id}/pipeline/history` | Run-over-run pipeline history |
| `GET /projects/{id}/pipeline/runs/{run_id}` | A single run's detail |
| `GET /projects/{id}/pipeline/runs/{run_id}/stages/{stage_id}/manifest` | Per-stage manifests |
| `GET /projects/{id}/observations/stats` | Observation store growth |

Fetched, but only for non-visual purposes (single consumer each):
`/compute/endpoint-probe/history`, `/pipeline/last-rebuild-duration`,
`/projects/{id}/token-usage`, `/projects/{id}/activity`,
`/agents/researcher/history`, `/pipeline/budget`, `/concepts/stats`.

---

## 5. Sidebar & queue inventory

| Component | LOC | Notes |
|---|---|---|
| `navigation/SidebarPipelineQueue.tsx` | 472 | Polls `/system/pipeline-queue`; pause/resume/cancel/priority writes |
| `navigation/SidebarAIGateway.tsx` | 344 | Model slot status; opens `llm-status` details overlay |
| `navigation/ProjectList.tsx` | 303 | Project rows, star/priority/active toggles, archive/delete |
| `navigation/Sidebar.tsx` | 142 | Shell; drag-resize 240–480px, persisted to `localStorage` |
| `navigation/ProjectTabs.tsx` | 78 | **Only consumer is `PinnedTextFilesPanel` + stories** |
| `navigation/AppShell.tsx` | 48 | Has a `tabs` prop — **never passed by `App.tsx`** |
| `team/SyncStatusCard.tsx` | 108 | Rendered above the grid, outside the panel system |
| `team/TeamSyncIndicator.tsx` | 104 | Rendered in `ModularDashboard`'s `headerRight` |

The sidebar is a fixed 280px (default) and carries four stacked
concerns — project list, pipeline queue, AI gateway, panel picker —
with no hierarchy between them. `PanelPicker` is injected into
`ProjectList` via an `extraActions` prop.

---

## 6. Code size

| File | Lines |
|---|---|
| `src/prep/dashboard/src/hooks/useDashboardPanels.tsx` | 1,607 |
| `src/prep/dashboard/src/App.tsx` | 1,352 |
| `hooks/useTraceSystem.ts` | 973 |
| `hooks/useEnrichment.ts` | 959 |
| `hooks/useProjectManager.ts` | 715 |
| All dashboard hooks (24 files) | 7,908 |
| Frontend total (`packages/ui/src` + `dashboard/src`) | **77,107** |

`App.tsx` composes **20 hooks** and uses ref-forwarding placeholders
(`watchHookPlaceholder`, `fetchFileTreeRef`, `includedPathsRef`) to
break circular dependencies between them. Its comments cite Phases 29,
43, 49, 52, 57, 59, 63, 70, 71, 74, 96F, 114, 117 and 145 — the file
reads as an archaeological record rather than a design.

---

## 7. Dead or vestigial code found

- `getPanelsByCategory()` — exported, never called.
- `AppShell.tabs` — prop defined, never passed.
- `PanelDefinition.category` — set on 29 panels, never read for UI.
- `agent-scope`, `watch` — `DEFAULT_LAYOUT` entries with no registry def.
- 4 registry panels with no content: `activity-heatmap`, `advisor`,
  `goalposts`, `roadmap`.
- `@tremor/react` charts — dependency shipped, charts never used.

---

## 8. What was NOT measured

Gaps an agent should not assume are covered. If your brief depends on
one of these, measure it and say so.

- **Any viewport below 1280px.** No tablet/narrow behaviour was tested.
- **Light mode.** All observation was in dark mode.
- **The settings overlay's live behaviour.** Read from source only
  (12 pages across Project / Global / Developer groups).
- **Performance.** No render profiling, no measurement of the polling
  load from ~20 concurrent hooks.
- **Accessibility.** No keyboard-navigation, focus-order, screen-reader
  or contrast audit was performed at all.
- **A second project.** All live measurement used one large project
  (2,191 files). Empty-state and small-project behaviour is unverified.
- **First-run / onboarding.** The measured session had existing state;
  the true cold-start experience was not observed.
- **Tauri desktop shell.** Measured in a browser only.
