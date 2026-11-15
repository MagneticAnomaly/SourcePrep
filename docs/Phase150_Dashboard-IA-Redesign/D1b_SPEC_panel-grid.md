# D1b — Spec: The Paned Panel Grid

**Status:** Spec, 2026-11-06 · **Rev 2, 2026-11-07** — amended after the
critique + options round (below). Structural design, decided. The next
session builds the implementation plan from this document.
**Supersedes:** the panel-grid portion of the D1 brief's "competing options"
mandate (decision log, 2026-11-06). Sidebar (S3), chrome (S2), and Compact
(S4) specs remain separate and unchanged.
**Inputs:** the full Phase 150 research set — `00_EVIDENCE`,
`00b_EVIDENCE_hand-tuned-layout`, R2 §6–§7, R3 (task model), R4 (engine,
container queries, density), R6 (queue disposition), the 2026-09-08
reorientation — plus six decisions confirmed by Eric on 2026-11-06 and six
forks resolved through the 2026-11-07 options round.
**Visitor mode:** Operate. Scanability, glance-ability, and operational
truth outrank expression. Brand lives in precise details.

**Rev 2 provenance.** Rev 1 was critiqued by the dual-agent method
(design review + deterministic claim verification against the tree —
27/40, snapshot in `.impeccable/critique/`) and then run through an
options round: three independent design packages (Glance / Stability /
Convention philosophies), each adversarial-refuted with repo access.
Eric resolved the forks. This revision integrates the surviving
treatments, the refuters' verified corrections, and the critique's P1
fixes. Where a treatment names its package of origin, that is provenance
for the implementer, not authority — the decision log rows are the
authority. Rev 1's naming table and registry-state claims carried
factual defects caught by verification; corrected here.

---

## 0. Decisions this spec is built on

Carried from the README decision log (2026-09-04/09-08, do not re-open):

1. Free-form drag-and-drop arrangement — **removed**.
2. Per-user layout persistence (`x/y/w/h`, localStorage, `savedAt`
   reconciliation) — **removed**.
3. Compact = a reduced-information-set monitor surface — **separate spec
   (S4)**; this document does not design it.
4. Registry rule (S7): new panels land `devOnly` until placed.
5. R4's engine direction: `react-grid-layout` is replaced by **fixed CSS
   Grid + container queries** (Option B/E family).

Confirmed by Eric, 2026-11-06 (README decision log):

| # | Decision |
|---|---|
| D-a | **Whole app shell goes paned** — sidebar, header, and canvas form one continuous surface divided by rules. Rounded floating cards retire everywhere, not just in the grid. |
| D-b | **Single committed spec**, not competing options. |
| D-c | **Focus mode** replaces arrangement: any pane temporarily expands and returns. Nothing persists. Collapse/expand remains. |
| D-d | **Hybrid scroll model**: a pinned monitor band; the explore region scrolls beneath it. *(Height amended by D-h below.)* |
| D-e | **Extra columns promote the explore surface** (Atlas, Search, Impact, Architecture). |
| D-f | **Column count responds to container width** — five tiers, more columns when wide, fewer when narrow. |

Resolved through the options round, confirmed by Eric, 2026-11-07:

| # | Decision | Origin |
|---|---|---|
| D-g | **The stat rail leaves the band and becomes top chrome** — a strip directly under the app header, outside every cover layer. Focus mode fills *below* it. *(Unanimous across all three packages on chrome-survives-focus; Eric chose the top edge.)* | Glance placement; 3/3 convergence on the mechanism |
| D-h | **Band height = viewport minus chrome minus a peek allowance** — the fold reveals the Explore label + the first seated pane's header + ~1 content row. **Amends D-d's "fills the viewport height" clause** (see decision log). Peek shrinks to zero on short viewports; the 320px floor stands. | Convention |
| D-i | **Explore geometry: the pinwheel stands**, with the height grammar made explicit (rows size to their tallest member; one named canvas min-height constant for graph rows). | Convention |
| D-j | **Collapse is per-axis**: in the band (width-scarce) collapsed panes dock to a stub strip at the band's bottom edge and live panes re-template wider; in the flow region (height-scarce) the stub stays in place as a 40px accordion and content slides up. | Convention |
| D-k | **Keyboard model: Cmd/Ctrl+number pane jumps (1–9, canonical declared order), F6 cycles band landmarks, Esc peels one layer per press, number badges on pane headers.** Alt-based maps were verified infeasible on the Tauri/WKWebView target (Option+digits emit special characters). | Convention, with refuter fixes |
| D-l | **Situation cell on the rail** — one right-segment cell showing the single current headline (active alert > active build > freshness); the agent branch is specified but **does not evaluate until G1/G8 endpoints ship**, so calm-state headlines read from freshness, never from a placeholder. | Glance, with refuter fix |
| D-m | **Per-pane state strips** under every pane header — the band's glance contract, built from the real `PipelineState` enum. *(3/3 convergence.)* | All three |
| D-n | **The monitor band + rail are the incident drawer's trigger surface**; Esc peels drawer → focus → inert; band labels stay MONITOR / EXPLORE / INSIGHT / ACTIVITY (doubling as ARIA landmarks); region order stays Explore → Insight → Activity; T2 unsplit; boundaries stay 720/1080/1440/1800. *(3/3 convergence on all six.)* | All three |

