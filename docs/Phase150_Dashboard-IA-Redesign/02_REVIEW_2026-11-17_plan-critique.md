# Phase 150 — Plan Review, 2026-11-17

**What this is:** an impeccable-skill critique of the Phase 150 plan as it
stands after D1b Rev 2 and the 19-task implementation plan, combined with a
progress reconciliation and a per-task readiness ruling. It is the first
design review of Rev 2 and of the plan; Rev 1 of the spec was critiqued on
2026-11-06 (27/40).

**Verdict:** the D1b grid design is sound and evidence-derived. **The plan
around it is not ready to execute.** It builds the grid ahead of the chrome
and Compact it sits inside, hides the explore surface the redesign exists to
promote, pins the wrong "agent", deletes three working affordances without
rehoming them, and 25 of its claims about the code have drifted or are
false. Score **22/40 (Acceptable)** — not like-for-like with Rev 1's 27/40,
because this run also scored the plan and the phase composition.

**Critique snapshot (heuristic table, specificity verdict, personas, minor
observations, questions):**
[`.impeccable/critique/2026-11-17T15-34-56Z__hboard-ia-redesign-d1b-spec-panel-grid-md-ac3a844b.md`](../../.impeccable/critique/2026-11-17T15-34-56Z__hboard-ia-redesign-d1b-spec-panel-grid-md-ac3a844b.md)

---

## 1. Method and provenance

Workflow run `wf_a0fb2653-c43`, 241 agents, 0 errors, all read-only.

| Track | Agent | What it did |
|---|---|---|
| A — design review | `a389c60442d30ae78` | Impeccable Assessment A on the spec + plan + D1a composition; isolated from the detector |
| B1 — detector + browser | `a18f499210434c2e1` | `impeccable detect` CLI over the incumbent UI source; in-page detector overlay on the live dashboard (:5274, daemon up) at 1600×1000 light and dark |
| B2 — claim verification | `a913fd8bde9b20b88` | 90 plan anchors + 37 spec/plan claims checked against HEAD `24e7bac9` and the working tree |
| P1 — progress + staleness | `a8233a9fdfcb9bb0a` | Docs vs git history |
| P2 — coverage + collisions | `a268ad8f652671093` | 49 obligations mapped; 18 collisions |
| Verification | ~230 agents | Every A issue and every P2 gap/collision: 3 lenses (already-addressed / factual / impact, or covered / live-obligation / evidence), survives at ≥2 of 3. Every B2 drifted/false claim and P1 misleading item: one independent recheck |
| Critic | `a005b487dec2ef61a` | Completeness critic over the whole review |

Outcomes: all 6 A issues survived (one severity downgraded, §3.5); all 42
gap/partial obligations and all 18 collisions survived; all 25 B2
non-holding claims and all 16 P1 misleading items were confirmed on recheck.

**Limits the critic named, kept visible:** no mock, story or prototype of
D1b exists, so the heuristics score a *written* design; no PRODUCT.md or
DESIGN.md exists, so tone and register have no recorded reference; motion,
light mode and the 14 themes, the daemon-down state, and the Tauri shell
were not rendered. Section 6 turns these into work.

---

## 2. Design Health Score

| # | Heuristic | Score |
|---|---|---|
| 1 | Visibility of system status | 3 |
| 2 | Match system / real world | 2 |
| 3 | User control and freedom | 3 |
| 4 | Consistency and standards | 2 |
| 5 | Error prevention | 1 |
| 6 | Recognition rather than recall | 3 |
| 7 | Flexibility and efficiency | 3 |
| 8 | Aesthetic and minimalist design | 2 |
| 9 | Error recovery | 2 |
| 10 | Help and documentation | 1 |
| | **Total** | **22/40 — Acceptable** |

Key issue per heuristic: see the snapshot. The two 1s are caused by
deletions the plan executes without replacement (§3.5).

