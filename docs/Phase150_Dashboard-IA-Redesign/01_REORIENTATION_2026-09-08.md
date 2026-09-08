# Phase 150 — Reorientation, 2026-09-08

**Status:** Scoping. No implementation. Not in a worktree — other work
is in flight and must land first (see §6).
**Supersedes:** the sequencing in `TODO.md` as of 2026-09-05 and §7 of
`.handoff/HANDOFF-PHASE150-DASHBOARD-IA-SIDEBAR-2026-09-08.md`.
**Does not supersede:** the four decisions in the README decision log,
or any research finding except where §3 below says so.

---

## 1. Why reorient

Phase 150 closed its research on 2026-09-05 with a clean plan: quick
wins → three reworks → D1 → build. Four days later, **three other
pieces of work now target the same surface**, and none of them knew
about each other:

| Work | Status | What it puts on the dashboard |
|---|---|---|
| **Phase 148 — S0 global state machine** | Proposal written, sent for external review (`fade9609`). Not approved, not built. | §7 UI: a **global control bar** replacing the three banners; **Serve/Build toggles on every sidebar project row**; resource toggles inside `SidebarAIGateway`; **"Pause All" as Compact's primary action**. Its Phase C is "dashboard UI". |
| **Archeology — Sonnet packet S1–S6** | Opus packet O1–O6 landed on `main`; Sonnet UI packet **not started** (files absent, no registry entry). `ArcheologyFreezeBadge` already in `headerRight` on `main` (`25c04714`). | S1 preflight modal; S2 a 3-wave view in `GraphEnrichmentPipeline`; **S3 a new `subsystem-blueprints` panel** on `@xyflow/react` under `context`; S4 `pipeline_mode` + a rebuild-shape picker in `useProjectManager`; S5 a run-report row. |
| **Antigravity sidebar handoff** (2026-09-08) | Handoff only; nothing landed. | Chrome inventory (10 items), `BannerStack`, dead-code list, a 4-step roadmap. |
| **Phase 151 — Halbert** | Design approved. | Only F6 (`pipeline_profile` in the scope editor, ~50 LOC, additive). |
| **Storybook** | 93 stories, last touched 2026-07-20, removed from `dev.sh`, not running, `netlify.toml` present, docs site has **zero** `STORYBOOK_URL` references. | Dormant. Half-wired public deploy. |

Phase 150's own plan put the chrome layer and the sidebar *after* the
panel-grid design pass. That order is now backwards: **the panel grid is
the one surface nobody else is contesting.** The chrome layer has four
claimants and the sidebar has two contradictory ones.

---

## 2. The collision map

### 2.1 Chrome layer — four claimants, no owner

Today: three `position:fixed top-0` banners at z-90/95/100 that occlude
each other; `SyncStatusCard` above the grid duplicating
`TeamSyncIndicator` in `headerRight`; `headerRight` now holding branch
badge + sync pill + `ArcheologyFreezeBadge`; a floating Settings FAB;
toasts. Ten elements, no composition (handoff §4).

Claimants:
- **Phase 148 §7.1** — `GlobalControlBar` "replaces the three competing
  banners", shows system mode + resource toggles + Pause/Resume All.
- **R6 Option 2** — header **activity pill + 380px slide-over drawer**
  for the cross-project queue, removing it from the sidebar.
- **Antigravity §4** — `BannerStack` in normal flow; delete
  `SyncStatusCard`; move Settings FAB to the header.
- **Archeology** — already added a badge; S5 adds a run-report row.

These are not in conflict — they are **one design that nobody has
drawn.** A header with: system-mode spine (148) · activity pill →
drawer (R6) · a badge tray with rules for who gets in (archeology, sync,
branch) · settings entry (Antigravity) · a banner stack beneath it.

### 2.2 Sidebar — two contradictory designs

- **Phase 148 §7.2** draws Serve/Build pills **onto each project row**,
  assuming the 280px row-based sidebar survives.
- **R6 / Antigravity** propose a **56px rail** or a header workspace
  switcher, which removes those rows.

