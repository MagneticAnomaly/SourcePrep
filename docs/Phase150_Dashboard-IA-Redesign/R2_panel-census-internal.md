# R2 — Panel Census & Internal Audit

**Needs:** repo access (`packages/ui/src`, `src/prep/dashboard/src`,
`src/prep/api`). Daemon optional but useful.
**Output:** `R2_FINDINGS_panel-disposition.md` in this directory.
**Runs in parallel with:** R1, R3–R6.
**Read first:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md),
especially §1 (the census table) and §7 (dead code), plus
[`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md).

> **Decided 2026-09-04 — do not re-open.** Free-form drag-and-drop
> arrangement and per-user layout persistence are **removed**. Compact is
> **a small window shape for the desktop app** carrying a reduced
> information set. See the README decision log.

---

## 1. Research question

**For each of the 29 registered panels: what does it uniquely show,
where does that data come from, who else shows the same thing, and
should it live, merge, or die?**

## 2. Why it matters

Every later decision depends on knowing what actually exists. `D1`
cannot design a surface hierarchy without an authoritative list of what
must be placed. The evidence pack establishes *that* there are 29
panels and which are wired; it does not establish **what each one is
for or whether it duplicates another.**

The suspicion driving this brief: a large fraction of the 29 are
different renderings of the same three or four underlying datasets.
`Knowledge Status` / `Knowledge Health` / `Graph Scope` may all be
reading overlapping pipeline state. If so, the consolidation is much
more aggressive than "merge a few panels" — it is "there are really
about six things here."

## 3. What is already known

From the evidence pack — do not re-derive:

- The full 29-row census with `devOnly` / layout / visible / collapsed /
  content / details flags (§1).
- 4 panels render nothing; `activity-heatmap` is user-toggleable and empty.
- 2 dangling `DEFAULT_LAYOUT` ids (`agent-scope`, `watch`).
- 5 panels marked "Sunset" in source, still registered; their stated
  merge target (`opportunities`) is itself `devOnly` and unshipped.
- `file-tree` and `graph-structure` share an identical detail view.
- Category distribution is 17/4/4/4 — degenerate.
- `getPanelsByCategory()` and `AppShell.tabs` are dead.

## 4. Lines of inquiry

### 4.1 Build the disposition table

The core deliverable. One row per panel, columns:

| Column | Meaning |
|---|---|
| `id` / `title` | From the registry |
| Component | The React component rendered in `panelContent` |
| LOC | Component size |
| Hook | Which `use*System` hook feeds it |
| Endpoints | Every API path it causes to be fetched |
| Poll interval | If it polls, how often, and whether gated on visibility |
| Unique data | What it shows that **no other panel shows** |
| Overlaps with | Other panel ids showing the same data |
| Answers which question | One sentence, in user language |
| Verdict | `keep` / `merge into X` / `kill` / `defer` |
| Confidence | High/medium/low, plus what would raise it |

Trace endpoints properly: start from `useDashboardPanels.tsx`, follow
the `p.*` props back to `App.tsx`, then into the owning hook in
`src/prep/dashboard/src/hooks/`. Several panels fetch through
`useApiClient()`; some fetch with bare `fetch()` inline (see the
`agent-ops` details entry) — catch both.

### 4.2 Duplicate-fetch audit

Identify cases where two or more panels fetch the same endpoint
independently. `App.tsx` composes 20 hooks, most of which poll. Quantify:

- How many distinct endpoints are polled on an idle dashboard?
- What is the aggregate request rate at steady state?
- Which polls are gated on panel visibility (there is precedent —
  `tracePipelinePanelVisible` in `App.tsx`) and which are not?

This is both a performance finding and an IA finding: two panels polling
the same endpoint is strong evidence they are the same panel.

### 4.3 The contradiction in evidence §3.2

`Graph Scope` reported 99.5% traced while the adjacent `Knowledge
Status` reported "No project loaded / 0 Total". Determine the cause:

- Do they read different endpoints, or the same endpoint differently?
- Is `Knowledge Status` gated on a hydration state the other ignores?
- Is `0 Total` a real value or an initialisation artifact?

Classify it: **stale-state bug**, **different-source-of-truth bug**, or
**correct-but-confusingly-labelled**. The fix differs radically. If it is
a live bug, write it up as `FINDING_*.md` in this directory following the
Phase 145 convention, separately from your findings doc.

### 4.4 The Phase 65 merge, finished or not

Phase 65 comments claim `spaghetti`, `health_scanner`, `advisor` and
`goalposts` merged into `opportunities`. Verify:

- Does `opportunities` actually subsume their functionality?
- What, concretely, would be lost by deleting the four?
- Why is `opportunities` still `devOnly` and out of the default layout?

### 4.5 Settings-vs-panel duplication

Three surfaces configure scope: Settings → "Sources & Scope" (include/
exclude patterns, 505 LOC), the `file-tree` panel (tree + per-path
weights), and `graph-structure`'s "Patterns (501)" tab. Map exactly what
each can do that the others cannot. Do the same for reset/destroy, which
appears in Settings → Danger Zone, Settings → Selective Reset, and the
`build` panel.

### 4.6 Weight by observed use

`00b` records the only real usage evidence we have: the author's
hand-tuned layout kept exactly 10 panels visible (6 expanded, 4
collapsed) and never enabled any of the other 19. Weight the 10
accordingly in your disposition — but **read `00b` §3.3 before treating
the other 19 as unwanted.** The never-enabled set includes the whole
search flow, and R3 is separately determining whether that reflects a
real judgement or an undiscoverable picker. Where your verdict for a
panel depends on that answer, say so and give both branches.

The six panels Eric kept expanded — Graph Scope, Graph Enrichment,
Knowledge Scope, Knowledge Status, Codebase Atlas, Concepts — are the
strongest `keep` candidates in the product. If your analysis says one of
them should be merged or killed, that is an interesting result; make the
argument explicitly rather than letting it pass silently.

### 4.7 Category taxonomy

The existing four categories are 17/4/4/4. Propose a taxonomy that
actually partitions the surviving panels — but derive it from the data,
not from the existing labels. Note that R3 is independently deriving a
task model; if your taxonomy and R3's task list disagree, that
disagreement is itself a finding for `D1`.

## 5. Deliverable

`R2_FINDINGS_panel-disposition.md`:

1. **Disposition table** (§4.1) — the authoritative artifact.
2. **Consolidation proposal** — the surviving set with the merge map,
   and a headline count ("29 → N").
3. **Duplicate-fetch report** (§4.2) with the idle request rate.
4. **Kill list** — panels to delete, with what is lost and what code
   goes with them.
5. **Bug list** — anything found that is broken today, separated from
   design opinions. File genuine defects as `FINDING_*.md`.
6. **Taxonomy proposal** (§4.7), flagged as provisional pending R3.

Observation and recommendation in separate sections.

## 6. Out of scope

- Designing the new layout. Produce the inventory and the merge map;
  `D1` places them.
- Refactoring `App.tsx` or the hook architecture. Note the problems;
  do not solve them here.
- Backend changes.
- **Do not delete anything.** This brief is read-only on the working tree.

## 7. Quality bar

`D1` should be able to open your table and answer "what are the twelve
things this product shows?" without opening another file. Every `kill`
verdict must name what is lost. Every `merge` must name the target and
what survives from each side.
