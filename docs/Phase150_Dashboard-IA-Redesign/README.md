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

**Status (2026-11-17):** Open — build not started. The left edge (D1a)
**shipped 2026-09-11**. The Standard panel grid is designed (**D1b Rev 2**,
the single committed design — D1's competing-options mandate was
superseded for the grid on 2026-11-06) and planned (`D1b_PLAN`, T0–T18);
only Task 0's merge has landed. The chrome (S2), sidebar (S3) and Compact
(S4) specs are unwritten. The 2026-11-17 review
([`02_REVIEW_2026-11-17_plan-critique.md`](02_REVIEW_2026-11-17_plan-critique.md))
found the grid design sound and the plan not ready to execute.
*(The research-phase status written on 2026-09-04 is preserved in git
history.)*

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
| Panels never widen | **368px** in a 2232px container at 2560×1000 (fresh load); ~750px unused. Same `useState(1200)` cause as the clip below — *not* the `maxColWidth` cap, which is latent |
| Right column clipped | **200px overflow, no scrollbar**, persists 40s+ at 1280×800 |
| Registry bloat | **29 panels**; 10 visible by default, 3 of those collapsed to 64px stubs |
| Dev gate incomplete | Only **8 of 19** non-default panels carry `devOnly`; 11 are in the ordinary user's picker |
| ~~Panels that render nothing~~ | **RETRACTED** — regex artifact; all 29 are wired. R2 caught it. See §1.1 |
| Truncation | Queue rows show **184px of a 727px** string — 25% |
| ~~Contradictory panels~~ | **RETRACTED 2026-09-08** — two tools, two denominators by design (manual scope vs pipeline coverage). Real finding is *labeling*; folds into D1's naming work. See §3.2 |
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
| — | [`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md) | — | Eric's hand-optimized layout, analysed. Primary design evidence. |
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
| 2026-09-04 | **Free-form drag-and-drop arrangement is removed.** | Eric's call. Corroborated by [`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md) §3.4: the most motivated possible user hand-tuned the layout and the engine's defects (59% fill, the 288px hole, the 392px cap) survived unchanged. Arrangement was tested in the field and did not deliver. |
| 2026-09-04 | **Per-user layout persistence is removed.** | Eric's call — it existed to make the shipped default usable, which is a defect the redesign fixes at the source. Deletes `useLayoutPersistence`'s localStorage/`module_layout` reconciliation and the `x`/`y`/`w`/`h` fields. The one artifact worth keeping was rescued to `assets/eric-saved-layout-2026-08-01.json`. |
| 2026-09-04 | **The 19 non-default panels are unfinished work, not a product signal.** | Eric: *"things I didn't ask for, half built ideas and partial plans eventually rolled into other plans, none are prepared for users and are behind the dev build."* Inverts R2's posture to assume-delete. Also surfaced a defect: only 8 of the 19 are actually dev-gated — see [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) §1.3. |
| 2026-09-08 | **Phase 150 owns the chrome layer, sidebar, and Compact (S0).** Phase 148 and archeology deliver *requirements*, not designs. | Eric's call. One header, one sidebar, one Compact. Phase 148 §7 (control bar, Serve/Build per project, Pause All) becomes input to S2/S3/S4; it does not build its own UI. Archeology's panel enters via S7. |
| 2026-09-08 | **Compact = fresh · running · agent-connected-and-getting-good-context · active alerts, with Pause All as the one control.** | Eric confirmed R3's amendment merged with Phase 148 §7.3. Supersedes the 09-04 working definition ("fresh / running / broken"). R3's argument: the steady-state user supervises an agent, not a build. |
| 2026-09-08 | **Storybook is the spec home for the new chrome/sidebar components (S8).** Public deploy deferred until the docs site links it. | Eric's call. `BannerStack`, `GlobalControlBar`, the rail, the drawer are written as stories first. `netlify.toml` stays; no deploy work in this phase. |
| 2026-09-08 | **Code merges wait on all three:** the archeology Sonnet UI packet, Phase 148's external review, and `feat/archeology-opus` → `main`. | Eric confirmed reorientation §6. Design and decision work proceeds now, docs only, no worktree. |
| 2026-09-08 | **Registry rule while Phase 150 is open (S7): new panels land `devOnly: true` until D1 places them.** | Prevents the registry growing during the consolidation. Applies immediately to archeology's `subsystem-blueprints` (Sonnet packet S3). Confirmed with S0. |
| 2026-09-08 | **Knowledge Status vs Graph Scope is not a contradiction.** | Eric's correction. Code/Docs count the manually-included scope; Graph and Graph Scope count the pipeline. 0 with nothing selected is correct. Reframed as a labeling problem for D1. Retracts `00_EVIDENCE` §3.2's framing and the premise of `FINDING_status-no-idle-recovery.md`. |
| 2026-09-04 | **Compact = a small window shape for the desktop app**, carrying a reduced information set. | Eric's framing. It is a real app shape, not a browser breakpoint. The VS Code panel is an *interesting adjacent surface* — probe it in `D1`, do not commit to it. |
| 2026-11-06 | **Panel grid goes paned, whole app shell** — edge-to-edge, rule-divided, no card chrome (rounded corners, shadows, gutters retire). | Eric's direction (Claude Desktop reference). Cards were grammar for an arrangeable canvas; with arrangement removed, panels are places, not objects. → [`D1b_SPEC_panel-grid.md`](D1b_SPEC_panel-grid.md) §1. |
| 2026-11-06 | **Hybrid scroll model** — pinned monitor band + scrolling explore region. | Monitoring must be always-visible (T1/T2); exploring wants document depth (R3's monitor/explore partition). Full mosaic re-stars explore; full document hides the monitor. → D1b §1.2. |
| 2026-11-06 | **Five container-query tiers, T0–T4, cap at 5 columns; beyond, wider widens.** | Resolves R4 §1.2 widen-vs-multiply: multiply to the content set's capacity, then widen. Content column, not viewport, is the measure. → D1b §2. |
| 2026-11-06 | **Extra columns promote the explore surface** (Search, Impact, Atlas, Architecture). | R3 found explore starved (`00b` §3.2). Answers the forward-looking search question (R3 §4.5): yes, built properly this time. → D1b §3.3. |
| 2026-11-06 | **Focus mode replaces arrangement; progressive disclosure = summary in pane, detail in focus.** | D1 brief §4.3 substitution requirement. Nothing about layout persists; collapse survives. → D1b §5. |
| 2026-11-06 | **Knowledge Status + token budget dissolve into a full-width stat rail; logs become the incident drawer; usage-guide becomes onboarding.** | Content-shaped placement: stats are horizontal, logs are on-demand, guides are first-run. Decides R2 §6.5's four open questions. → D1b §4–§6. |
| 2026-11-06 | **D1's competing-options mandate is superseded for the panel grid** — D1b is the single committed design. | Eric's call. The panel grid was the uncontested surface (reorientation §1); contested forks were resolved in interview (pane scope, spec format, adjustability, scroll model, extra-column content). |
| 2026-11-07 | **D1b Rev 2** — Rev 1 was critiqued (dual-agent: design review 27/40 + deterministic tree verification) and run through an options round (3 packages × adversarial refuters, all repo-verified); Eric resolved the forks. Ten rows below record the outcome. | The critique found 5 P1s (band glance-ability, Agent placeholder, rail truth hardening, naming-table fabrication, devOnly-state errors) and 8 under-varied decisions; the options round weighed the alternatives. → `D1b_SPEC_panel-grid.md` Rev 2. |
| 2026-11-07 | **Stat rail becomes top chrome under the header** — survives focus, drawer, and scroll; focus fills below it. | The designated truth surface must never be covered when the user is deepest in a pane. Top edge: freshness stays at the reading origin; no collision with Error toasts (verified: they render at bottom-center). Unanimous 3/3 on chrome-survives-focus; Eric chose the edge. |
| 2026-11-07 | **Monitor band height = viewport − chrome − peek allowance** (amends D-d's "fills the viewport height"). The fold always reveals the Explore label + first pane header + ~1 content row; 320px floor stands. | Full-viewport put D-e's promoted explore surface 100% below the fold at first paint — starved-explore reborn by construction. The JetBrains never-fully-occlude rule. |
| 2026-11-07 | **Per-pane state strips** — one line under every pane header, built from the real `PipelineState` enum; one owning endpoint per stat; Scope's strip renamed **Coverage**. | Kills the Phase-145 desync class (7 of 17 findings) at the source; completes R3's T1 glance/explore split. Unanimous 3/3. |
| 2026-11-07 | **Incident drawer opens from symptoms** — failing rail stats/stage rows/strip states open it anchored; healthy stats inert; header pill stays the aggregate entry (badge == live triggers). | One hop from symptom to evidence; R3 T6. Unanimous 3/3. |
| 2026-11-07 | **Keyboard: Cmd/Ctrl+1–9 pane jumps, F6 landmark cycling, one focus-layer state machine owns Esc (drawer → focus → inert), number badges.** | Alt+digits verified infeasible on macOS/WKWebView (Option+1 emits ¡; existing app shortcuts use metaKey). Refuter fixes: state machine covers drawer-over-normal; chords defined to 9 with F6 covering the rest. |
| 2026-11-07 | **Collapse is per-axis**: band (width-scarce) = dock stub strip at bottom edge + live panes re-template wider; flow region (height-scarce) = in-place 40px accordion. | VS Code's rule (freed space goes to live work) per region's scarce axis. Refuters verified the alternatives: track-stable stubs recreate the 59%-hole in the pinned band; trailing-dock still narrows siblings once. |
| 2026-11-07 | **Situation cell on the rail** (alert > build > freshness); the agent branch is specified but inert until G1/G8 endpoints ship. | Glance package's headline, with the refuter-verified fix: the dead agent branch is deferred so no "No agent connected" placeholder becomes the permanent chrome headline. |
| 2026-11-07 | **Explore pinwheel stands with explicit row-height grammar + one canvas min-height constant.** | Fixes Rev 1's pinwheel-vs-natural-height contradiction at row granularity. Refuters verified the alternatives: natural tracks leave a near-empty first track (Architecture devOnly) at the design target; uniform rows delete the committed templates and contradict their own equal-track rule. |
| 2026-11-07 | **Tier boundaries stay 720/1080/1440/1800; T2 unsplit; a measured per-pane minimum-width ledger becomes contractual** (boundaries move if max-min > ~355px). | Unanimous 3/3 on the numbers. Arithmetic corrected for zero outer padding; the 184px truncation string is an input, not a floor (refuter's category-error fix). |
| 2026-11-07 | **Rev 1 factual defects corrected** — naming table rebuilt from real registry titles; killed count 13→11; devOnly state corrected (`architecture` and `subsystem-blueprints` are un-flagged in code today; `opportunities` IS devOnly); R4 §7.3 mis-citation replaced; ~45KB flagged as estimate; `<main>`-occupant inventory completed. | Deterministic verification findings (D1a-review method). The spec is the implementation session's source of truth. |
| 2026-11-15 | **D1b implementation plan authored** — `D1b_PLAN_panel-grid.md`, 19 tasks T0–T18, subagent-driven, D1a format. | Built from 3 parallel Explore passes + a Plan-agent design pass, all file:line-verified, then reviewed. Task 0 merges **local** main (605e9430 — unpushed, carries the useEnrichment fix) and re-records every baseline; the plan's one backend change is a log-tail endpoint (incident identity was already in payloads); the cutover (T10) inverts polling gates for the always-visible rail and deletes SyncStatusCard/usage-guide with call-site repairs. S9 executes from this plan. |

#### Rows recorded retroactively on 2026-11-17

These decisions shaped the sidebar and the Serve model but were never
logged here. Dates are when they were made.

| Date | Decision | Rationale |
|---|---|---|
| 2026-09-10 | **Two left panels: keep the sidebar as the project list and add a per-project operations panel beside it** (founder directive, `D1a_ADDENDUM_two-left-panels.md:5-8`). Overrides R6's four "empty the sidebar into the header" verdicts. | Shipped as D1a on 2026-09-11 (`42de36d2`…`308778c2`): passive row indicators, `ProjectOperationsPanel` in an AppShell `overlay` slot, controls moved off the row. |
| 2026-09-11 | **Amendment A1 — two independent toggles: "Serve over MCP" and "Auto-run incremental builds".** | `50e4a85c`. Replaces the single active/inactive switch. |
| 2026-09-16 | **Auto-run single authority.** Serve over MCP is exposure only; `auto_rebuild.enabled` drives every pipeline gate; one Run button. | Spec `acdf82bf`; `dc5b234c`, `2339bb0e`, `1421d7b7`, `f7df02b5`. Delivers Phase 148's Serve/Build requirement in a different shape — Phase 148 §7.2's per-row Serve/Build pills are superseded for Phase 150. |
| 2026-11-17 | **Plan review — impeccable critique of D1b Rev 2 + the plan + phase composition: 22/40, 5 verified P1s; plan not ready to execute.** | [`02_REVIEW_2026-11-17_plan-critique.md`](02_REVIEW_2026-11-17_plan-critique.md); snapshot in `.impeccable/critique/`. Not like-for-like with Rev 1's 27/40 (this run also scored the plan). Eric's four decisions follow. |
| 2026-11-17 | **Sequencing: specs → stories → build.** Write S2 chrome and S4 Compact as one-page specs first (S4 is the truth contract; Standard expands it), refresh the D1b plan, build the T3–T9 primitives as Storybook stories, run a *visual* impeccable critique on them, then execute from T10. | Eric, from the 2026-11-17 review. The plan built the grid ahead of its chrome and Compact, and no visual evidence of D1b existed. This also restores the 2026-09-08 S8 "stories first" decision, which the plan had inverted to T17. |
| 2026-11-17 | **The Agent pane is built from existing data.** `AgentOpsPanel` (Paperclip engine config) moves to Settings. The Agent pane reads Serve-over-MCP state, `mcp_tool_call` telemetry and `GET /projects/{id}/observations` through one read-only endpoint, and the situation cell's agent branch goes live with two deterministic alerts ("not served over MCP"; "the agent's last N searches returned nothing"). | Eric. Supersedes D1b §6.1's "not yet available" reserved slot and the "inert until G1/G8" rule. G1/G8 now enrich the pane rather than gate it. Review §3.4. |
| 2026-11-17 | **Minimal Search, seated visible.** `results` merges into the Search pane (query, intent chips, ranked path:line results). Search and Impact are visible by default. Plan T1 is corrected to the spec's *target* defaults, not the "Registry state today" column. | Eric, carrying out D-e (2026-11-06). Review §3.3. Graph Scope's queue, exclude patterns and Retrace-stale also need an explicit merge task into Scope. |
| 2026-11-17 | **Compact is a mode of the same app**, entered explicitly (a toggle or shortcut). On desktop the window resizes to the Compact size; the browser renders the same view. It is not a second window and not a tray popover. | Eric. Groundwork (`00c_EVIDENCE` §E2): the Tauri v1 shell can't build today (missing sidecar, devPath 5174≠5274, stale Info.plist) and has no multi-window or tray. A mode works now, needs no shell work, and later fits a VS Code panel. Zoomed users never land in Compact automatically, which resolves the D1b §3.5 "route T0 to Compact" tension. |
| 2026-11-17 | **Compact scope: the selected project's four answers plus one cross-project daemon line.** | Eric. Cross-project running state is cheap (`/system/pipeline-queue`, ~0.1s, plus SSE). Cross-project freshness is not: one `/status` call per project at up to ~9s each. |
| 2026-11-17 | **Compact controls: monitor, plus per-run pause / resume / cancel** on existing endpoints. Cancel is confirmed. Also "Open full app" and alert drill-through to the evidence. Pause All stays deferred. | Eric. The sidebar queue already calls these endpoints. |
| 2026-11-17 | **PRODUCT.md written at the repo root** (impeccable init). Audience: the individual developer supervising their own agents. **Accessibility target: WCAG 2.2 AA**, light and dark. Contrast, 200% reflow, keyboard and reduced motion are blocking, not polish. | Eric approved the draft built from verified repo evidence (`00c_EVIDENCE` §E1). The review's §3.6 accessibility findings are now P1 by definition. |
| 2026-11-17 | **Main app first; Compact is parked.** The Standard dashboard (header, Agent pane, explore, the refreshed D1b plan, then the build) comes before any Compact work. This reverses the same day's "write S4 Compact first as the truth contract" sequencing. The Compact concept round was abandoned. | Eric: *"none of this makes any sense … we need to focus on the main app before the compact version of the main app."* The round's options were abstract, and one (a "heartbeat timeline") assumed a clock/schedule concept the app does not have; scheduling is rarely used and may be deprecated. The Compact form/scope/controls rows above stand, parked. |
| 2026-11-17 | **The 2026-09-08 merge gate is lifted. Pause All is deferred.** Phase 150 builds without Phase 148's S0. Compact ships without Pause All until S0 exists. | Eric. Items 1 and 3 of the gate landed; Phase 148's external review never happened, and code merged anyway (D1a, T0). This records the de facto state. |
| 2026-11-26 | **Tier semantics retired from the project row and operations panel.** `isPro` is removed from `ProjectList`, `ProjectRowIndicators` and `ProjectOperationsSections`; the D1a contract §7 is amended to one rule set. The dashboard's own one-project Free cap, its over-limit banner and every upgrade prompt are gone. | Eric: *"it's the same app for all users"*; the only paid difference is the signed, auto-updating build (Phase 142 D9). Compact and Standard therefore have no tier variants to design for. |

### Resolved 2026-09-04

Three questions that were open at phase start are now decided; see the
decision log above. **Briefs must not re-open them.**

- Free-form arrangement → **removed**
- Per-user layout persistence → **removed**
- Compact → **a small window shape for the desktop app**

Consequence for `R4`: it no longer needs to cost out both worlds. The
arrangeable canvas is gone; the question is what replaces it.

### Run log

**2026-09-04, ~03:04–03:11 — R1–R6 executed in parallel.** The six
findings documents in this directory are their output. Two caveats
recorded for `D1`:

- The agents ran **while the briefs were being revised**, so some read
  the pre-decision versions. R4 in particular treats the
  arrangeable-canvas question as still open; it is not.
- **None of them saw the unfinished-panels correction.** It landed
  after their run.

Rather than re-run them, each findings document has a
**`## Reviewer feedback — 2026-09-04, appended post-run`** section at the
end stating what changed and what to rework. Nothing above those
sections was edited. `D1` must read the feedback section of each
document, not just its body.

`R1_FINDINGS_competitive-patterns.md` was accidentally swept into commit
`a07e2215`, whose message does not mention it. Content unaltered;
attribution only.

### Research review — 2026-09-04

All six findings documents were read, spot-checked against source, and
reviewed. Each carries a **`### Content review`** subsection at the end.
**Verdict: all six accepted.** Every document separated observation from
recommendation as instructed, and cited files and lines that verified.

**Two agents corrected the baseline and both were right:**

- **R2** disputed "4 panels have no content wired". It was a regex
  artifact of mine — four entries are ternaries. All 29 are wired;
  `activity-heatmap` has a real endpoint and a proper empty state.
  Retracted in §1.1, and the derived "user-toggleable empty panel"
  defect **does not exist**.
- **R4**'s §1.2 arithmetic did not fit the baseline's 2560px number,
  which prompted a re-measurement. The 2560px under-use is **not** the
  `maxColWidth` cap — it is the same `useState(1200)` staleness as the
  1280px clip. `00_EVIDENCE` §2.2 corrected. **One defect now explains
  two of the three headline symptoms**, which makes the one-line
  measure-before-paint fix the highest-leverage change in the phase.

**Findings that change the phase:**

- **R3 amended the Compact definition** and the amendment looks right.
  It adds *"is my agent connected and getting good context?"* as a
  first-class monitor question, and reframes *"is anything broken"* from
  ambient to incident-alert. Its argument: the steady-state user is
  **supervising an agent**, not watching a build, so the README's
  original three questions were a pipeline operator's. **Eric to
  confirm** — this supersedes the working definition in the decision log.
- **Three tracks independently converged on a missing primitive:** an
  **on-demand incident surface**. R6's slide-over drawer, R3's verdict
  that daemon logs are an incident tool, and R2's `keep` on
  `log-console` are one design element, not three. `D1` should treat it
  as such.
- **R2 quantified the idle cost:** ~44 req/min across 6 endpoints, with
  hooks composed at the App root so closing a panel does not stop its
  fetches. That is an IA finding as much as a performance one — the
  panel is not the unit of data ownership.

**Verified external claim:** R5's Tremor maintenance case checks out —
installed 3.18.7, npm latest 3.18.7, last published 2025-01-13.

**Outstanding reworks before `D1`:** R2's `graph-structure` / Queue-list
answer, R3's T7 rewrite, R4's B-vs-E discrimination.

### Reorientation — 2026-09-08

Four days after research closed, three other phases now touch the same
surface. See [`01_REORIENTATION_2026-09-08.md`](01_REORIENTATION_2026-09-08.md)
for the collision map, the re-scoped work, and the questions put to Eric.
Short version: **the contested real estate is the chrome layer and the
sidebar, not the panel grid** — and the design of those has to precede
D1, not follow it.

### Still open for Eric — *status 2026-11-17: both items below are answered or moved*

- VS Code panel → moved to the unwritten **S4** (D1b's T0 tier routes narrow surfaces to Compact).
- Search flow → **answered 2026-11-06** (decision log, D-e: "yes, built properly this time"). The 2026-11-17 review found the plan contradicts that answer (T1 hides Search) — see the review §3.3.

*Original text, kept for the record:*

- **Does the VS Code panel become a real third surface?** Eric flagged
  it as interesting, not decided. `D1` should probe whether Compact's
  information design survives a ~320px webview, and report what it would
  take — without designing it.
- **Is the never-enabled search flow unwanted, or merely undiscovered?**
  The hand-tuned layout never turned on `search` / `results` /
  `context-options` / `context-output`. `R3` is asked to determine which.
  See [`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md) §3.3.
