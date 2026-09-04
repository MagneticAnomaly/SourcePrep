# Phase 150 — The Hand-Tuned Layout

**Captured:** 2026-09-04 from `~/.local/share/sourceprep/ui_config.json`
(`module_layout`) and browser `localStorage['prep_dashboard_layout']`.
Both stores agree byte-for-byte on `savedAt: 1785587611678` →
**2026-08-01T08:33:31**.

**Archived at:** [`assets/eric-saved-layout-2026-08-01.json`](assets/eric-saved-layout-2026-08-01.json)

**Why this document exists.** Eric described this as "the closest to the
most correct layout I could create". It is the only artifact in the
project produced by someone optimising the dashboard by hand, with full
knowledge of every panel, over an extended period. It is therefore
**primary design evidence, not configuration.** Treat it as a
constraint on the redesign: any proposed layout that cannot explain why
it diverges from this one is probably wrong.

It also had to be rescued. Layout persists only to `localStorage` plus
the `module_layout` key of `ui_config.json` — a browser cache clear on a
machine whose daemon state was reset would have destroyed it.

---

## 1. What was changed, relative to the shipped default

Exactly **four** edits. Everything else in the file is `DEFAULT_LAYOUT`
verbatim (y-positions shift only as a consequence of the height
changes).

| Panel | id | Change | Δ |
|---|---|---|---|
| Graph Scope | `graph-structure` | height 15 → **26** | **+73%** |
| Knowledge Status | `status` | height 8 → **11** | **+37%** |
| Graph Enrichment | `trace-pipeline` | height 30 → **32** | +7% |
| Codebase Audit | `audit` | expanded → **collapsed** | — |

**No panel's visibility was changed.** The same 10 are visible and the
same 11 hidden as ship. No hidden panel was ever enabled; no visible
panel was ever turned off.

---

## 2. The resulting arrangement

Six panels expanded, four collapsed to 64px stubs, in three bands:

```
 x=0 (w4)            x=4 (w4)             x=8 (w4)
┌───────────────────┬────────────────────┬───────────────────┐
│ Graph Scope       │ Graph Enrichment   │ Knowledge Scope   │  ← BAND A
│ h=26  (+73%)      │ h=32  (+7%)        │ h=22              │
│                   │                    ├───────────────────┤
│                   │                    │ Knowledge Status  │
│                   │                    │ h=11  (+37%)      │
├───────────────────┤                    └───────────────────┘
│ ▸ Agent Operations│                                           ← BAND B
│ ▸ Codebase Audit  │ ▸ MCP Setup Snippet                         (collapsed
└───────────────────┤ ▸ Process Logs (w8)                          stubs)
                    └────────────────────────────────────────┘
┌─────────────────────────────┬──────────────────────────────┐
│ Codebase Atlas   (w6, h=16) │ Concepts        (w6, h=16)   │  ← BAND C
└─────────────────────────────┴──────────────────────────────┘
```

**Band A — monitoring.** Four panels. Every one of Eric's three
enlargements landed here. This is where the attention went.

**Band B — collapsed utilities.** Four panels reduced to title bars.
Note `audit` was moved *into* this band by collapsing it — it is the
only panel demoted from A/C.

**Band C — knowledge.** Two panels, wider (w6) and equal-sized.

---

## 3. Reading the evidence

### 3.1 The monitor/explore split was discovered by hand

All four edits point one direction: **grow the monitoring band, get
explore content out of it.** Graph Scope +73%, Knowledge Status +37%,
Graph Enrichment +7% — the three panels that answer "what is the
pipeline doing and how much is covered". The single demotion was
Codebase Audit, an explore-class panel occupying monitoring real estate.

Phase 150's monitor-vs-explore hypothesis was formed independently from
the live audit. This layout arrived at the same partition by hand,
months earlier. That is convergent evidence and should raise confidence
in the split considerably.

### 3.2 Band C is the explore surface, and it is starved

Codebase Atlas and Concepts get 16 rows each at the very bottom of a
2.3-screen scroll — below the fold, at roughly half the height of the
monitoring panels above them. If the task model (R3) finds that
understanding the codebase is a primary job, this layout does not
serve it, and the reason is structural: **there was no room left.**

### 3.3 Why nothing was ever enabled — settled

An earlier draft of this document framed the never-enabled panels as an
open question with two readings (the default set is endorsed vs. the
picker is undiscoverable). **Both were wrong.** Eric's answer,
2026-09-04:

> *"hidden panels are things I didn't ask for, half built ideas and
> partial plans eventually rolled into other plans, none are prepared
> for users and are behind the dev build."*