**Detector evidence on the incumbent** (what D1b inherits, because it keeps
pane internals and puts visual design out of scope): 133 sub-11px text
findings at 1600×1000 (275 rendered leaf nodes at 10px; 344 `text-[10px]`
and 27 `text-[9px]` in source); `ConceptsPanel.tsx:299` hard-codes
`#94a3b8` at 2.6:1 on white; body font is JetBrains Mono; no h1/h2; only
`aside`/`main` landmarks. Likely detector miss: the stale-daemon banner at
`App.tsx:1162`, white on amber-500, about 2.1:1 by hand. CLI findings (4,
`StartupScreen.tsx`) are false positives — a CSS arc spinner.

---

## 3. Priority issues (all verified)

### 3.1 [P1] The grid is planned ahead of the chrome and Compact it sits inside

The reorientation ordered S2 chrome / S4 Compact / S5 before the grid. D1b
went straight to S9. As planned the build ships: a stub header with only a
Settings button; the identity cluster (freeze badge, branch chip,
TeamSync) in a **second** header row below the rail (plan §4-2), which
breaks the spec's "rail is the header's bottom edge" and its band-height
formula; four `fixed top-0` banners (z-90…100) that cover the rail; a
drawer with no calm-state entry because no task builds the header pill
invariant 7 requires; and no Compact. Pipeline state is derived
independently by the D1a row dot, the sidebar queue, the rail's situation
cell, the strip, and the pane body.

**Fix:** write S2 and S4 as one-page specs first. Today's T8 amendment
(`327e2cf8`) already puts the strip on `groupRunViewsFrom`; extend the same
rule to T7's situation cell, the sidebar row dot and Compact through one
`pipelineHeadline()`, and make invariant 8 cross-surface (rail == strip ==
selected row == pane). → `/impeccable shape`

### 3.2 [P1] The plan does not survive contact with today's tree

90 anchors: 75 exact, 12 moved. 37 claims: 25 drifted or false, all
confirmed. Eight break a task's own green gate as written:

| Claim | Task | Truth |
|---|---|---|
| `ProjectTabs` is dead | T6 | `PinnedTextFilesPanel.tsx:6-7,78` renders it; `navigationExports.test.ts:64` asserts its export |
| "Extend" `AppShell.test.tsx` | T6 | It passes `tabs=` (`:23`, `:56-62`); the rename breaks it |
| `ModularDashboard` is the single `PanelChrome` call site | T3 | `stories/demos/DesignSystem.stories.tsx:15,313` |
| Story repairs suffice for T10 deletions | T10 | `websites/apps/docs/src/components/demos.tsx:47,49,1302,1350` imports `SyncStatusCard` + `PanelPicker` — the docs site build breaks |
| New invariants are I16–I24 | T15 | I16 ships (`tools/phase145_uat/invariants.py:587`) — use I17+ |
| Final grep for `react-grid-layout` is empty | Final | T16's own `noRgl.test.ts` contains the string |
| Invariant 7 opens the drawer "from the pill" | T15 | No header pill exists or is built |
| T0 records the six baselines | T0 | Nothing recorded; every later delta gate has nothing to compare to |

Behavioral errors: the §4-8 Esc yield queries `[role="dialog"]` but the ops
panel is `role="complementary"` (`ProjectOperationsPanel.tsx:112`); T2
calls the live blueprints wiring dead and gates it, hiding archeology's
resting surface (`09d9e4cc`). T12 collides with another session's
uncommitted DEC-8 rollback work (`client.ts`, `mock.ts`,
`GraphEnrichmentPipeline.tsx`, untracked `RebuildRollbackConfirmation.tsx`
whose inline `role="dialog"` would make the Esc machine inert while
shown). T0's record (`a4fe5ee9`) never reached `main`.

**Fix:** a plan-refresh pass before T1 (see §5). → `/impeccable harden`

### 3.3 [P1] The explore surface ships hidden and hollow