The resolution is that 148's requirement is a **state-model** change
(two orthogonal flags per project, replacing `active`) and the sidebar
question is a **shape** change. A rail can show two dots per project as
readily as a row can show two pills. 148 should hand Phase 150 the
*requirement* — "every project surface must expose Serve and Build
independently, with confirmation on destructive transitions" — not the
row drawing. R6's `ProjectList` affordance map becomes stale the moment
`active` splits; it needs a one-line refresh, not a redo.

### 2.3 Panel registry — growing while it shrinks

Phase 150 is consolidating 29 panels toward ~12. Archeology S3 adds a
30th, `subsystem-blueprints`, under `context` — the category R2 called
degenerate — on `@xyflow/react`, making **three** graph renderers
(`TraceGraph`, `ArchitectureDiagramDetail`, and this) where R5 already
questioned two. No rule governs additions while the phase is open.

### 2.4 Compact — three definitions to merge

- **Eric (09-04):** a small desktop-app window with a reduced
  information set.
- **R3 (amended, unconfirmed):** fresh · running · **agent connected and
  getting good context** · active alerts.
- **Phase 148 §7.3:** "the global control bar is the primary control
  surface; Pause All is the most important action."

Compatible — R3 supplies the *questions*, 148 supplies the *primary
action* — but nobody has written the merged spec, and R3's amendment is
still awaiting Eric's confirmation from 09-05.

### 2.5 State model — `active` → Serve/Build

148's split of `config.active` into Serve and Build is the single change
most likely to reshape what the sidebar, the project rows, Compact, and
the incident surface all show. It is upstream of every UI decision here
and it is **not yet approved**.

---

## 3. Correction of record

**"Knowledge Status contradicts Graph Scope" — retracted.** Eric's
correction, confirmed at `IndexStatusCard.tsx:224-246`: Code/Docs count
the *manually-included scope*; Graph and Graph Scope count the
*pipeline*. `0 Code · 0 Docs` with nothing selected is correct. The
observation survives as a **labeling** defect (neither panel states its
denominator; `No project loaded` is a fallback string) and folds into
D1's naming work. `00_EVIDENCE` §3.2 revised; `FINDING_status-no-idle-
recovery.md` premise retracted, mechanism demoted to optional; the
sidebar handoff's Q3 inherits the same premise and is demoted.

---

## 4. Re-scoped work

| # | Scope | Kind | Inputs | Output | Depends on | Can start now? |
|---|---|---|---|---|---|---|
| **S0** | **Ownership.** Who owns chrome + sidebar + Compact; how 148 and archeology hand requirements to 150 | Decision (Eric) | §2 | One line in the decision log | — | **Yes** |
| **S1** | **Quick wins.** Q1 grid width fix; Q2 `devOnly` on 11 panels; dead code (`AppShell.tabs`, `beforeActions`, persist `sidebarCollapsed`) | Code, small | Handoff §5–§6 | Commits | Working tree stable (§6) | Design yes; **merge waits** |
| **S2** | **Chrome layer spec.** One header + banner-stack design absorbing 148 §7.1, R6 Option 2, handoff §4, the badge tray, Settings entry | Design | §2.1 | `02_SPEC_chrome-layer.md` | S0 | **Yes** |
| **S3** | **Sidebar spec.** Shape (rail / rows / header switcher) honoring 148's Serve/Build *requirement*; refresh R6's affordance map for the split | Design | §2.2, R6 | `03_SPEC_sidebar.md` | S0, S2 (queue placement) | After S2 |
| **S4** | **Compact spec.** Merge Eric + R3 + 148 §7.3 into one question set + one primary action + window dimensions | Design | §2.4 | `04_SPEC_compact.md` | S0, R3 confirmation | **Yes** (with R3 confirmed) |
| **S5** | **Reworks.** R2 Queue-list landing; R3 forward-looking search verdict; R4 B-vs-E stays deferred | Research | 09-05 TODO | Appended findings | — | **Yes** |
| **S6** | **D1 — panel grid.** As briefed, plus: inherit S2/S3/S4; place `subsystem-blueprints`; resolve the three-graph-renderer question with R5 | Design | S2–S5 | `D1_DESIGN_*` | S2, S3, S4, S5 | After the specs |
| **S7** | **Registry rule.** While 150 is open, new panels land `devOnly: true` until D1 places them. Applies to archeology S3 on arrival | Rule | §2.3 | One line in README + a note to the Sonnet packet | S0 | **Yes** |
| **S8** | **Storybook decision.** Spec home for S2/S3's new components (`BannerStack`, `GlobalControlBar`, rail, drawer are ideal isolated, state-driven stories) — or retire and drop `netlify.toml` | Decision (Eric) | §1 table | One line in the decision log | — | **Yes** |
| **S9** | **Build.** Everything in `TODO.md` → "Then" | Code | S6 | Commits | S6 + §6 landed | No |

**What moved.** S2 and S3 were "Step 4: Implementation" in the handoff
roadmap and "Then" in the 09-05 TODO. They are now design work that
**precedes** D1, because three phases are writing requirements into
that space right now and D1 cannot place panels under a header nobody
has drawn.

**What didn't move.** The four decisions. The quick wins (minus Q3). The
reworks. D1's mandate to return competing options.

---

## 5. Sequencing

```
now ─────────────────────────────────────────────────────────────►
S0 decide ─┐
S8 decide ─┤
S7 rule ───┤
S5 reworks ┼──────────────────┐
           └─ S2 chrome ──────┼─ S3 sidebar ─┐
                              └─ S4 compact ─┼─ S6 D1 ─── S9 build
