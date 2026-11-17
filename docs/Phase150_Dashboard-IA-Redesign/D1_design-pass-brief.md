# D1 — Design Pass: Standard & Compact

> **Superseded in part (noted 2026-11-17).** The panel grid was designed as
> a single committed spec, [`D1b_SPEC_panel-grid.md`](D1b_SPEC_panel-grid.md),
> on 2026-11-06; the competing-options mandate below no longer applies to
> the grid (README decision log). `D1_DESIGN_standard-and-compact.md` was
> never written. What remains of this brief — Compact, chrome, sidebar —
> lives in S2/S3/S4. **Do not redesign the grid from this brief.**

**Needs:** all six findings docs (`R1_FINDINGS_*` … `R6_FINDINGS_*`) plus
the evidence pack. Repo access. **Do not start until R1–R6 are done.**
**Output:** `D1_DESIGN_standard-and-compact.md` in this directory, plus
visual assets under `assets/`.
**Read first:** [`README.md`](README.md) — especially the decision log
and what remains open — then
[`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) and
[`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md),
then all six findings docs.

> **Decided 2026-09-04 — do not re-open.** Free-form drag-and-drop
> arrangement and per-user layout persistence are **removed**. Compact is
> **a small window shape for the desktop app** carrying a reduced
> information set. See the README decision log.

---

## 1. Mandate

**Turn the research into 2–3 genuinely competing designs for the
Standard dashboard, and one design for Compact, such that Eric can make
a single informed decision and then stop deciding.**

## 2. The hard constraint on this brief

**You must not return a single recommendation.** The purpose of Phase
150's research was to open the option space, not to close it early. If
you return one design with two strawmen beside it, the phase has failed
and the decision will be re-litigated later at greater cost.

A real option set means: each option is one a reasonable person could
choose; each makes a different trade-off; each is described well enough
to build; and each has an honest account of what it costs and what it
gives up. You may — and should — state a preference at the end, with
reasoning. State it *after* presenting the options fairly.

## 3. What you are designing

### 3.1 Standard — the explore surface

The full dashboard. Answers "what does SourcePrep know about my code,
and is any of it wrong?" Used deliberately, at a desk, on a large
display.

**Baseline to beat.** `00b` documents the best layout a expert user
could hand-build. Its structure — a four-panel monitoring band, two
starved knowledge panels below the fold, four collapsed utility stubs
between them — is the bar. **Every option must seat that content better
than `00b` does, and must say how.** An option that cannot beat a
hand-tuned layout from 2026-08-01 is not worth building.

Must account for, at minimum:
- The surviving panel set from **R2**'s disposition table (a count, not
  "some panels").
- The task ranking from **R3**. If R3 says search is a top-three task,
  a design that leaves search hidden must justify itself explicitly.
- The layout mechanism chosen from **R4**'s options, including whether
  free-form arrangement survives.
- The visualizations promoted from **R5**, including the hero-viz
  argument.
- The sidebar and queue decisions from **R6**.
- The competitive patterns from **R1** — cite them where they informed a
  choice, and note where you deliberately diverged.

### 3.2 Compact — the small-window monitor surface

**A small window shape for the desktop app**, carrying a deliberately
reduced information set. Not a breakpoint of Standard; a shape someone
deliberately puts the app into and leaves running beside their editor.

The working definition is "is it fresh, is it running, is anything
broken" — **but R3 was asked to test that.** If R3 amended or rejected
it, design to R3's answer and note the change prominently.

Constraints:
- **One screen. No scrolling.** Defining constraint; if it cannot be
  met, say so and explain what forced it.
- Specify the **actual window dimensions** you are designing for, and
  justify them. R3 was asked for a ranked item list that fits a small
  window; use it.
- Legible at a glance, correct in both themes, never colour-alone.
- Consider whether the cross-project pipeline queue belongs here — R6
  was asked to argue it both ways. "What is the daemon doing right now,
  across all my projects" may be Compact's best reason to exist.

### 3.3 The VS Code panel — probe, do not design

Eric flagged a VS Code panel (~320px) as **interesting, not decided.**
Your job is to report, in no more than a page:

- Does Compact's information design survive at ~320px, or does it need a
  third design?
- What would it cost — does `packages/ui` already support it (the VS
  Code extension consumes that package today), and what breaks?
- Is it the same product in a smaller box, or a different product?

Do not produce a VS Code design. Produce the answer to "should we?".

## 4. Required content

### 4.1 The option set (Standard)

For each of the 2–3 options:

