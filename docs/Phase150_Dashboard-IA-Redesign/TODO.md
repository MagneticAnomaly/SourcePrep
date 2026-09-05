# Phase 150 — TODO

Execution tracker. Scope and spec live in [`README.md`](README.md).

**Status key:** `[ ]` incomplete · `[p]` in-progress · `[x]` complete

---

## Done (2026-09-04)

- [x] Live audit of the running dashboard at 1280×800 / 1600×1000 /
      2560×1000 → [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md)
- [x] Rescue and analyse the hand-tuned layout (it existed only in
      `localStorage` + `ui_config.json`) →
      [`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md),
      archived at `assets/eric-saved-layout-2026-08-01.json`
- [x] Write seven handoff briefs (R1–R6, D1)
- [x] Three product decisions recorded (arrangement removed, persistence
      removed, Compact = small desktop-app window)
- [x] R1–R6 executed in parallel
- [x] Review all six findings docs; spot-check citations against source
- [x] Retract two baseline errors (see README → Research review)

---

## Blocking — Eric only

- [ ] **Confirm or reject R3's Compact amendment.** R3 adds *"is my agent
      connected and getting good context?"* as a first-class monitor
      question and reframes *"is anything broken"* from ambient to
      incident-alert. Recommendation: **accept**. This supersedes the
      working definition in the README decision log and is the only
      thing gating what `D1` designs toward.
      → `R3_FINDINGS_task-model.md` §4

---

## Shippable now — independent of the redesign

Neither waits on any design decision. Both remove live user-facing
problems and survive whatever `D1` chooses.

- [ ] **Fix the grid's initial width.**
      `packages/ui/src/components/layout/DashboardGrid.tsx:34` —
      `useState(1200)` → measure before paint (`useLayoutEffect` +
      `getBoundingClientRect`, `ResizeObserver` for subsequent changes).
      Plus line 93: `overflow-x-hidden` → `overflow-x-auto` as a
      backstop so any future width miscalculation is scrollable rather
      than silently eaten.
      **Highest-leverage change in the phase** — one defect causes both
      the 200px unreachable clip at 1280×800 and the 2560px under-use.
      → `R4_FINDINGS_layout-options.md` §1.1 + its Content review
- [ ] **Gate the 11 ungated panels.** Set `devOnly: true` on
      `usage-guide`, `search`, `context-options`, `results`,
      `context-output`, `trace`, `deep-analysis`, `index-health`,
      `token-budget`, `activity-heatmap`, `architecture` in
      `packages/ui/src/config/panelRegistry.ts`. Gating is reversible
      and needs no further analysis; *deletion* waits on R2's per-panel
      calls. → `00_EVIDENCE_baseline.md` §1.3
- [ ] **Fix `FINDING_status-no-idle-recovery.md`** — Knowledge Status has
      no idle re-poll, so a failed hydration leaves it showing zeros
      next to a healthy panel. Root-caused, not fixed.

---

## Reworks before D1

Both are narrow and both block `D1`'s surface map. Can run in parallel.

- [ ] **R2 — where does the Queue list land?** Its `graph-structure`
      kill splits summary → `trace-pipeline`, detail → `file-tree`. That
      collides with `00b`: Graph Scope is the panel Eric enlarged most
      (+73%), because it holds an unbounded list. State where the Queue
      list lands, at what height, and why that serves the need the
      manual resize was compensating for. If it does not fit, the panel
      survives.
- [ ] **R3 — the forward-looking search verdict.** Not "was it
      rejected" (invalid premise, retracted) but *"should the redesign
      have dashboard search at all, or is that the MCP surface's job?"*
      Decides whether `D1` reserves prime space for it.

---

## Then

- [ ] **Run D1** — the design pass. Must return 2–3 *competing* options
      for Standard plus one Compact design, and must beat `00b` as a
      baseline. → [`D1_design-pass-brief.md`](D1_design-pass-brief.md)

---

## Deferred — not blocking

- [ ] **R4: discriminate B vs E** (named-area CSS Grid vs bespoke).
      R4 calls them "the same product differing only in
      implementation" — a build-phase choice, not an IA input.
- [ ] **Raise/remove the `maxColWidth` cap** (`layout.ts:354`). Real but
      **latent** — it only bites after the width fix lands, at which
      point 2232px yields 16 columns of ~114px and 528px panels. Second
      in line, not first.
- [ ] **Panel deletion** (as opposed to gating) — needs R2's per-panel
      gate-or-delete calls.
- [ ] **Drop Tremor** — 24 imports → `primitives/` equivalents,
      estimated 2–4h mechanical. Independent of charts.
      → `R5_FINDINGS_dataviz-plan.md` §8.1
- [ ] **Deduplicate the `/pipeline/status` poll** —
      `useOpportunitiesSystem` polls it every 30s for one field, for a
      `devOnly` panel nobody sees. → `R2_FINDINGS` §3.2
- [ ] **Phase 118 smoke coverage** for whatever `D1` lands. A layout
      redesign with no regression coverage will rot the way this one did.

---

## Research still open

### Gaps the phase never closed

Carried from [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) §8.
None of these were measured; do not assume they are covered.

- [ ] **Accessibility — nothing was audited at all.** No keyboard
      navigation, focus order, screen-reader or contrast check. R4 notes
      the drag handle has an `aria-label` but no keyboard sensor. This
      is the largest untouched area in the phase.
- [ ] **Tauri desktop shell.** Everything was measured in a browser.
      **This now matters more than when it was filed** — Compact is
      defined as a small *desktop-app window*, and the shell it runs in
      was never observed.
- [ ] **Any viewport below 1280px.**
- [ ] **Light mode.** All observation was dark mode.
- [ ] **Cold start / first run.** The measured session had existing
      state. Empty-state behaviour is inferred, not observed.
- [ ] **A second project.** All live measurement used one large project
      (2,191 files). Small-project behaviour unverified.
- [ ] **Render profiling.** R2 quantified the request rate
      (~44 req/min idle) but nothing profiled render cost.
- [ ] **Confirm the 2560px measurement on a physical wide display.** The
      viewport was browser-emulated and scaled; the arithmetic is
      unambiguous but the number should be confirmed before it is quoted
      as final.

### New questions the findings raised

- [ ] **Design the on-demand incident surface.** R6's slide-over drawer,
      R3's verdict that daemon logs are an incident tool, and R2's
      `keep` on `log-console` independently converged on the same
      missing primitive. Nobody has designed it. `D1` should treat it as
      one element, not three.
- [ ] **A visualization for "is my agent getting good context?"** R3
      made this a first-class Compact question; R5's ranked
      visualization list does not include it. Likely the
      highest-value new chart in the set.
- [ ] **Compact's target window dimensions.** R3 and R6 both asked;
      unanswered. `D1` must state and justify a size.
- [ ] **The VS Code panel probe.** Flagged interesting, not decided.
      `D1` answers "should we?" in a page — it does not design it.
