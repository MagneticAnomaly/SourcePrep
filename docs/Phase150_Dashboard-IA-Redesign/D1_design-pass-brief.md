# D1 — Design Pass: Standard & Compact

**Needs:** all six findings docs (`R1_FINDINGS_*` … `R6_FINDINGS_*`) plus
the evidence pack. Repo access. **Do not start until R1–R6 are done.**
**Output:** `D1_DESIGN_standard-and-compact.md` in this directory, plus
visual assets under `assets/`.
**Read first:** [`README.md`](README.md) — especially the decision log
and the open questions for Eric — then
[`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md), then all six
findings docs.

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

### 3.2 Compact — the monitor surface

A deliberately reduced information set. The working definition is "is it
fresh, is it running, is anything broken" — **but R3 was asked to test
that definition.** If R3 amended or rejected it, design to R3's answer
and note the change prominently.

Constraints:
- **One screen. No scrolling.** This is the defining constraint; if it
  cannot be met, say so and explain what forced it.
- It must be legible at a glance, in both themes, without relying on
  colour alone.
- It should survive being ported to ~320px (a VS Code webview) without a
  redesign, even though we are not building that now.

## 4. Required content

### 4.1 The option set (Standard)

For each of the 2–3 options:

| Section | Content |
|---|---|
| Name & one-line thesis | "Fixed three-route IA" / "Opinionated default with an escape hatch" / etc. |
| Wireframes | At minimum 1600px and 1280px. Low fidelity is fine; structure is the point, not styling. |
| Surface map | Every surviving panel → which surface/route/position it lands on. No panel unaccounted for. |
| What it fixes | Map each evidence-pack defect to how this option resolves it — 59% fill, 392px cap, 200px clip, truncation, contradictions, naming. |
| What it costs | Engineering effort, migration risk, what users lose. |
| What it forecloses | The option you can no longer take later. |
| Open risk | The thing most likely to be wrong. |

At least one option should represent **each side of the arrangeable-
canvas fork** in the README's open questions. If R1's evidence strongly
favours one side, still design the other — Eric decides.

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

- What happens to a user's persisted `version: 21` layout.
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
