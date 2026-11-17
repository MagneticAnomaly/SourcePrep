# Phase 150 — TODO

Execution tracker. Scope in [`README.md`](README.md); current sequencing
in [`01_REORIENTATION_2026-09-08.md`](01_REORIENTATION_2026-09-08.md).

**Status key:** `[ ]` incomplete · `[p]` in-progress · `[x]` complete

---

## Done

- [x] 2026-09-04 — Live audit at 1280 / 1600 / 2560 → `00_EVIDENCE`
- [x] 2026-09-04 — Rescue + analyse the hand-tuned layout → `00b`,
      `assets/eric-saved-layout-2026-08-01.json`
- [x] 2026-09-04 — Seven briefs (R1–R6, D1); three decisions recorded
- [x] 2026-09-04 — R1–R6 executed, reviewed, accepted; two baseline
      errors retracted
- [x] 2026-09-08 — "Contradiction" claim retracted; reframed as labeling
- [x] 2026-09-08 — Reorientation against Phase 148, archeology, the
      sidebar handoff, Phase 151, Storybook → `01_REORIENTATION`
- [x] 2026-09-08 — Eric decided all four reorientation questions: waiting
      on all three in-flight items; Phase 150 owns chrome/sidebar/Compact
      (S0); merged Compact set confirmed (R3 + Pause All); Storybook is the
      spec home for new components (S8)
- [x] 2026-11-06 — **D1b — panel-grid spec** → `D1b_SPEC_panel-grid.md`.
      Paned surface (whole shell), hybrid scroll (pinned monitor band +
      scrolling explore region), five container-query tiers T0–T4 (cap 5
      cols, then widen), focus mode replaces arrangement, explore panels
      promoted into extra columns, stat rail absorbs status/token-budget,
      incident drawer absorbs logs. Eight decisions recorded in the README
      decision log. **D1's competing-options mandate is superseded for
      the panel grid; the next session builds the implementation plan
      from D1b §9.3.**
- [x] 2026-11-07 — **D1b Rev 2** — critique + options round. Rev 1 scored
      27/40 (dual-agent critique; snapshot in `.impeccable/critique/`) with
      5 P1s and 8 under-varied decisions; an ultracode options round
      (3 packages: Glance / Stability / Convention, each adversarially
      refuted with repo access) generated competing treatments; Eric
      resolved 6 forks. Outcome: rail→top chrome; band height =
      viewport−chrome−peek; pinwheel + row-height grammar; per-axis
      collapse; Cmd+number/F6/Esc-stack keyboard; situation cell with
      deferred agent branch; state strips from the real enum;
      symptom-triggered drawer; 10 Rev-2 decision-log rows. **Rev 2
      supersedes Rev 1 in place; the next session builds the
      implementation plan from D1b Rev 2 §10.3.**
- [x] 2026-11-15 — **D1b implementation plan authored** →
      `D1b_PLAN_panel-grid.md`. 19 tasks T0–T18 in the executed-D1a format
      (locked decisions, anchored edits, per-task green gates, file-ownership
      table, final verification), built for subagent-driven execution.
      Exploration: 3 parallel Explore agents (render chain / data layer /
      test-build infra) + 1 Plan agent design pass, all file:line-verified.
      Key resolutions: merge-base = local main 605e9430 (Task 0); the one
      backend change is a log-tail endpoint (incident identity already in
      payloads); polling gates invert at the cutover for the always-visible
      rail; FAB → header slot now; pinned panes keep. **S9 (the grid build)
      now executes from this plan; the next session runs it task-by-task.**

---

## Requirements handed over from Phase 145 (2026-10-06)

From `docs/Phase145_Pipeline-UI-Reliability/ROADMAP_state-ownership_2026-10-06.md` §4 M5. They add requirements; Phase 150 still owns chrome, sidebar and Compact.

- [ ] **Queue surface (S3/S9):** show every group whose S1 phase is `queued`, not only what the scheduler reports — closes Phase 145 §2f/§2p UI side (harness invariant I4).
- [ ] **Global control bar:** reads Phase 148's S0 once it exists (roadmap M4).
- [ ] **Compact (S4):** use the pipeline panel's resolved row states (`stageResolver.ts`, Phase 145 M1) so Compact and the full panel cannot disagree.
- [ ] **Pipeline panel:** stage-row state stays owned by Phase 145; `resolveRow` is the only path to a row state. Archeology's three-wave view (S2, landed `2a12a97c`) is unaffected — it replaces the stage list when enabled.
- [ ] **Pipeline strip (D1b Task 8, added 2026-11-17):** `stripConfig.pipelineStrip` reads the same group views as the panel (`groupRunViewsFrom` in `stageResolver.ts`), not its own reading of the raw status; "STALLED" is defined in Phase 145 REFERENCE §7 first. Amendment recorded under Task 8 in `D1b_PLAN_panel-grid.md`.

---

## Nothing blocking on Eric

All four reorientation questions decided 2026-09-08 (README decision
log). The gate on **code merges** is the three in-flight items in
reorientation §6; everything below "Can proceed now" is docs.

---

## Can proceed now — docs only, no worktree, no collision

- [x] **S7 — Registry rule.** Decided; in the README decision log and
      noted in the archeology Sonnet handoff for S3.
- [ ] **S2 — Chrome layer spec** → `02_SPEC_chrome-layer.md`. One header
      + banner stack absorbing: 148 §7.1 control bar · R6 Option 2
      activity pill + drawer · handoff §4 banner stack + Settings entry ·
      a badge-tray admission rule (archeology, sync, branch). Unblocked
      (S0 decided). Components are written as Storybook stories per S8.
