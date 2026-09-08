# R3 Findings — Task Model / Jobs To Be Done

**Brief:** R3_task-model-jtbd.md
**Author:** R3 research agent
**Date:** 2026-09-04
**Baseline:** 00_EVIDENCE_baseline.md (read first, not re-derived)

---

## How to read this document

Section 1 is the ranked task list — the primary deliverable. Sections 2–4
are analytical views over that same list (mode matrix, frequency × urgency
partition, Compact hypothesis verdict). Section 5 names feature gaps the
layout cannot solve. Section 6 is provenance.

**Observation vs. recommendation is separated.** Tasks and their
attributes (frequency, urgency, answer quality) are observations
traceable to a source. The partition into monitor / explore / settings
(§3) and the Compact verdict (§4) are recommendations — `D1` may
disagree with them without discarding the task list underneath.

**Provenance labels** appear on every task and in §6:
- **[O]** observed — a real session produced this question (dogfood
  note, FINDING doc, smoke assertion, support ticket)
- **[S]** stated — a commit message, phase doc, or marketing page
  claims this is a job
- **[I]** inferred — no direct evidence, but derived from structural
  facts (e.g. an MCP tool exists with no dashboard equivalent)

---

## 1. The ranked task list

Ordered by frequency × urgency. Frequency and urgency are situational
(see §2); the rank below uses the **highest-urgency situation** each
task appears in, weighted by how often that situation occurs.

### Tier 1 — per-session, high urgency

| # | Question (user's words) | Trigger | Freq | Urgency | Currently answered by | Answer quality today | Time-to-answer | Prov |
|---|---|---|---|---|---|---|---|---|
| T1 | "Is the pipeline running, and which stage is it on?" | Sat down to work; opened dashboard to check build progress; or glanced to see if auto-update is happening | per-session | ambient → deliberate → incident | `trace-pipeline` (Graph Enrichment), `SidebarPipelineQueue` | **requires cross-panel synthesis; frequently incorrect** — 7 of 17 Phase 145 findings are this question answered wrong (multiple stages showing running simultaneously, spinner vs. pending vs. active disagreement across three surfaces) | glance (when working) / multi-step (when desynced) | [O] |
| T2 | "Is my index fresh? Did my edits get picked up?" | About to trust agent context; or just saved files and want to confirm the watcher saw them | per-session | deliberate | `status` (Knowledge Status), `graph-structure` (Graph Scope), atlas stale badges | **requires cross-panel synthesis; sometimes wrong** — `status` and `graph-structure` give opposite answers adjacent on screen (evidence §3.2); atlas shows "Stale" immediately after a successful rebuild (136 Part11); changeset swallowed edits with no UI signal (145 finding 2i) | glance → scroll (cross-panel) | [O] |
| T4 | "Is this stage actually complete? What does 'Not run' mean?" | Looking at pipeline panel after a run; rows show "Not run" or spinners | per-session (during/after build) | deliberate | `trace-pipeline` stage rows | **incorrectly** — API says completed, UI shows spinners/"Not run" (145 finding 9.3-28/31); Immune System row gates on `!!(antibodiesStatus?.count)` so a zero-derivable run renders "Not run" (145 finding 2n) | glance (when working) / cross-panel (when desynced) | [O] |
| T5 | "Is the progress percentage accurate?" | Watching a progress bar during a build | per-session (during build) | deliberate | `trace-pipeline` progress bars, `graph-structure` coverage chips | **incorrectly** — 5501% coverage chip (145 finding 9.3-32); progress bar regresses and exceeds 100% (145 finding 2j); smoke invariant I15 asserts ≤100% | glance | [O] |
| T7 | "Find code by meaning — semantic search" | Investigating a question; want to find code/docs by what they do, not by string | per-session (investigation mode) | deliberate | `search` panel — **`visible: false` by default** | **direct (when opened), but the panel is invisible on first run** — the product's headline capability is hidden behind a panel picker click | click to enable → type → read | [O]+[S] |
| T8 | "What is the shape of this codebase? Orient me." | Opening a project for the first time; or returning after time away | per-session (first open) / weekly (context switch) | deliberate | `atlas` panel (visible) | **direct (atlas), but no integrated "starting context" view** — the agent gets hub files + module summaries + focus areas + immune alerts in one `prep()` call; the human must open separate panels | glance at atlas | [O]+[S] |

### Tier 2 — per-session, ambient (the monitor questions)