---

## 1. The paned surface

### 1.1 From cards to places

The current grammar treats every panel as a movable object: rounded
corners (`rounded-lg`), a shadow to lift it off the canvas (`shadow-sm`),
and a 24px gutter so objects don't touch. That grammar was load-bearing
*for a free-form canvas* — objects need visual separation when the user
arranges them.

Arrangement is gone. Panels are no longer objects the user places; they
are **places the design assigns**. A place does not need a shadow to lift
it off a canvas — it needs a **rule to divide it from its neighbor**.

The new grammar:

- **One continuous surface.** The app shell (sidebar · canvas · any
  right-hand drawer) is one surface. Pane boundaries are 1px rules
  (`border-subtle` token — verified present in tokens *and* mapped in
  both Tailwind configs); band boundaries are the same rules plus a band
  label. Nothing floats.
- **Edge-to-edge.** The content column's outer padding goes to zero
  (today `p-6` in `AppShell` plus RGL's `containerPadding`). Rules run
  the full width and height of their region. Padding lives *inside* pane
  bodies, not around the canvas.
- **No radius, no shadow, no gutters** on panes. The existing token
  system, 14 themes, and light/dark survive untouched.
- **Rule contrast floor.** Rule-only division is the grammar, so the
  rules must never vanish: `border-subtle` must meet a stated minimum
  contrast against adjacent surfaces at 200% zoom / reduced-contrast
  settings. The implementation plan picks the number; the smoke harness
  asserts it. *(Critique finding: at low vision, hairline rules between
  same-color surfaces can disappear — the paned grammar needs this floor
  or it becomes an undifferentiated wall.)*

### 1.2 The two scroll models (D-d, amended by D-h)

```
┌────────┬──────────────────────────────────────────────────┐
│        │ app header (chrome layer — S2's surface)          │
│ sidebar├──────────────────────────────────────────────────┤
│  (S3)  │ STAT RAIL — chrome: 5 denominated stats +         │
│        │ situation cell. Survives focus, drawer, scroll.   │
│        ├───────────────────────┬──────────────────────────┤ ← 1px rules
│        │ PIPELINE              │ SCOPE                    │  MONITOR BAND
│        │ [state strip]         │ [state strip]            │  pinned; height
│        │ [internal scroll]     │ [internal scroll]        │  = viewport −
│        │ AGENT (T2+)           │                          │  chrome − peek
│        │ [state strip]         │                          │
│        ├───────────────────────┴──────────────────────────┤ ← band rule
│ ▲      │ EXPLORE band — Atlas · Search · Impact · Arch    ▲ │  SCROLL REGION
│ │      ├──────────────────────────────────────────────────┤ │  (page scrolls
│ │      │ INSIGHT band — Audit · Concepts · Opportunities  │ │  as one
│ │      ├──────────────────────────────────────────────────┤ │  document)
│ ▼      │ ACTIVITY band — heatmap, full-bleed (T0–T2)      ▼ │
└────────┴──────────────────────────────────────────────────┘
     the fold cuts through content: the Explore label + first
     pane's header + ~1 content row are always visible.
```

- **Stat rail** is chrome (D-g): directly under the app header, spanning
  the content column, bounded by rules. It is not a pane — no expand, no
  collapse, no focus. The focus layer begins *below* it. The rail is a
  named landmark region with its own tab stop.
- **Monitor band** is pinned (§3.2). Panes fill the band height and
  scroll **internally**. This is where the attention went in the
  hand-tuned layout (`00b` §3.1).
- **Scroll region** is a scrolling document of full-bleed bands.
- The scroll container is the content column *below* the rail. The
  sidebar never scrolls the page; the header and rail never scroll away.

### 1.3 Why hybrid (not full mosaic, not full document)

- **Full IDE mosaic** fails the evidence: ~10 panes competing for one
  viewport's height reproduces the starved-explore problem (`00b` §3.2)
  at every width.
- **Scrolling document** fails the other way: the monitor band scrolls
  out of view exactly when a build is running — the #1 task (T1)
  answered by a surface the user can no longer see.
- **Full-viewport band** (Rev 1's committed height) fails a third way,
  found by the options round: with the band eating every viewport
  pixel, the promoted explore surface (D-e's whole point) is 100% below
  the fold at first paint — reproducing `00b` §3.2's starved-explore
  finding *by construction*. The peek allowance (D-h) is the fix.

---

## 2. The tier system (D-f)

### 2.1 Container queries on the content column

The measure that matters is **content-column width**, not viewport width
(R4 §5.1). The content column (below the rail) is a
`container-type: inline-size` container. Container queries are confirmed
safe for the Tauri target set (R4 §5.2).

Consequences:

- Sidebar resize re-tiers the canvas live. Collapsing the sidebar to its
  64px rail (`Sidebar.tsx:86` — `w-16`) can graduate a tier by itself.
- **Containment caveat (verified):** `container-type: inline-size` makes
  the container the containing block for `position: fixed` descendants —
  today's full-screen details overlay (`ModularDashboard.tsx:317`) would
  silently re-anchor from viewport to content column the moment
  containment lands. The focus layer and incident drawer must be
  *designed* against the content column (which matches their intent) —
  this is a planned behavior change, not a bug to be surprised by.

### 2.2 The five tiers

| Tier | Content column | Cols | Typical viewport (280px sidebar, zero outer padding) | What changes |
|---|---|---|---|---|
| **T0** | < 720px | 1 | < 1000px window; VS Code webview | Degraded stack (§3.5). Route to Compact (S4). |
| **T1** | 720–1079px | 2 | 1280px laptop → 1000px | Monitor: Pipeline + Scope. Explore/insight: 2-up. |
| **T2** | 1080–1439px | 3 | 1600px desktop → 1320px — **the design target** | Monitor: Pipeline + Scope + Agent. Explore: pinwheel. Insight: 3-up. |
| **T3** | 1440–1799px | 4 | 1920px → 1640px | Explore 4-up in one row. Activity joins insight as 4th pane. |
| **T4** | ≥ 1800px | 5 (cap) | 2560px+ → 2280px | Full pane sets in single rows. **Cap: wider windows widen panes; no tier beyond T4.** |

*(Viewport column recomputed for edge-to-edge padding — Rev 1's figures
included the retired 48px outer padding.)*

### 2.3 The minimum-pane ledger (replaces the asserted ~340px floor)

Boundaries stay 720/1080/1440/1800 — but their grounding becomes
contractual, not asserted. The implementation plan includes a
**measurement pass** that files a per-pane minimum-width ledger (Scope
tree rows, Pipeline stage rows, Search query row, rail one-line minimum),
contingent on the truncation-direction fix (middle-ellipsis /
start-truncation) R4 §4.3 already recommends. The ledger is a rule: if a
pane's content changes its derived minimum, the boundary moves with it.
**Named contingency:** if the measured maximum minimum exceeds ~355px,
the T1/T2/T3 floors rise per `n × max-min + (n−1) rules` and the smoke
invariants track the new values. T2 stays unsplit either way — the
1280-rail and 1600-target land ~96px apart in content width; within-tier
widening is D-f's designed behavior, not a defect.

### 2.4 The 59% fill and 200px clip defects die structurally

- **No holes, ever.** Fixed per-tier templates; hidden panes re-flow the
  row, they do not leave a gap.
- **No horizontal overflow.** Width is measured, not assumed (R4 §1.1's
  `useState(1200)` class dies with RGL's pixel `width` prop). The
  `overflow-x` backstop still ships as defense-in-depth.

---

## 3. Band templates

### 3.1 Membership and priority

Pane membership is IA; geometry is tier. When a tier cannot seat a
band's full set, lower-priority panes **relocate to the Monitor Overflow
strip** — a labeled zone at the top of the scroll region carrying the
same band-label grammar (MONITOR, continued) — so relocated panes keep a
name, a landmark, and keyboard reach. Priority: Pipeline → Scope →
Agent. *(Rev 1 left relocated panes unlabeled above EXPLOSE — critique
minor, fixed.)*

### 3.2 Monitor band (pinned)

The band = **2–3 panes** (the rail is chrome, not band content).

| Tier | Template |
|---|---|
| T0 | **Pipeline** (fills remaining band). Scope and Agent relocate to Monitor Overflow. |
| T1 | **Pipeline \| Scope**. Agent relocates to Monitor Overflow. |
| T2+ | **Pipeline \| Scope \| Agent**. The 4th/5th columns belong to the scroll region. |

**Band height (D-h):** `viewport − app header − stat rail − peek
allowance`, floor 320px. The peek allowance is a designed constant sized
to reveal the Explore band's label + the first seated pane's header + ~1
content row (Atlas at T2+; Search at T1). The fold cuts through
content mid-pane — the standard scroll affordance, and the JetBrains
rule that pinned tool surfaces never fully occlude the work beneath. On
short viewports the floor wins and the peek shrinks to zero: less
viewport means less pinned monitor, never less explore. The allowance is
not a user control.

Pane heights: full band height, body scrolls internally. Unbounded
lists scroll in place — never "more height" as a solution (`00b` §3.5).

### 3.3 Scroll region bands

**Explore band** — order: Atlas, Search, Impact, Architecture.

| Tier | Template |
|---|---|
| T0 | 1-col stack |
| T1 | `Search \| Impact` over `Atlas (span 2)` over `Architecture (span 2)` |
| T2 | Row 1: `Atlas (2fr) \| Search (1fr)` · Row 2: `Impact (1.5fr) \| Architecture (1.5fr)` |
| T3/T4 | `Atlas \| Search \| Impact \| Architecture`; panes widen |

**Row-height grammar (D-i, made explicit):** each row sizes to the
natural height of its tallest member at that tier; fr values govern
width shares within a row only; panes stretch to their row's height
(unbounded lists absorb stretch as visible rows; fixed content pads
internally). **One named constant: `--pane-canvas-min-h`** — the
designed minimum height for graph-canvas rows (Impact, Architecture),
because canvases have no intrinsic content height and an auto-sized row
would collapse toward header height.

**Insight band** — order: Audit, Concepts, Opportunities.

| Tier | Template |
|---|---|
| T0 | 1-col stack |
| T1 | `Audit \| Concepts` over `Opportunities (span 2)` |
| T2 | `Audit \| Concepts \| Opportunities` |
| T3+ | `Audit \| Concepts \| Opportunities \| Activity` — Activity band dissolves |

**Activity band** (T0–T2 only): full-bleed heatmap band below Insight.

### 3.4 Band anatomy

- Band = small uppercase label (~28px strip, top-left) + full-bleed rule;
  panes divided by 1px rules. Labels double as ARIA landmark names and
  skip-link targets (§8).
- Document reads: MONITOR (pinned) → [MONITOR OVERFLOW when populated] →
  EXPLORE → INSIGHT → ACTIVITY (T0–T2).

### 3.5 T0 — the degraded stack

T0 exists so the app never breaks; it is not a design target. Narrow
surfaces should route to Compact (S4). Nobody should polish T0.

---

## 4. The stat rail (chrome)

### 4.1 Placement and contents

**Top chrome** (D-g): one line directly under the app header, spanning
the content column, bounded by rules, outside every cover layer —
visible in banded, focused, drawer-open, and deep-scrolled states. At
narrow widths (T1 and below) the rail compresses by dropping denominators
to state words, then collapsing stats into the situation cell — a defined
order, not a scramble.

| Stat | Answers | Denominator stated on-surface |
|---|---|---|
| Freshness | T2 "is my index fresh?" | pipeline coverage, with last-build time |
| Entities | T2/T8 | chunk count |
| Scope | T14 | manual scope (Code/Docs counts) — explicitly not pipeline coverage |
| Health | T2 | index-health composite |
| Budget | T16 | tokens used vs. budget — visible during builds, dimmed when idle |

### 4.2 Truth hardening (the rail is the designated truth surface)

This product's own evidence shows status data going silently stale
today. A designated truth surface that can lie silently is worse than the
panels it replaced. The rail therefore carries behavior rules:

- **Never color-alone.** Every state is text + icon. States visible to
  screen readers carry text regardless of color.
- **Staleness is shown.** Every stat renders its last-successful-fetch
  age; past a threshold, a stale marker appears on the stat itself.
- **Live region.** The rail is an aria-live region for build start/stop
  and health transitions — the screen-reader equivalent of a glance.

### 4.3 The situation cell (D-l)

The rail's right segment: **one cell, the single current headline**,
chosen by deterministic priority:

1. **Active alert** — the alerting pane/stat and its one-word state.
2. **Active build** — stage + progress, drawn from the **real
   `PipelineState` enum** (`IDLE, QUEUED, RUNNING, PAUSING, PAUSED,
   CANCELLING, CANCELLED, COMPLETED, FAILED, RECOVERING` — plus
   client-inferred `STALLED`): "Fast sync 3/10 · 41%", or "Paused ·
   stage 4", or "Queued · 2 ahead".
3. **Freshness headline** (calm state) — "Idle · index fresh".

The **agent-context branch is specified but does not evaluate until
G1/G8 endpoints ship** (inserted between alert and build). Until then
the chain skips it: calm-state headlines read from freshness, never
from a "No agent connected" placeholder. The branch activates with the
Agent pane's data.

**Division of labor:** rail cells = standing index stats; situation cell
= the synthesis headline; pane strips = pane-level answers. The cell
never re-renders another cell's exact string. **S2 seam:** the header
activity pill (S2's surface) remains the aggregate entry and
always-there handle; its badge count must equal the number of live alert
triggers (§5) so the two surfaces can never disagree. S2's spec must
adopt the rail as the header's bottom edge.

---

## 5. Focus mode and the incident drawer

### 5.1 Focus mode (D-c)

- Any pane header carries an **expand** affordance (a real button).
  Activated, the pane fills the content column **below the rail** —
  covering the monitor band and scroll region; the header and rail stay.
  *(D-c's "fill the canvas" is clarified: the canvas is the pane area;
  chrome stays.)*
- The pane keeps its scroll position; background data keeps updating.
- **Esc** returns. Nothing persists across sessions.
- Focus is the **progressive-disclosure rule**: summary in the pane,
  detail in focus — consistently, for every pane.

### 5.2 The incident drawer

A 380px right-edge slide-over above the paned surface (R6 Option 2),
opening **anchored to a specific incident** when entered from a symptom.
**The monitor band and rail are the trigger surface** (D-n): a failing
Health stat, a stalled/failed stage row, a failed strip state, or budget
exhaustion opens the drawer scrolled to *that* incident. Healthy stats
are not buttons — no dead chrome, no accidental drawer trips during
calm. The routing table:

| Trigger | Opens on |
|---|---|
| Failing/stale Freshness or Health (rail) | the failing run's stage state + log tail |
| FAILED/STALLED stage row or strip (Pipeline) | that stage's log tail |
| Budget exhaustion (rail) | the run's token ledger |
| Header activity pill (S2) | the drawer root — aggregate entry |

Stats with no incident identity (Entities, Scope counts) are **not**
triggers. Logs are on-demand incident content, never permanent panes.

---

## 6. Surface map — every panel accounted for

Registry state is stated **as verified 2026-11-06**. Today's registry
holds **30 entries** (R2's 29 + `subsystem-blueprints`).

| Panel (R2 verdict) | Lands on | Registry state today / build action |
|---|---|---|
| `trace-pipeline` (+graph-structure summary) | **Pipeline pane**, monitor band | exists; visible default |
| `status` (+index-health) | **Stat rail** | exists; visible default; dissolves |
| `file-tree` (+graph-structure detail) | **Scope pane**, monitor band | exists; visible default |
| `agent-ops` | **Agent pane**, monitor band (T2+) | exists; reserved slot per §6.1; **strip ships designed empty state until G1/G8** |
| `token-budget` | **Stat rail** (meter) + Settings (config) | exists; hidden default |
| `search` (+results/context flow) | **Search pane**, explore band | exists; hidden default; R2 merge applies |
| `trace` | **Impact pane**, explore band | exists; hidden default |
| `atlas` | **Atlas pane**, explore band, first position | exists; visible default |
| `architecture` | Explore 4th slot | exists; **not devOnly today — flag must be added** (prescription per S6/renderer question) |
| `audit` (+health_scanner) | **Audit pane**, insight band | exists; visible default |
| `concepts` | **Concepts pane**, insight band | exists; visible default |
| `opportunities` | **Opportunities pane**, insight band | exists; **IS devOnly today — un-gating required before default band seats it** |
| `activity-heatmap` | **Activity** — full-bleed band T0–T2, 4th insight pane T3+ | exists; hidden default |
| `log-console` | **Incident drawer** (not a pane) | exists; visible-collapsed default |
| `mcp-snippet` | Settings + onboarding card (not a pane) | exists; visible-collapsed default |
| `usage-guide` | Onboarding / empty state (not a pane) | exists; hidden default; cold-start states designed anyway (unvalidated) |
| `goalposts`, `roadmap` | Registry, deferred | devOnly today ✓ |
| `subsystem-blueprints` | Registry, unplaced | **NOT devOnly today — the S7 rule is not in force in code; flag must be added on landing** |
| The **11** killed/absorbed panels (context-options, results, context-output, index-health, graph-structure, health_scanner, build, llm-status, deep-analysis, advisor, spaghetti) | Gone per R2 §6.2 merge map | various; deletion per S9 |

*Accounting: 16 survivors + 2 deferred + 1 unplaced + 11 killed = 30. ✎
Rev 1 said "13 killed/absorbed" — it double-counted the deferred pair;
corrected.*

### 6.1 The Agent pane's empty state

The seat exists at T2+ from first load (D-n: no conditional geometry —
seats are functions of tier and live member set, never of runtime state
or connection history). Until G1/G8 endpoints ship, the strip renders
the designed empty state: "Agent context — not yet available · slot
reserved". **No fake state word** — OFFLINE from absent data would be a
new Phase-145-class false negative. When the endpoints land, the strip
and the situation cell's agent branch activate together.

---

## 7. Pane chrome (structural spec)

- **Header:** 40px; title left; actions (expand, collapse,
  pane-specific controls) right; muted number badge (§8).
- **State strip (D-m):** one line directly beneath every pane header —
  monitor and explore alike, always present. Anatomy: closed-vocabulary
  state word · primary number with denominator · age. Vocabulary is
  **built from the real enum**, not invented: Pipeline uses
  IDLE/QUEUED/RUNNING/PAUSING/PAUSED/CANCELLING/CANCELLED/COMPLETED/
  FAILED/RECOVERING (+ client-inferred STALLED); Scope's strip is named
  **Coverage** (pipeline coverage) — *not* Scope, avoiding the
  denominator collision with the rail's Scope stat (manual scope);
  Agent's strip carries only real data or the §6.1 empty state. Each
  stat has exactly one owning endpoint, rendered wherever it appears —
  strip and rail derive from the same source, never two. The strip
  degrades at T2-low widths: state word and number survive, denominator
  truncates last.
- **Body:** internal padding (current `p-4`/`p-3` scale); internal scroll
  for unbounded content; natural height in the scroll region for fixed
  content, subject to row grammar (§3.3).
- **Rules:** 1px `border-subtle` between panes and at band edges;
  contrast floor per §1.1.
- **Collapse (D-j), per region's scarce axis:**
  - **Monitor band (width-scarce):** the collapsed pane's stub docks
    into a **stub strip along the band's bottom edge** — stubs in
    declared order, each with title + live alert glyph + expand
    affordance — and the live row re-templates wider. Expand restores
    the template exactly.
  - **Flow region (height-scarce):** the stub stays in place as a 40px
    accordion header; following content slides up beneath it; within a
    multi-column row, remaining members re-flow at re-applied fr.
  - **Collapse vs. hide:** collapse is frequent, glance-preserving, and
    per-axis; hide (via picker) is a membership change that re-flows
    per §2.4, and the pane returns to its canonical seat on unhide.
- Accessibility: pure DOM, native tab order (R4 Option B). Focus never
  traps in a pane.
- Density: no density axis in this spec; R4 §4.3's token design can
  ship independently later.

---

## 8. Keyboard model (D-k)

- **Pane jumps: Cmd/Ctrl+1..9** in canonical declared order — 1 Pipeline,
  2 Scope, 3 Agent, 4 Atlas, 5 Search, 6 Impact, 7 Architecture,
  8 Audit, 9 Concepts. Panes beyond the chord (Opportunities, Activity —
  seated at T3+) are reached by F6 landmark cycling. Moves focus/scroll
  only — **never geometry**. Each pane header carries a small muted
  number badge so the map is discoverable without a cheat sheet.
  *(Browser-host caveat: Cmd+number is browser tab-switching in a hosted
  tab; the chord targets the Tauri desktop app, where it is free — the
  F6 cycle covers browser use.)*
- **F6 cycles band landmarks** in document order — Monitor, Monitor
  Overflow (when populated), Explore, Insight, Activity (when it
  exists). The landmark set is **generated from the seated bands at the
  current tier**, not hardcoded — Activity vanishes at T3+ and the
  cycle closes seamlessly.
- **Esc peels one layer per press, innermost first:** drawer open →
  close drawer (focus returns to trigger); pane focused → exit focus
  (scroll preserved); otherwise inert. Owned by **one focus-layer state
  machine** with four states: `normal | focus | drawer | focus+drawer`
  — so drawer-over-normal (the pill path) is owned too, and precedence
  is a property of the machine, not of each component's Esc handler.
- **Skip links:** on first Tab, a skip-link strip offers jumps to each
  band landmark by name. Landmark names are the band labels — one
  vocabulary, three jobs (visual scan, screen-reader structure,
  keyboard jumps).
- Focus-mode entry: the header's expand button (native tab order), plus
  a single documented chord toggling focus for the pane containing
  keyboard focus.

---

## 9. Naming table

Name panes after the question they answer. "Was called" values are the
**verified registry titles** (`panelRegistry.ts`), not Rev 1's invented
names.

| Registry id | Was called (registry) | Now called |
|---|---|---|
| `trace-pipeline` | Graph Enrichment | **Pipeline** |
| `status` | Knowledge Status | (dissolved → **stat rail**) |
| `graph-structure` | Graph Scope | (dissolved → Pipeline coverage + Scope pane) |
| `file-tree` | Knowledge Scope | **Scope** |
| `agent-ops` | Agent Operations | **Agent** |
| `search` | Search | **Search** |
| `trace` | Code Graph Explorer | **Impact** |
| `atlas` | Codebase Atlas | **Atlas** |
| `audit` | Codebase Audit | **Audit** |
| `concepts` | Concepts | **Concepts** |
| `opportunities` | Opportunities | **Opportunities** |
| `activity-heatmap` | Knowledge Activity | **Activity** |
| `token-budget` | Token Budget | (meter → stat rail; config → Settings) |

*Strip-stat rename: the Scope pane's strip stat is **Coverage** (§7).*

---

## 10. Migration, smoke, and the build handoff

### 10.1 Migration

Per the 2026-09-04 decisions there is nothing to migrate *to*: defaults
come from this spec. First-load behavior: silently discard
`version: 21` localStorage and `module_layout` state, **honoring nothing
from them** — including visibility and collapse, which become spec
defaults. **Rationale (ours, not R4 §7.3's — which argued the opposite,
to honor visibility/collapse and ship an export):** R4 assumed a
like-for-like pane set; the consolidation changes 29 → 16, so old
visibility choices map onto a set that no longer exists. Rev 1 mis-cited
R4 §7.3 as support; this section replaces that citation. The one layout
worth preserving is archived at `assets/eric-saved-layout-2026-08-01.json`.
No banner, no export step.

### 10.2 Smoke invariants (Phase 118 harness + `playwright_smoke.py`)

The harness's invariant mechanism (`ALL_INVARIANTS` in
`tools/phase145_uat/invariants.py`) extends cleanly for the DOM
assertions — but **two harness capabilities are missing today** and
must be built (verified: the harness runs a single fixed 1600×1000
context with zero keyboard usage): **viewport/content-column resize with
sidebar-drag steps**, and **key events**. Invariants 1, 5, 8 need them.

1. **Tier transitions:** resize the content column and drag the sidebar
   → assert active tier + `grid-template-columns` at every boundary.
2. **No horizontal overflow** at any tier.
3. **No empty grid cells** after hiding/collapsing any pane at any tier
   — dock strips and accordion stubs are content, not cells.
4. **Band height** = viewport − header − rail − peek; band panes scroll
   internally; the Explore label + first pane header visible at the
   fold at T1–T4; floor behavior on short viewports.
5. **Focus mode:** enter → pane fills below the rail; Esc → returns;
   scroll preserved. **With drawer open: Esc closes drawer first** (the
   combined case, not just each alone).
6. **Stat rail:** every stat renders its denominator; no
   `No project loaded` fallback for a loaded project
   (`IndexStatusCard.tsx:145`); stale marker after simulated fetch gap.
7. **Drawer:** opens from header pill AND from a failing stat/stage,
   anchored; Esc closes; panes unaffected beneath.
8. **Strip truth:** strip state word == API state at the owning
   endpoint (kills the Phase-145 desync class at the source).
9. **Rule contrast floor** (§1.1) at reduced-contrast emulation.

### 10.3 What the next session's implementation plan must cover

- `packages/ui/src/types/layout.ts` — replaced: `DEFAULT_LAYOUT`,
  `toGridLayout`, `fromGridLayout`, `computeGridCols`,
  `adjustLayoutForColChange`, `reflowLayout` → tier templates + pane
  registry defaults (visible/collapsed only).
- `packages/ui/src/components/layout/` — `DashboardGrid` (RGL) → band
  composition + container-query CSS; `PanelChrome` → pane chrome (§7);
  `useLayoutPersistence` deleted; `AutoHeightPanel` folded into
  content-type rules; `PanelPicker`/`ProjectTabs` pruned per R6/S9.
- `AppShell` — content column becomes the container; outer padding → 0;
  `overflow-x` backstop. **RGL CSS removals beyond DashboardGrid:**
  `src/prep/dashboard/src/App.tsx:61-62` and
  `packages/ui/.storybook/preview.tsx:6-7`; deps in two package.jsons.
- **Occupants of `<main>` the plan must place** (Rev 1 omitted them):
  `SyncStatusCard` (delete per S9), the `headerRight` cluster
  (ArcheologyFreezeBadge, branch chip, TeamSyncIndicator → S2), the
  no-project `EmptyState` (redesign as onboarding), the Settings FAB
  (→ header per S2). Toasts stay (they compose above chrome).
- New components: stat rail, situation cell, state strips, focus layer,
  incident drawer, stub strip / accordion stub (Storybook stories per S8).
- The §2.3 measurement pass + minimum-pane ledger.
- The §10.2 invariants **and the two harness capabilities** they need.
- Registry edits: `devOnly: true` on `architecture` and
  `subsystem-blueprints` (both verified un-flagged today); the
  un-gating decision for `opportunities`.
- Bundle: RGL + react-resizable drop — **R4's ~45KB gz is an estimate
  (its own §9 flags this); measure before/after in a production build.**

### 10.4 Out of scope / dependencies

- **Visual design** — tokens, 14 themes, light/dark survive.
- **S2/S3/S4** — separate specs. This spec fixes the seam: the rail is
  the header's bottom edge (S2 must adopt); the content column below the
  rail is the container, so S3's sidebar shape re-tiers automatically.
  Compact (S4) *may* adopt the rail and strips — that is S4's call, not
  prescribed here.
- **Backend** — Agent pane + situation-cell agent branch depend on
  G1/G8; the drawer needs R6's queue endpoints plus an
  incident-identity field in stage/stat payloads.
- **Panel content redesign** — panes keep their current internals,
  **except the state strips** (§7), which are new content engineering
  justified by T1's answer quality being the phase's #1 evidence finding.
- **The three-graph-renderer question** — S6 with R5.

---

## Appendix — decision-log rows

Rows 1–7 (2026-11-06) are already in the README decision log. Append for
2026-11-07:

| Date | Decision | Rationale |
|---|---|---|
| 2026-11-07 | **Stat rail becomes top chrome under the header** — survives focus, drawer, and scroll; focus fills below it. | The designated truth surface must never be covered exactly when the user is deepest in a pane. Top edge: freshness stays at the reading origin; no collision with Error toasts (verified: they render at bottom-center). |
| 2026-11-07 | **Monitor band height = viewport − chrome − peek allowance** (amends D-d's "fills the viewport height"). The fold always reveals the Explore label + first pane's header + ~1 content row. | Full-viewport put D-e's promoted explore surface 100% below the fold at first paint — the starved-explore finding reborn by construction. The JetBrains never-fully-occlude rule; floor 320px stands. |
| 2026-11-07 | **Per-pane state strips** built from the real `PipelineState` enum; one owning endpoint per stat; Scope strip renamed Coverage. | Kills the Phase-145 desync class (7 of 17 findings) at the source; completes R3's T1 glance/explore split inside the band. |
| 2026-11-07 | **Incident drawer opens from symptoms** — failing rail stats/stage rows/strip states open it anchored; healthy stats are inert; pill stays the aggregate entry with badge == live triggers. | One hop from symptom to evidence; T6's every-added-hop-costs finding. |
| 2026-11-07 | **Keyboard: Cmd/Ctrl+1–9 jumps, F6 landmark cycling, single focus-layer state machine owns Esc (drawer → focus → inert), number badges.** | Alt+digits verified infeasible on macOS/WKWebView (Option+1 emits ¡); metaKey is the app's existing shortcut vocabulary. |
| 2026-11-07 | **Collapse is per-axis**: band = dock stub strip at bottom edge + re-template wider; flow = in-place 40px accordion. | VS Code's rule (freed space goes to live work) instantiated per region's scarce axis; collapse ≠ hide (membership) is principled. |
| 2026-11-07 | **Situation cell added to the rail**; agent branch specified but inert until G1/G8. | The single headline answers "what is it doing right now" without a second surface; the refuter-verified dead branch is deferred so no placeholder ever becomes the chrome headline. |
| 2026-11-07 | **Explore pinwheel stands with explicit row-height grammar + one canvas min-height constant.** | Fixes Rev 1's pinwheel-vs-natural-height contradiction at row granularity without the verified ragged-track / blank-track alternatives. |
| 2026-11-07 | **Tier boundaries stay 720/1080/1440/1800; T2 unsplit; a measured per-pane minimum ledger becomes contractual** (boundaries move if max-min > ~355px). | All three packages converged; arithmetic corrections adopted (zero outer padding; 64px sidebar rail). |
| 2026-11-07 | **Rev 1 factual defects corrected** — naming table rebuilt from real registry titles; killed/absorbed count 13 → 11; devOnly state corrected (architecture + subsystem-blueprints un-flagged today; opportunities IS devOnly); R4 §7.3 mis-citation replaced with our own rationale; ~45KB flagged as R4's estimate; main-occupant inventory completed. | Deterministic verification findings; the spec is the implementation session's source of truth. |