So the correct reading is a third one: **the hidden panels were never
candidates.** They are accumulated unfinished work — speculative
features and superseded partial plans — not a considered product set
that was evaluated and declined. Their absence from the hand-tuned
layout carries **no signal about user need**, in either direction.

Two consequences that matter downstream:

1. **Do not mine the hidden panels for product intent.** They are
   development residue. R2's disposition work should treat them as
   candidates for deletion by default, and require a positive argument
   to keep any of them — not the reverse.
2. **The search question survives, but reframed.** It is *not* "was
   dashboard search evaluated and rejected?" — it was never built to a
   shippable state, so it was never evaluated. The live question is
   forward-looking: **should the redesigned dashboard have search at
   all, built properly this time — or is search the MCP surface's job,
   with the dashboard existing to monitor the thing that feeds the
   agent?** That is a real fork and R3 still owns it. See `R3` §4.5.

See also `00_EVIDENCE_baseline.md` §1.3: the "behind the dev build" half
of the statement holds for only 8 of the 19; the other 11 — including
all four search panels and the empty `activity-heatmap` — are offered
to ordinary users today.

### 3.4 The hand-tuned layout does not escape the engine's defects

This is the finding that most changes the phase's framing.

**The live measurements in [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md)
§2 were taken against *this* layout, not the shipped default.** The
panel heights measured on screen confirm it: Graph Scope rendered at
1120px = `26 × 20 + 25 × 24`, Graph Enrichment at 1384px =
`32 × 20 + 31 × 24`.

Therefore:

- The **59% canvas fill** is the fill rate of the best layout a expert
  user could hand-build.
- The **288px hole** in column 1 is present in it — caused by the x=0/w4
  group ending at row 30 while the x=0/w6 group starts at row 36. Group
  stacking (`toGridLayout`, evidence §2.4) cannot backfill it, and no
  amount of dragging can fix it, because the two panels are in
  different `(x,w)` groups by construction.
- The **392px column width** and the **200px clip at 1280×800** are
  engine properties and are unaffected by arrangement.

**Conclusion: manual arrangement is not a workaround for these defects.
The user was given a tool to fix the layout, spent effort using it, and
the defects survived.** That is the strongest available argument for
removing free-form arrangement rather than improving it — it was tested
in the field by the most motivated possible user and did not deliver.

### 3.5 What the enlargements imply about content

Three panels needed more vertical room than shipped. Ask why, per panel:

- **Graph Scope +73%** — it contains a Queue list of pending files. Lists
  want height. The default gave it 15 rows; it needed 26. A design that
  puts an unbounded list in a fixed-height box will always be wrong.
- **Knowledge Status +37%** — a stats block, not a list. Needing 37%
  more suggests the default clipped its content, i.e. the panel's
  natural height and its allotted height disagreed. Note `AutoHeightPanel`
  exists in `packages/ui/src/components/layout/` — check why it did not
  apply here.
- **Graph Enrichment +7%** — nearly right at 30. It renders 15 stage
  rows in three groups; its natural height is essentially fixed and
  computable.

The generalisation for R4/D1: **panel height should be derived from
content type — fixed for stage lists and stat blocks, flexible with
internal scroll for unbounded lists — not set by the user with a drag
handle.**

---

## 4. Direct implications for the briefs

| Brief | Implication |
|---|---|
| **R2** | The 10 visible panels are the empirically-used set. Per §3.3 the other 19 are unfinished work: **default to delete, require a positive argument to keep.** Also own the gate-or-delete call on the 11 ungated panels in `00_EVIDENCE` §1.3. |
| **R3** | §3.3 is settled — hidden panels are unfinished work, not a product signal. Your remaining question is forward-looking: should the redesign have dashboard search at all? |
| **R4** | §3.4 is your strongest evidence: arrangement was tested and failed. Also §3.5 — derive height from content type; investigate why `AutoHeightPanel` did not cover Knowledge Status. |
| **R5** | Band C (Atlas + Concepts) is the natural home for richer visualization, and it is currently starved and below the fold. |
| **R6** | Band B — four collapsed stubs — is a candidate for relocation into chrome or the sidebar rather than the grid. |
| **D1** | Use this as a baseline to argue against. Any option that does not seat Bands A and C better than this does is not an improvement. |

---

## 5. Provenance and caveats

- Single user, single machine, single project. This is one expert's
  arrangement, not a sample.
- Last modified 2026-08-01; the product has changed since (Phases
  145–149). Some panels may have been better or worse then.
- Positions in the file are *stored* positions. Rendered positions are
  offset by `DashboardGrid`'s `colOffset` centring, so read the JSON as
  relative order, not absolute pixels.