S1 quick wins (design now) ·················· merge when §6 lands ──┘
```

Design and decision work (S0, S2, S4, S5, S7, S8) proceeds now with no
worktree and no collision risk — it is docs. Code (S1 merge, S9) waits.

---

## 6. What we are waiting on — confirmed by Eric, 2026-09-08

All three:

1. **Archeology Sonnet packet S1–S6** — it edits `useProjectManager.ts`,
   `panelRegistry.ts`, `GraphEnrichmentPipeline.tsx`, and `headerRight`.
   Every one is a Phase 150 file. S1 quick wins touching the registry
   would collide.
2. **Phase 148's external review** — S0 shape, the Serve/Build split,
   and the control bar are all inputs to S2/S3/S4. Designing against an
   unreviewed proposal risks a redo.
3. **This branch (`feat/archeology-opus`) merging to `main`** so the
   dashboard baseline is stable.

If that read is right, the only thing that *cannot* proceed now is
merging code. Everything else here can.

---

## 7. Questions for Eric — answered 2026-09-08

All four answered with the recommended option; recorded in the README
decision log. Kept here for the reasoning.

1. **Waiting on what, exactly?** §6's three, some subset, or something
   else? This sets what S1 can merge and when S9 can start.
2. **Ownership (S0).** Does Phase 150 own the chrome layer, sidebar and
   Compact — with Phase 148 delivering *requirements* (Serve/Build,
   system mode, Pause All) rather than building its §7 itself — and does
   archeology's S3 panel enter via the S7 rule? *(Recommended: yes to
   both. Otherwise three phases build three headers.)*
3. **R3's Compact amendment** — still unconfirmed from 09-05, now bundled
   with 148's "Pause All is the primary action". Confirm the merged set:
   fresh · running · agent-getting-good-context · active alerts, with
   Pause All as the one control?
4. **Storybook (S8).** Spec home for the new chrome/sidebar components,
   or retire it and drop the half-wired deploy? *(Recommended: keep as
   spec home for exactly these components; don't invest in the public
   deploy until the docs site links it.)*

---

## 8. Dogfood note

`prep()` failed this session with `No module named 'numpy'` — the MCP
server is running against an interpreter without the project deps.
`prep_observe` would hit the same process, so recorded here instead of
in the observation store. Separate from Phase 150; flagged for whoever
owns the MCP launch config (see also
`.handoff/HANDOFF-MCP-DESKTOP-STILL-BROKEN-2026-09-07.md`).