| # | Question (user's words) | Trigger | Freq | Urgency | Currently answered by | Answer quality today | Time-to-answer | Prov |
|---|---|---|---|---|---|---|---|---|
| T12 | "Is my agent connected and getting good context?" | Agent is working in the IDE; user glances at dashboard to confirm the pipeline feeding it is healthy | per-session (ambient) | ambient glance | **NOT ANSWERED** — no observations panel, no "what did my agent receive" view, no agent-connection status. The agent gets `prep()` with freshness envelope + immune alerts; the human sees none of that | not at all | N/A | [I] |
| T15 | "Is my LLM endpoint connected and healthy?" | During a build (are the models responding?) or at setup | weekly (setup) → per-session (ambient during builds) | ambient glance (during build) | Sidebar AI Gateway widget (replaced sunset `llm-status` panel) | **direct (connection status), but concurrency/capacity issues not surfaced** — 145 finding 2k (only 2-4 of 10 configured slots), 136 Part14 (swarm silently capped at 5) | glance at sidebar | [O] |

### Tier 3 — rare, incident urgency (the "something is wrong" questions)

| # | Question (user's words) | Trigger | Freq | Urgency | Currently answered by | Answer quality today | Time-to-answer | Prov |
|---|---|---|---|---|---|---|---|---|
| T6 | "Why did it stall, hang, or stop mid-run?" | Pipeline appears frozen; no progress; dashboard tab locked up | rare | incident | `SidebarPipelineQueue`, AI Gateway, `trace-pipeline`, `log-console` | **requires cross-panel synthesis; often not at all** — daemon stall freezes the entire dashboard (145 finding 2m); barrier stuck on failed finalize with no clear indicator (145 finding 2l); smoke asserts barrier indicator must appear | multi-step | [O] |
| T3 | "Did my manual click (Rebuild/Update/Exclusive) actually do anything?" | Clicked Rebuild or Update; nothing seems to have happened | rare (only when watcher misses / troubleshooting) | incident | `build` panel (devOnly), `graph-structure` Update button, sidebar queue | **not at all** — 145 finding 2v (no feedback, timestamp doesn't advance, no error toast), 2u (non-deterministic hang cluster), 2p (no queue badge for second project) | multi-step (and often fails silently) | [O] |
| T20 | "Show me daemon logs — I need to debug a failure" | Build failed; something is stuck; need raw output | rare | incident | `log-console` panel (visible, collapsed) | **direct (log stream)** — the one task this panel does well | glance (uncollapse) | [O]+[S] |

### Tier 4 — weekly, deliberate (the explore questions)

| # | Question (user's words) | Trigger | Freq | Urgency | Currently answered by | Answer quality today | Time-to-answer | Prov |
|---|---|---|---|---|---|---|---|---|
| T10 | "What is structurally unhealthy? What tech debt exists?" | Planning a refactor; or curious about codebase health | weekly | deliberate | `audit` panel (visible) | **direct (audit findings), but SARIF enrichment and antibodies are agent-only** — `prep_audit` can ingest external lint results and list immune defenses; the dashboard cannot | glance at audit | [O]+[S] |
| T11 | "What are the design decisions / rationale behind this code?" | New to a codebase area; or reviewing an architectural choice | weekly | deliberate | `concepts` panel (visible) | **direct (concepts), but `as_of`/`supersede`/`doc_links` are agent-only** — the human panel can approve/archive/answer but cannot time-travel or supersede | glance at concepts | [O]+[S] |
| T9 | "What breaks if I change this file?" (blast radius) | About to edit a hub file; or reviewing a PR's impact | weekly / per-PR | deliberate | `trace` panel — **`visible: false` by default** | **requires manual traversal, no one-shot summary** — the agent gets a compressed blast-radius report from `prep_impact`; the human must click through the graph | click to enable → search node → click neighbors | [O]+[S] |
| T14 | "Which files are in my knowledge scope? Adjust weights/exclusions." | Search returned irrelevant results; or adding a new directory | weekly / rare | deliberate | `file-tree` panel (visible) | **direct** — one of the panels that works as intended | glance → click | [O]+[S] |
| T16 | "How much token budget have I used?" | During a long build; or checking if budget is exhausted | per-session (during build) | deliberate | `token-budget` panel — **`visible: false` by default** | **direct (when opened)** | click to enable → glance | [S] |
| T17 | "Show me immune system alerts / antibodies" | Want to see what architectural rules are being enforced | weekly / rare | deliberate | **NOT ANSWERED** — no antibodies panel; only a pipeline stage chip that says "Not run" (145 finding 2n) | not at all | N/A | [I]+[S] |

### Tier 5 — rare / once, deliberate (the settings questions)

| # | Question (user's words) | Trigger | Freq | Urgency | Currently answered by | Answer quality today | Time-to-answer | Prov |
|---|---|---|---|---|---|---|---|---|
| T13 | "Configure MCP / connect my IDE" | First setup; or adding a new client | once / rare | deliberate | `mcp-snippet` panel (visible, collapsed) | **direct** | glance (uncollapse) | [O]+[S] |
| T19 | "Onboard — what does this product do? How do I start?" | First run | once | deliberate | `usage-guide` panel — **`visible: false` by default** | **direct (when opened), but hidden on first run** | click to enable | [S] |
| T18 | "Manage projects — register, update path, remove" | Project path moved; or cleaning up | rare | deliberate | Sidebar `ProjectList` (partial) | **partially** — list/select/star works; register/remove/path-update are CLI-only | sidebar (partial) / CLI (full) | [O]+[S] |

---

## 2. Mode matrix — task × situation

Six situational modes (per brief §4.3). For each: which tasks are live,
and the **minimum set that must be on screen**.

### 2.1 First run — no index, nothing built

| Live tasks | On screen? |
|---|---|
| T19 (onboard) | **NO** — `usage-guide` is `visible: false` |
| T13 (configure MCP) | yes — `mcp-snippet` collapsed strip |
| T8 (orient — atlas) | yes — `atlas` visible, but empty until built |
| T2 (is it building?) | partially — `status` visible, but `build` panel is devOnly |

**Minimum on-screen set:** onboarding guide, MCP snippet, build trigger +
progress, atlas (empty state). Currently: onboarding is hidden, build
trigger is devOnly. **This mode is broken.**

> **Note (brief §4.3):** Cold start was not observed in the baseline
> (evidence §8). This analysis is **[I] inferred** from panel visibility
> flags and the troubleshooting doc's "Index Not Built" entry.

### 2.2 Steady state — index built, agent using it, user mostly not looking

This is the **Compact** case.

| Live tasks | On screen? |
|---|---|
| T2 (is index fresh?) | yes — `status`, but contradicts `graph-structure` |
| T12 (is my agent connected?) | **NO** — no surface for this |
| T1 (is pipeline running? — ambient) | yes — `trace-pipeline` visible |
| T15 (is LLM healthy? — ambient) | yes — sidebar widget |

**Minimum on-screen set:** freshness indicator (single, non-contradictory),
agent-connection status, pipeline running/idle state, LLM health.
Currently: freshness is contradictory, agent-connection doesn't exist.

### 2.3 Active build — pipeline running, user watching

This is the situation the **current default layout is optimized for**.

| Live tasks | On screen? |
|---|---|
| T1 (which stage?) | yes — `trace-pipeline` |
| T4 (stage complete?) | yes — but frequently wrong |
| T5 (progress accurate?) | yes — but frequently wrong |
| T16 (token budget?) | **NO** — `token-budget` hidden |
| T6 (stall detection) | partially — queue widget, but no barrier indicator |
| T15 (LLM capacity?) | partially — sidebar, but concurrency issues not surfaced |

**Minimum on-screen set:** pipeline stage view (accurate), progress
(accurate, ≤100%), token budget, LLM activity/capacity, barrier/stall
indicator. Currently: progress is unreliable, token budget hidden,
barrier indicator missing.

### 2.4 Investigation — "why did my agent get bad context?"

This is the **Standard / explore** case.

| Live tasks | On screen? |
|---|---|
| T7 (semantic search) | **NO** — `search` hidden |
| T8 (atlas / orient) | yes — `atlas` visible |
| T9 (blast radius) | **NO** — `trace` hidden |
| T10 (audit) | yes — `audit` visible |
| T11 (concepts) | yes — `concepts` visible |
| T17 (antibodies) | **NO** — no panel |

**Minimum on-screen set:** search, atlas, trace/impact, audit, concepts,
antibodies. Currently: search and trace are hidden, antibodies don't
exist. **The explore surface is mostly invisible by default.**

### 2.5 Incident — something is stuck, failed, or contradictory

| Live tasks | On screen? |
|---|---|
| T6 (why stalled?) | partially — requires cross-panel synthesis |
| T3 (did my click work?) | **NO** — no action feedback |
| T20 (logs) | yes — `log-console` collapsed |
| T1 (pipeline state) | yes — but may be frozen (145 finding 2m) |
| T15 (LLM status) | yes — sidebar |

**Minimum on-screen set:** logs, pipeline state, queue, LLM status,
explicit error/barrier indicators, action feedback. Currently: action
feedback doesn't exist, barrier indicators missing, dashboard can freeze
entirely during daemon stall.

### 2.6 Configuration — rare, deliberate, mostly in Settings

| Live tasks | On screen? |
|---|---|
| T14 (scope/weights) | yes — `file-tree` |
| T15 (LLM setup) | yes — sidebar / settings |
| T13 (MCP config) | yes — `mcp-snippet` |
| T16 (token budget config) | **NO** — `token-budget` hidden |
| T18 (project CRUD) | partial — sidebar list only |

**Minimum on-screen set:** already mostly in Settings overlay. The
dashboard panels for these are redundant with Settings except `file-tree`
(which is interactive in a way Settings isn't).

---

## 3. Frequency × urgency partition

```
                        HIGH URGENCY (incident / ambient)
                        ↑
                        │
   per-session ─────────┤── T1 ●  T2 ●  T4 ●  T5 ●
                        │   T7 ○  T8 ○  T12 ✕  T15 ●
                        │
   weekly ──────────────┤── T10 ○  T11 ○  T9 ○
                        │   T14 ○  T16 ○  T17 ✕
                        │
   rare ────────────────┤── T6 ●  T3 ●  T20 ●
                        │   T18 ○
                        │
   once ────────────────┤── T13 ○  T19 ○
                        │
                        └──────────────────────────→
                         LOW DELIBERATION    HIGH DELIBERATION

   ● = currently answered (partly or fully)
   ○ = answered but hidden by default
   ✕ = not answered at all (feature gap)
```

### Partition

| Surface | Tasks | Rationale |
|---|---|---|
| **Monitor (Compact)** | T1, T2, T4, T5, T12, T15 | High frequency, low-to-moderate deliberation. Answerable at a glance — *if* the data is accurate and non-contradictory. |
| **Explore (Standard)** | T7, T8, T9, T10, T11, T17 | Lower frequency, high deliberation. The user is investigating, not monitoring. |
| **Settings** | T13, T14, T16, T18, T19 | Rare, deliberate configuration. Already mostly in the Settings overlay. |
| **Incident (overlay)** | T3, T6, T20 | Rare, but when triggered, the user needs logs + pipeline state + error indicators immediately. Not a separate surface — an expansion of Monitor that reveals detail on demand. |

### Awkward cases — the genuinely hard placement decisions

These are the tasks `D1` needs to resolve explicitly:

1. **T16 (token budget)** — per-session during builds (monitor-ish) but
   also a configuration setting (settings-ish). It's a live meter that
   you also configure. **Recommendation:** show the meter in Monitor
   during active builds; keep the config in Settings. Currently it's
   hidden entirely.

2. **T20 (daemon logs)** — rare but incident-urgent. Too noisy for
   ambient Monitor. Not investigative enough for Explore. Not
   configurable enough for Settings. It's an **incident tool** that
   should expand on demand, not occupy permanent space. Currently it
   ships as a collapsed 808px full-width strip — the worst possible
   placement (always visible, never useful until it is, and then it's
   too small).

3. **T3 (did my click do anything?)** — this is not a surface placement
   question; it's a **UX feedback gap**. The fix is not a panel, it's
   making every manual action (Rebuild, Update, Exclusive toggle)
   produce an immediate, visible confirmation or error. `D1` should not
   try to lay out a panel for this — it should specify an action-feedback
   pattern.

4. **T10 (audit) and T11 (concepts)** — weekly, high-deliberation, clearly
   Explore. They are currently **visible by default** while T7 (search)
   and T9 (trace) are hidden. This is exactly backwards relative to
   frequency. The current default layout optimizes for "watch a build"
   (active-build mode) and surfaces the explore-surface panels, while
   hiding the explore-surface's primary tool (search).

5. **T15 (LLM status)** — lives in the sidebar widget, not in the panel
   grid. It's both monitor (ambient during builds) and settings (setup).
   The sidebar is the right home for the monitor version; the full
   settings version is in the Settings overlay. The sunset `llm-status`
   panel is redundant. **But** the sidebar widget doesn't surface
   concurrency/capacity problems (145 finding 2k, 136 Part14), which is
   the question users actually need answered during builds.

6. **T1 (pipeline running/which stage)** — this is the single most
   important task, and it straddles Monitor (ambient "is it running?")
   and Explore ("which stage, how far, is it accurate?"). The current
   `trace-pipeline` panel tries to be both and serves neither well: too
   dense for a glance, too unreliable for investigation. **This is the
   central design problem for D1:** the same question has a monitor
   answer (one-line status) and an explore answer (15-stage detail), and
   they need different treatments.

---

## 4. Compact hypothesis verdict

**The README asserts Compact answers three questions:**
1. Is it fresh?
2. Is it running?
3. Is anything broken?

### Verdict: **amended** — two confirmed, one reframed, one missing

| README claim | Task | Verdict | Reasoning |
|---|---|---|---|
| "Is it fresh?" | T2 | **Confirmed** | Per-session, deliberate, top-2 by frequency. Every dogfood session and half the Phase 145 findings touch this. |
| "Is it running?" | T1 | **Confirmed** | #1 by frequency × urgency. The most-asked question in the evidence base. |
| "Is anything broken?" | T6 | **Reframed** | The question is right but the frequency is wrong. "Is anything broken" is not an ambient monitor question — it's **incident-triggered**. The monitor surface should *alert* when something breaks, but "is anything broken" is not something you glance at every 30 seconds. The monitor version of this question is: "are there any active alerts right now?" — a binary, not an investigation. |
| *(missing)* | T12 | **Added** | "Is my agent connected and getting good context?" is per-session, ambient, and currently **not answered at all**. This is the steady-state question par excellence: the user is not looking at the dashboard, the agent is working, and the user needs ambient confidence that the pipeline feeding the agent is healthy. This is a stronger Compact candidate than "is anything broken." |

### The amended Compact question set

1. **Is it fresh?** (T2) — confirmed
2. **Is it running?** (T1) — confirmed
3. **Is my agent connected and getting good context?** (T12) — **added**
4. **Are there any active alerts?** (T6 reframed) — incident alerts, not ambient investigation

### Why the amendment matters

The README's three questions describe a **pipeline operator's** monitor
— someone watching a build. But the steady-state user (the stated
Compact case) is not watching a build; they're letting an agent work.
For that user, "is my agent getting good context?" is the ambient
question, and "is anything broken?" is an alert that interrupts the
ambient calm only when something actually breaks.

If Compact is designed around the pipeline-operator's three questions,
it will be a squeezed Standard — exactly what the README says it
shouldn't be. If it's designed around the amended four, it becomes a
genuine monitor surface for the agent-supervision use case.

---

## 5. Unanswered questions — feature gaps

These are tasks the product should serve and currently **cannot at all**.
`D1` should not try to lay these out — they need to be built first.

| # | Gap | Evidence | Severity |
|---|---|---|---|
| G1 | **No Observations / agent-memory panel** — `prep_observe` is a persistent, file-anchored, cross-session note store. Agents can write notes that shape future agent behavior. The human cannot see them. Marketing promises "Persistent Agent Memory." | MCP surface analysis; marketing `FeatureBlocks.tsx:212-216`; no panel in registry | **Critical** — supervision blind spot. An agent can persist decisions the human can't audit. |
| G2 | **No Immune System / Antibodies panel** — `prep_audit action='antibodies'` lists immune defenses. Marketing has a dedicated `/immune-system` page. The dashboard has only a pipeline stage chip that says "Not run." | MCP surface; marketing `immune-system/page.tsx`; 145 finding 2n | **High** — marketed feature with no UI. |
| G3 | **No action feedback** — manual Rebuild/Update/Exclusive clicks produce no confirmation, no error toast, no queue badge. The user cannot tell if their action registered. | 145 findings 2v, 2u, 2p, hold-leak | **High** — silent failure is the worst UX. Not a panel; a pattern. |
| G4 | **No project CRUD in dashboard** — register, update path, remove projects are CLI-only. Troubleshooting has four entries for project management problems. | Troubleshooting `PROJECT_NOT_FOUND`, `PROJECT_ALREADY_EXISTS`, `PROJECT_PATH_MISSING`, `PROJECT_SELECTION_AMBIGUOUS` | **Medium** — rare but forces context switch to CLI. |
| G5 | **No SARIF / lint enrichment surface** — `prep_audit` can ingest external lint findings and return them enriched. The dashboard Audit panel shows internal findings only. | MCP surface; marketing `FeatureBlocks.tsx:157-161` | **Medium** — marketed capability, no UI. |
| G6 | **No compression / performance metrics** — marketing claims "20× structural compression" and "<100ms search latency." Neither is surfaced. | Marketing `page.tsx:219-232`; no panel | **Low** — marketing claim, not a core task. |
| G7 | **No role-aware context UI** — marketing promises "Role-Aware Context." The dashboard has only a dev-only toggle. | Marketing `FeatureBlocks.tsx:164-168`; dev toggle in Settings | **Low** — niche feature. |
| G8 | **No "what did my agent receive" view** — the agent gets an integrated `prep()` response (hub files, modules, focus areas, immune alerts, freshness envelope). The human cannot see what the agent was told. | MCP surface analysis; 136 Part06 | **High** — the supervision gap. Related to G1 but broader: it's not just observations, it's the entire context payload. |

---

## 6. Evidence provenance

### 6.1 Source inventory

| Source | Type | Reliability | Used for |
|---|---|---|---|
| Phase 145 `FINDING_*` docs (17 files) | Dogfood — observed sessions | **Highest** — real sessions, reproduced symptoms | T1, T2, T3, T4, T5, T6, T15, T20 |
| Phase 136 Part READMEs (14 parts) | Dogfood — observed sessions | **High** — real sessions, but some are MCP-tool issues not dashboard issues | T2, T8, T10, T11, T15; context for T12 |
| Phase 149 README | Dogfood — observed session | **High** — real session, but failure was in `prep_search` ranking, not dashboard | T7, T8 (search/atlas quality) |
| `tools/playwright_smoke.py` + `tools/phase145_uat/invariants.py` | Smoke/UAT — asserted invariants | **High** — encodes what someone thought was worth asserting | T1, T3, T4, T5, T6 |
| `uat-orchestrator` / `pipeline-testing` skills | Skills — encoded operational knowledge | **Medium-high** — codified practice, not direct observation | T1, T6 (failure modes F-66/67/69/75/76/78) |
| `panelRegistry.ts` + `layout.ts` | Source — structural facts | **High** — mechanical truth | Panel visibility, contradictions |
| Panel git history (pickaxe) | Git — stated reasons | **Medium** — commit messages are task claims, not verified usage | T7, T8, T10, T11, T13, T19 (stated reasons) |
| `mcp_tools.py` + `AGENTS.md` | Source — agent tool surface | **High** — mechanical truth | T12, T17, G1, G5, G8 (divergence analysis) |
| Marketing pages (`page.tsx`, `FeatureBlocks.tsx`, `immune-system/`) | Marketing — promises | **Medium** — claims, not verified usage | T13, T17, G1, G2, G5, G6, G7 |
| `docs/TROUBLESHOOTING.md` | Support — what goes wrong | **Medium-high** — real problems users hit | T2, T13, T14, T18, T20 |

### 6.2 Per-task provenance

| Task | Primary evidence | Provenance label | Confidence |
|---|---|---|---|
| T1 | 145 findings 2r/2s/2m/2p/2v/2u/2k; smoke I1/I13 + 4 desync classes; 136 Part13 | [O] | **High** — 7 independent findings + 6 smoke assertions |
| T2 | 145 findings 2q/2i/2o/2p/2s/2t/2u; 136 Part06/Part11; evidence §3.2; marketing "Always-Fresh Index" | [O] | **High** — 7 findings + 2 dogfood parts + live measurement |
| T3 | 145 findings 2u/2p/2v/hold-leak; smoke forced-build assertion + Danger Zone scope | [O] | **High** — 4 findings + 2 smoke assertions |
| T4 | 145 findings 2n/2l/9.3-28/31; smoke I3/I14 | [O] | **High** — 3 findings + 2 smoke assertions |
| T5 | 145 findings 2j/2o/9.3-32/2t; smoke I15 | [O] | **High** — 4 findings + 1 smoke assertion |
| T6 | 145 findings 2m/2k/2l/2s/2v/hold-leak; smoke barrier assertion; 136 Part14; pipeline-testing F-66/67/69/75/76/78 | [O] | **High** — 6 findings + smoke + skill |
| T7 | Panel registry (`search` visible:false); 136 Part01/Part04; 149 README; marketing "Run prep before grep" | [O]+[S] | **High** — hidden by default is a structural fact; search quality issues observed |
| T8 | Panel registry (`atlas` visible); 136 Part03/Part05/Part11; MCP `prep()` analysis; marketing "Atlas Routing" | [O]+[S] | **High** — observed atlas staleness + structural divergence from MCP |
| T9 | Panel registry (`trace` visible:false); MCP `prep_impact` analysis; 136 Part02; marketing "blast radius" | [O]+[S] | **Medium** — hidden by default is structural; blast-radius quality issue observed in MCP not dashboard |
| T10 | Panel registry (`audit` visible); MCP `prep_audit` analysis; 136 Part10; marketing "Audit Enrichment" | [O]+[S] | **Medium** — panel exists and works; gap is SARIF enrichment (agent-only) |
| T11 | Panel registry (`concepts` visible); MCP `prep_concepts` analysis; 136 Part09; marketing "Concept System" | [O]+[S] | **Medium** — panel exists; gap is `as_of`/`supersede` (agent-only) |
| T12 | MCP `prep_observe` analysis (no panel); marketing "Persistent Agent Memory"; 136 Part06 (freshness envelope); structural inference from agent-vs-human divergence | [I] | **Medium** — no direct observation of a user asking this, but the divergence is structural and the marketing promise is explicit |
| T13 | Panel registry (`mcp-snippet` visible collapsed); marketing "Native MCP Server"; troubleshooting "MCP Tools Not Appearing" | [O]+[S] | **High** — panel exists, marketing promises it, troubleshooting confirms real usage |
| T14 | Panel registry (`file-tree` visible); marketing "Path Weights"; troubleshooting "File Not Included"/"File Excluded"/"File Too Large" | [O]+[S] | **High** — panel exists, 3 troubleshooting entries |
| T15 | Sidebar AI Gateway widget; 145 finding 2k; 136 Part13/Part14; marketing "Any LLM"; troubleshooting "Ollama Not Available" | [O] | **High** — 3 findings + 2 dogfood parts + troubleshooting |
| T16 | Panel registry (`token-budget` visible:false); marketing "budget-aware chunking" | [S] | **Low** — no observed usage; hidden by default; marketing claim only |
| T17 | MCP `prep_audit action='antibodies'` (no panel); marketing `/immune-system/` page; 145 finding 2n | [I]+[S] | **Medium** — no panel is structural; marketing page is explicit; 2n shows the stage chip is broken |
| T18 | Sidebar `ProjectList`; troubleshooting 4 project-management entries | [O]+[S] | **Medium** — sidebar partial; troubleshooting confirms real problems |
| T19 | Panel registry (`usage-guide` visible:false); first-run inference | [S] | **Low** — inferred from visibility flag; cold start not observed (evidence §8) |
| T20 | Panel registry (`log-console` visible collapsed); troubleshooting "Build Failed"/"Enable Debug Logging" | [O]+[S] | **High** — panel exists, troubleshooting confirms real usage |

### 6.3 What we do not have

**No telemetry.** There is no instrumentation recording which panels users
open, how long they look at them, or what they click. Every frequency
claim in this document is **inferred from the evidence types above** —
dogfood session counts, finding counts, smoke assertion counts — not
from usage analytics. The ranking reflects "how often this question
appeared in the evidence base," which is a proxy for real frequency but
not a measurement of it.

**No human user research.** No users were interviewed. The "user's
words" in the task list are paraphrased from finding doc symptom
sections and commit messages, not from interviews.

**No cold-start observation.** Evidence §8 flags this. First-run mode
(§2.1) is inferred from panel visibility flags and troubleshooting docs,
not observed.

**Single-project bias.** All live evidence is from one large project
(2,191 files). Small-project and multi-project behavior is unverified,
though 145 findings 2p and 2k touch multi-project issues.


---

## Reviewer feedback — 2026-09-04, appended post-run

**From:** the phase's coordinating session. **Appended after this document
was written. Nothing above has been edited or removed.**

### Why this section exists

You ran between roughly 03:04 and 03:11 while the briefs were being
revised underneath you. Two changes landed during or after your run that
you could not have seen. Neither invalidates this document, but both
change how `D1` should read parts of it.

**1. Three decisions were made (README decision log, 2026-09-04):**

- **Free-form drag-and-drop arrangement: removed.**
- **Per-user layout persistence: removed.**
- **Compact = a small window shape for the desktop app**, carrying a
  reduced information set. The VS Code panel (~320px) is *interesting,
  not decided* — `D1` probes it, does not design it.

**2. The hidden panels are unfinished work, not a product signal.**
Eric, verbatim:

> *"hidden panels are things I didn't ask for, half built ideas and
> partial plans eventually rolled into other plans, none are prepared
> for users and are behind the dev build."*

So the 19 non-default panels are development residue — speculative
features and superseded partial plans. Their absence from the
hand-tuned layout (`00b`) says **nothing** about user need in either
direction. See `00b` §3.3 (rewritten) and `00_EVIDENCE` §1.3 (new).

**Correction to the "behind the dev build" half:** it holds for only
**8** of the 19. The other **11 appear in an ordinary user's panel
picker** — `usage-guide`, `search`, `context-options`, `results`,
`context-output`, `trace`, `deep-analysis`, `index-health`,
`token-budget`, `activity-heatmap`, `architecture`. That gating gap is a shipping-quality defect, independently fixable.

**Retraction — the baseline was wrong, and R2 caught it.** An earlier
version of this block claimed `activity-heatmap` also had "no content
wired" and rendered an empty panel. That is false. **All 29 registry ids
have a `panelContent` entry.** The baseline's extraction pattern missed
four panels written as ternaries
(`'activity-heatmap': props.activityData ? (…) : (…)`).
`activity-heatmap` is wired, has a real data source
(`GET /projects/{id}/activity`, fetched at `App.tsx:895`) and a proper
empty state. Retracted in `00_EVIDENCE` §1.1. **Where your document
repeated the "no content wired" claim from the baseline, it inherits
this error — please correct it.** The dev-gating gap itself stands and
is independently verified.

### Specific to R3 — T7's premise is invalidated; the task may survive

Your T7 row and §"Minimum on-screen set" treat `search` being
`visible: false` as evidence of a mistake — *"the product's headline
capability is hidden behind a panel picker click."* That inference
rests on a premise Eric has now invalidated.

The four search panels (`search`, `results`, `context-options`,
`context-output`) are not a shipped capability that was wrongly hidden.
They are **unfinished work that was never prepared for users**. They
were never evaluated, so their hidden state is not a product judgement
and not a usability failure — it is an incomplete feature that was
correctly left off (albeit, per `00_EVIDENCE` §1.3, incorrectly left
ungated).

**What this does and does not change:**

- **Invalidated:** "search is hidden" as evidence that the current
  dashboard makes a mistake. Please retire that framing wherever it
  appears — T7, the mode matrix, and the §"hiding the explore-surface's
  primary tool" line.
- **Possibly still valid:** that semantic search is a real human task
  worth serving. Your evidence for T7 cited marketing ("Run prep before
  grep"), Phase 136 Part01/Part04, and the Phase 149 dogfood session —
  none of which depend on the panel's visibility. **If that evidence
  stands on its own, T7 stands.**

Please rework T7 to the forward-looking question the brief now asks
(`R3` §4.5, rewritten): *should the redesigned dashboard have search at
all — built properly — or is search the MCP surface's job, with the
dashboard existing to monitor the thing that feeds the agent?* Note your
own finding that the Phase 149 failure was in `prep_search` **ranking**,
not in the dashboard, is evidence *toward* the MCP-surface answer.

"Yes, but a different search than the one that was half-built" remains a
legitimate and possibly correct verdict.

### Content review — 2026-09-04

**Verdict: accept, with the T7 rework noted above still required.**

**Your Compact amendment is the most valuable single finding in the
research set, and I think it is correct.** Specifically:

- Adding **T12 — "is my agent connected and getting good context?"** as
  a first-class Compact question. Your reasoning — that the steady-state
  user is *supervising an agent*, not *watching a build* — reframes what
  the monitor surface is for. The README's original three questions were
  a pipeline operator's, and you are right that designing to them would
  produce exactly the squeezed-Standard outcome the phase is trying to
  avoid.
- Reframing **T6 from ambient to incident-triggered**. "Is anything
  broken" is an alert that interrupts calm, not a thing you glance at.
  That distinction should shape Compact's whole visual grammar.

This amendment supersedes the README's working definition. It has been
noted for `D1`; Eric will confirm.

**Also strong:** §3's "awkward cases", particularly T20 (daemon logs).
Your description of the current placement — *"always visible, never
useful until it is, and then it's too small"* — is the sharpest
articulation in the research of what is wrong with treating everything
as a panel. Note it converges with R6's slide-over drawer proposal and
R2's `keep` verdict on `log-console`; `D1` should reconcile those three
into one answer (an incident surface that expands on demand).

**Outstanding:** the T7 rework described in the feedback section above.
Your placement of T7 in Explore may well survive — your evidence for it
came from marketing and the dogfood record, not from panel visibility —
but the *justification* has to be rewritten, and the forward-looking
question answered.


**Addendum 2026-09-08 — T2's "contradicts" rests on a retracted
premise.** Your T2 row and §2.2 minimum-set line ("freshness is
contradictory") cite evidence §3.2, which has been retracted: the two
panels report different denominators by design (manual scope vs
pipeline coverage). T2's *task* stands — "is my index fresh?" is still
answered by cross-panel synthesis with ambiguous labels — but the word
"contradictory" should become "ambiguously labelled". The requirement
you derived (a single, clearly-denominated freshness indicator) is
unchanged and, if anything, sharpened.