| Section | Content |
|---|---|
| Name & one-line thesis | "Fixed three-route IA" / "Opinionated default with an escape hatch" / etc. |
| Wireframes | At minimum 1600px and 1280px. Low fidelity is fine; structure is the point, not styling. |
| Surface map | Every surviving panel → which surface/route/position it lands on. No panel unaccounted for. |
| What it fixes | Map each evidence-pack defect to how this option resolves it — 59% fill, 392px cap, 200px clip, truncation, scope-vs-coverage labeling (evidence §3.2, revised), naming. |
| What it costs | Engineering effort, migration risk, what users lose. |
| What it forecloses | The option you can no longer take later. |
| Open risk | The thing most likely to be wrong. |

**What the options must differ on.** Arrangement and persistence are
decided, so options must not differ on those. They should differ on
**information architecture** — the genuinely open question. For example:
one route with dense bands vs. explicit Monitor/Explore/Configure
routes vs. a progressive single surface that reveals depth on demand.
Pick the axes that R2 and R3's findings actually put in tension.

Each option must state where it lands on: how many surfaces exist, how
navigation between them works, whether search is prominent (see R3's
verdict), and where the four `00b` Band B utilities go.

### 4.2 Compact design

One design, presented in full:
- Wireframe at its intended size, plus a ~320px variant sketch.
- The exact information set, item by item, with the endpoint feeding
  each and the R3 task it serves.
- What was considered and cut, and why. The cut list is as important as
  the keep list for a reduced-information surface.
- How it relates to Standard: separate route, toggle, or window mode —
  and how the component tree is shared, per R4's §4.2 options.

### 4.3 Cross-cutting decisions

Resolve these once, applying to all options:

- **What replaces arrangement for power users.** R1 was asked for the
  substitution list — saved views, pinning, filters, per-route defaults.
  Removing a capability without a substitute is a regression; name the
  substitute or argue explicitly that none is needed.

- **Naming.** A concrete rename table for the surviving panels. The four
  `Knowledge *` and three graph panels must be resolved. Name things
  after the question they answer.
- **Density.** Whether a density axis ships, per R4.
- **Progressive disclosure.** One consistent rule for summary → detail.
  Today only 7 of 29 panels have a details view; whatever survives
  should be consistent.
- **Empty and cold states.** Evidence §8 flags these were never
  observed. Design them anyway, and flag them as unvalidated.
- **The chrome layer.** Per R6 §4.4 — banners, sync indicators, the
  floating settings button.

### 4.4 Migration and sequencing

- What happens to a user's persisted `version: 21` layout, given
  persistence is being removed. Note the one layout worth preserving is
  already archived at `assets/eric-saved-layout-2026-08-01.json`; the
  question is whether any *user's* arrangement is honoured, migrated to
  the nearest new surface, or discarded with notice.
- A staged path from today to the design: what ships first, what can
  ship independently, what must land together. R4 was asked to flag the
  three root-cause fixes as independently shippable — sequence them
  first if that holds.
- What `tools/playwright_smoke.py` and the Phase 118 smoke harness need
  in order to cover the new surfaces. A layout redesign with no
  regression coverage will rot exactly the way this one did.

### 4.5 The decision Eric has to make

Close with a short section — one page at most — stating the fork
plainly: the options, the single most important difference between
them, and what you would choose and why. This is the section Eric will
read first. Write it last.

## 5. Deliverable

`D1_DESIGN_standard-and-compact.md` with the sections above, plus
wireframes and any diagrams in
`docs/Phase150_Dashboard-IA-Redesign/assets/`.

Wireframes may be SVG, PNG, or ASCII — legibility matters more than
fidelity. Whatever the format, they must be readable inside the markdown
document without external tooling.

## 6. Out of scope

- Implementation. No production code. Throwaway prototypes are fine if
  they de-risk a claim, and should live in a scratch directory, not in
  `packages/ui`.
- Visual design: colour, type choice, iconography, brand. Structure and
  information hierarchy only. Where a visual decision is unavoidable,
  use the existing tokens and note it.
- Re-doing R1–R6's research. If a findings doc is missing something you
  need, say so explicitly in your output rather than filling the gap
  silently — the gap is itself useful information.

## 7. Quality bar

Three tests:

1. **The surface map is complete.** Every panel in R2's surviving set
   appears in every option's map. Nothing is "TBD".
2. **Every evidence-pack defect is addressed by name** in every option
   — including "this option does not fix X, because Y".
3. **A reader who disagrees with your preference can still build their
   preferred option** from what you wrote. If the non-preferred options
   are too thin to implement, they were strawmen.

## 8. Handling disagreement between briefs

R1–R6 run independently and may contradict each other — R2's proposed
taxonomy and R3's task model are the likeliest collision, and R5's
visualization proposals may assume placements R6 rules out.

Do not average them. **Name the disagreement, state which side you
followed and why, and record it in the README's decision log.** An
unresolved contradiction that is clearly flagged is a better outcome
than a synthesis that quietly buries one side.