T1 reads spec §6's *"Registry state today"* column as target defaults, so
Search, Impact and Architecture ship hidden and T2 makes Architecture
devOnly: first paint shows Explore = Atlas alone, while the T1 peek is
sized for a hidden Search. `results` is killed with no merge task, so the
Search pane is a query box. Graph Scope's queue, exclude patterns and
Retrace-stale (`useDashboardPanels.tsx:1151-1171`) have no task — Graph
Scope is the panel the founder enlarged +73%. R3 calls hidden explore
"exactly backwards".

**Fix:** settle S5 concretely; correct T1 to target defaults; explicit
merge tasks for `results`→Search and Graph Scope→Scope before T10 deletes
them. → `/impeccable layout`

### 3.4 [P1] The pinned "Agent" pane is the wrong agent

`AgentOpsPanel` is "Config-only… No operational monitoring" Paperclip
engine config (`AgentOpsPanel.tsx:1-6`); the founder had it collapsed
(`00b` §2). D1b pins it into a third of the monitor band under "not yet
available". The real signal exists today: per-project Serve-over-MCP state
(`ProjectOperationsPanel.sections.tsx:208-212`), `mcp_tool_call` telemetry
with tool, query, result size, empty flag, latency (`mcp/server.py:4421`),
and `GET /projects/{id}/observations` (`observations.py:85`) — the "wait
for G1" framing is partly stale.