- [ ] **S4 — Compact spec** → `04_SPEC_compact.md`. Question set is
      decided (fresh · running · agent context · alerts; Pause All); the
      spec supplies layout, window dimensions, and what each item reads.
      Stories per S8.
- [ ] **S5 — Reworks.**
  - [ ] R2 — where does the Queue list land? Its `graph-structure` kill
        collides with the panel Eric enlarged +73% (`00b` §3.5).
  - [ ] R3 — forward-looking search verdict (dashboard search vs MCP).
- [ ] **S3 — Sidebar spec** → `03_SPEC_sidebar.md`. After S2 decides
      queue placement. Honors 148's Serve/Build *requirement* regardless
      of shape; one-line refresh of R6's affordance map for the split.

---

## Quick wins — design now, merge when Q1 clears

- [ ] **S1a — Grid initial width.** `DashboardGrid.tsx:34`
      `useState(1200)` → measure before paint; `:93` `overflow-x-hidden`
      → `overflow-x-auto`. One defect, two headline symptoms (1280 clip,
      2560 under-use). Highest-leverage change in the phase.
- [ ] **S1b — `devOnly: true` on the 11 ungated panels**
      (`00_EVIDENCE` §1.3). Reversible; deletion waits on R2.
- [ ] **S1c — Dead code.** `AppShell.tabs`; `ProjectList.beforeActions`
      (when queue moves); persist `sidebarCollapsed` to `localStorage`;
      fix collapsed-sidebar unmounting `ProjectList` (handoff §2.4).

---

## Then

- [ ] **S6 — D1 design pass — remaining scope.** The panel grid is
      decided (D1b, 2026-11-06). What remains: inherit S2/S3/S4 specs;
      place `subsystem-blueprints` (its D1b explore-band slot is the
      landing place); resolve the three-graph-renderer question with R5
      (`TraceGraph`, `ArchitectureDiagramDetail`, `SubsystemBlueprintsPanel`);
      fold the scope-vs-coverage labeling fix into the stat rail
      (already specified — D1b §4). Competing options now apply only to
      what is left, not the grid.
- [ ] **S9 — Build.** Per D1b §9.3 (grid, pane chrome, stat rail, focus
      layer, incident drawer, smoke invariants) plus the chrome/sidebar
      items: header + banner stack; queue → pill + drawer; sidebar per
      S3; `BannerStack`; delete `SyncStatusCard`; prune
      `PanelPicker` / `ProjectTabs`; Phase 118 smoke coverage for all of it.

---

## Deferred — not blocking

- [ ] **Knowledge Status idle re-poll** — *demoted 2026-09-08.* Was
      "Q3 / fix FINDING_status-no-idle-recovery". Premise retracted; the
      no-idle-re-poll mechanism is optional robustness. The stray
      `"No project loaded"` fallback (`IndexStatusCard.tsx:145`) should
      still never render for a loaded project — fold into S6's labeling.
- [ ] R4 — discriminate B vs E (build-phase choice).
- [ ] `maxColWidth` cap (`layout.ts:354`) — latent until S1a lands.
- [ ] Panel deletion (vs gating) — needs R2's per-panel calls.
- [ ] Drop Tremor (24 imports → `primitives/`, ~2–4h; R5 §8.1).
- [ ] Dedupe the `/pipeline/status` 30s poll for a `devOnly` panel
      (R2 §3.2).
- [ ] Phase 151 F6 — `pipeline_profile` in the scope editor (~50 LOC,
      additive; lands whenever S3/S6 touch the scope components).

---

## Research still open

Carried from `00_EVIDENCE` §8; none measured. Do not assume covered.

- [ ] **Accessibility — nothing audited.** Largest untouched area; the
      chrome/sidebar rebuild (S9) is the moment to fix keyboard, focus,
      contrast.
- [ ] **Tauri shell — never observed.** Now load-bearing: Compact is a
      small desktop-app window.
- [ ] Sub-1280 viewports · light mode · cold start · a second project ·
      render profiling.
- [ ] Confirm the 2560px number on a physical display (was emulated).
- [ ] **New (from findings):** design the on-demand incident surface
      (R2/R3/R6 converged — now part of S2's drawer); a visualization for
      "is my agent getting good context?" (R3 question, no R5 chart);
      Compact's window dimensions (S4); the VS Code panel probe (D1).
- [ ] **New (from reorientation):** the three-graph-renderer question;
      whether 148's resource toggles belong in `SidebarAIGateway` or the
      header spine (S2/S3); Storybook's role (Q4).

## D1a — two-left-panel addendum (2026-09-10)

- [ ] **Draft UI proposals for the two-panel left edge.** Brief:
  [`D1a_ADDENDUM_two-left-panels.md`](D1a_ADDENDUM_two-left-panels.md).
  Return `D1a_PROPOSALS_two-left-panels.md` + assets. 2-3 competing readings,
  no single recommendation.
  Founder directive dated 2026-09-10; **it contradicts R6's four disposition
  verdicts** (R6 says empty the sidebar into the header). The addendum's §1
  says how to hold both.
- [ ] Decide where archeology's launch / progress / resting states sit. The
  backend shipped 2026-09-08; `ArcheologyFreezeBadge` only renders once a
  snapshot exists, so nothing can start the first run.