**Fix:** `AgentOpsPanel` → Settings; build the Agent pane from existing data
via one read-only endpoint; activate two deterministic alerts ("not served
over MCP", "agent's last N searches returned nothing"). → `/impeccable shape`

### 3.5 [P1] Working affordances deleted with no new home

Dissolving `status` removes the only mount of `GitignoreHygieneModal`
(`useDashboardPanels.tsx:860-866`; `handleBuild` gate 1 depends on it,
`useProjectManager.ts:537-555`), `lastError`, and a duplicate Auto/Manual
toggle. T10 deletes `usage-guide` and leaves `McpSnippetCard` — the only
in-app "connect my IDE" surface — with no home; the no-project EmptyState
stays as-is; the drawer has no calm-state entry.

*Severity:* the design reviewer rated this P0 ("no way to start the first
build"). Two of three verifiers showed a first-build path survives — the
Pipeline pane's "Initialize Trace Graph" hero runs stages 1–15
(`GraphEnrichmentPipeline.tsx` ~`:2001-2018` → `handleRunAll`). P1.

**Fix:** a task before T10 that mounts the gate at App root; give the
Pipeline pane's not-built state an Initialize action routed through
`handleBuild` so the gate runs; move the snippet into Settings › Connect
and a first-run card; add a calm-state drawer entry. → `/impeccable onboard`

### 3.6 Also verified (P1–P2): accessibility edges

200% zoom on the 1600px target drops into T0, which §3.5 says "nobody
should polish", with the 320px pinned floor leaving ~60px of scroll (WCAG
1.4.10); Esc with the ops panel open depends on listener registration
order; F6 needs Fn on default macOS; Cmd+1–9 collides with browser tab
switching; badges and band labels have no 4.5:1 commitment. One refuter
rated this P2 (the top monitor tasks stay usable when zoomed).
→ `/impeccable adapt`

---

## 4. Progress reconciliation

| Item | State |
|---|---|
| R1–R6, reorientation, the 09-08 decisions | Done |
| D1a — row indicators, operations panel, Amendment A1 toggles | **Shipped 2026-09-11** (`42de36d2`…`50e4a85c`) |
| Collapsed sidebar keeps the project list; `sidebarCollapsed` persisted | Shipped `37e98267` (half of S1c) |
| Auto-run single authority (Serve = MCP exposure only) | **Shipped 2026-09-16** — supersedes Phase 148's Serve/Build split for this phase |
| Archeology launch → waves → freeze badge; blueprints panel | Shipped (`c9bb5548`, `2a12a97c`, `8a2e36be`, `09d9e4cc`); blueprints landed **un-gated**, breaking S7 |
| D1b spec | Rev 1 (27/40) → Rev 2 |
| D1b plan T0 | Merge done (`5864bc6e`); npm install, baselines, boot check **not done**; completion record on the branch only |
| D1b T1–T18 | Not started |
| S2 chrome, S3 sidebar, S4 Compact | **Never written** |
| Phase 148 S0 (Pause All backend) | Never built; the 09-08 merge gate that waited on its review was never lifted |
| Phase 145 M5 handover | `resolveRow` rule met (M1); strip rule added `327e2cf8`; queue/I4, control bar, Compact resolver: open |

**Coverage:** 49 obligations — 4 covered, 3 superseded, 23 partial, 19 gap.
Everything outside the grid is open: Compact, chrome, the M5 queue/I4,
Pause All, the agent signal, onboarding, the Tauri shell, the
three-graph-renderer question, render profiling.

**Rev 1 → Rev 2 closure** (against the decision log's list of Rev 1 P1s):
band glance-ability — closed (strips, peek); rail truth hardening — closed
in spec, two new gaps (banners occlude the rail; no daemon-down branch);
naming table — partial (T2 drops the Atlas rename; Scope/Coverage/Scope
persists); devOnly-state errors — re-opened by the plan (T2 on blueprints);
Agent placeholder — open, deferred not designed.

---

## 5. Per-task readiness

| Verdict | Task | Why |
|---|---|---|
| Finish | T0 | npm install, six baselines, boot check; land `a4fe5ee9` on main |
| Revise | T1 | Target (not "today") default visibility; name the third test file; expect `agent-scope`/`watch` drops |
| Revise | T2 | Add the Atlas rename; do not gate live blueprints wiring; defer the opportunities un-gate and renames to the cutover; decide the five killed un-gated panels |
| Revise | T3 | Repair `DesignSystem.stories` |
| Go | T4, T5 | Pure new primitives |
| Revise + S2 | T6 | `ProjectTabs` is live; rewrite `AppShell.test.tsx`; header composition depends on S2 |
| **Blocked** | T7 | Needs S2: header rows, banner stack, daemon-down headline, one `pipelineHeadline()` |
| Revise | T8 | Today's strip amendment; waves vs stage rows (waves render above, not instead); enum at `state_machine.py:164-174`; RECOVERING deleted by DEC-6 |
| Revise | T9 | Containment re-anchors non-portaled fixed popovers (freeze-badge popover, Opportunities backdrops, BugReportModal); Tauri default 1200×800 lands at T1 |
| Revise | T10 | Rehome status controls + gate, merge `results`, rehome the snippet, repair the docs site + stories, `<main>` lives in `AppShell.tsx:64` |
| Revise | T11 | Esc machine must model the ops panel explicitly; one `useFocusLayers` path |
| **Blocked** | T12 | Collides with uncommitted DEC-8 work; add the rollback incident class to the drawer routing |
| Revise | T13 | Also fix `.agents/skills/playwright-smoke` and both `uat-orchestrator` SKILL copies |
| Go, move earlier | T14 | Measure before T9 ships the boundaries |
| Revise | T15 | Renumber I17+; drop or build the pill |
| Revise | T16 | Exclude the guard test from the final grep |
| Move earlier | T17 | Stories first, per the 2026-09-08 S8 decision |
| Revise | T18 | Update the public dashboard docs page (`websites/apps/docs/src/app/dashboard/page.tsx:65-97`) |

---

## 6. Recommended path (pending Eric's decision)

1. Write **S2 chrome** and **S4 Compact** as one-page specs; S4 is the truth
   contract (fresh · running · agent · alerts) and Standard expands it.
2. Refresh the plan (§5): re-anchor, I17+, ownership table, T0 finished,
   the four §3 fixes folded in.
3. Build T3–T9 primitives as Storybook stories first, then run a **visual**
   impeccable critique on them in dark, light and reduced-motion, with the
   daemon down and with real data.
4. Execute T10 onward.

Open decisions for Eric: sequencing (above), the Agent pane (§3.4), Search
(§3.3), and the 09-08 merge gate (§4).
