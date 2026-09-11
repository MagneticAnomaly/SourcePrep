# D1a — Addendum: the two-left-panel direction

**Status:** Loose draft, 2026-09-10. Input to [`D1`](D1_design-pass-brief.md),
not a replacement for it.
**Origin:** Founder directive, 2026-09-10 (verbatim): *"our left panel needs a
redesign and we need to have two left panels, one with all the UI for each
project, including active mcp, running pipeline, close/delete, and now this
UI"* — where *this UI* is the archeology surface (Plan 2026-09-08).
**Output wanted:** UI proposals for the two-panel left edge, drafted by a
separate session, returned as `D1a_PROPOSALS_two-left-panels.md` plus assets.
**Read first:** [`R6_FINDINGS_sidebar-queue.md`](R6_FINDINGS_sidebar-queue.md),
then [`D1_design-pass-brief.md`](D1_design-pass-brief.md) §2 and §8.

---

## 1. Read this before anything else: the directive contradicts R6

R6 audited the left sidebar and returned four disposition verdicts. **All four
say the same thing: get it out of the sidebar.**

| Occupant | R6 verdict |
|---|---|
| Project List | Demote to a header switcher |
| Pipeline Queue | Relocate to a global header pill + drawer (R6's recommended Option 2) |
| AI Gateway | Consolidate into a global header health indicator |
| Panel Picker | Remove from navigation entirely |

R6's reasoning is on the record and is not weak: the sidebar costs 280px
(17.5% of a 1600px viewport), it holds a *global* execution queue inside
*per-project* chrome — so you can cancel Project B's run while looking at
Project A, unconfirmed — and it unmounts the project list entirely when
collapsed.

**The directive points the other way**: keep the left edge, split it in two,
and put *more* per-project material into it. That is closest to R6's Option 4
(Dual-Tier), which R6 described but did not recommend.

**This is not a reason to ignore either one.** Per D1 §8, disagreement between
briefs is surfaced, not silently resolved. So:

- The **two-panel structure is a given** for this proposal round. Do not
  return "put it in the header instead" as one of the options.
- The **scope mismatch R6 found is still real** and the proposals must answer
  it, not inherit it. If the per-project panel shows a pipeline, it shows
  *this project's* pipeline. Other projects' runs belong somewhere that cannot
  be mistaken for the current one.
- If, while designing, you conclude the directive cannot be made to work
  without reintroducing a defect R6 named, **say so in the document** with the
  specific defect. Do not quietly design around it.

---

## 2. What is fixed and what is open

**Fixed (do not re-open):**

- Two panels on the left edge.
- One of them is per-project and holds the project's whole operational
  surface.
- Free-form drag arrangement and per-user layout persistence are gone
  (decided 2026-09-04, README decision log).
- Compact is a small desktop-window shape with a reduced information set, not
  a squeezed Standard.

**Open — this is what the proposals decide:**

- What the *other* panel is. The obvious reading is a narrow global rail
  (project switcher, daemon health, cross-project activity), but "two panels"
  could also mean two per-project panels at different altitudes — e.g. a
  navigation panel and an operations panel. Return more than one reading.
- Whether the second panel is persistent, collapsible, or summoned.
- Total left-edge pixel budget, and what the canvas is left with at 1600px,
  1280px and the Compact window. R6 §3 and §4.1 have the measurements — use
  them rather than re-deriving.
- Where cross-project activity lives, given the queue is no longer allowed to
  masquerade as project-local.
- Collapse behaviour. R6 found the current collapse unmounts the project list
  and never persists. Whatever replaces it must keep the user oriented at
  every width.

---

## 3. What has to fit in the per-project panel

The directive names four things. The inventory is larger than it looks, so
here it is concretely, with where each already exists.

| Concern | Today | Notes for the design |
|---|---|---|
| **Project identity + switch** | `ProjectList.tsx` (304 LOC) | Selection, star/priority cycling, active toggle, padlock for gated projects |
| **Close / delete** | `ProjectList` → `onDeleteProject`, `onArchiveProject` | R6 §2.3: archive and delete/purge are distinct and are currently both reachable from a hover row. Destructive and unconfirmed — fix this here |
| **Running pipeline** | `SidebarPipelineQueue.tsx` (473 LOC) | Currently global and cross-project. In the per-project panel it must be scoped to the selected project |
| **Active MCP** | No per-project surface exists | New. The daemon now serves MCP over SSE (`aba99fad`) and there is an `/mcp` dashboard page, but nothing shows *this project's* MCP state — connected clients, exposed tools, whether the index is fresh enough to answer |
| **Archeology** | Nothing wired | See §4 |
| **AI gateway / model slots** | `SidebarAIGateway.tsx` (345 LOC) | R6 calls this infrastructure health, i.e. global not per-project. Decide which panel it belongs to and say why |
| **Pipeline health / barriers** | Panel canvas | Does a summary belong in the panel, or does the panel only launch and the canvas reports? |

Two things the panel must not become: a second home for the 29-panel registry,
and a place where a global concern wears project-local chrome.

---

## 4. Archeology's specific ask — and the gap that forced this

Archeology (the reverse-engineering snapshot, Plan 2026-09-08) is built and
merged on the backend: pre-flight, consent-gated run, cancel, discard, status,
and four levels of detail behind MCP. **Its UI is the only thing missing, and
it has nowhere to live.**

The concrete gap: `ArcheologyFreezeBadge` is built and exported, but it only
renders once `archeology.enabled` is true — i.e. once a snapshot already
exists. **Nothing in the app can start the first run.** That is what surfaced
the left-panel question in the first place.

Archeology needs four things placed:

1. **A launch affordance** that exists when no snapshot does. It opens the
   pre-flight modal, which is the consent surface — it is where the user reads
   what the run will send, to which endpoint, and what it will cost, and types
   where the code came from. It must not be buried.
2. **Live progress** while it runs: three waves (structural decomposition →
   per-cluster workers → Reflexion and synthesis), a cluster grid, tokens in
   and out, and a cancel.
3. **A resting state** once complete: the freeze badge, its staleness
   warning, and the route into the blueprints.
4. **A reading surface** — the Subsystem Blueprints panel (state machines,
   protocols, the Reflexion matrix, workarounds). This one is panel-shaped,
   not rail-shaped; it is registered under the `context` category.

Only (1)–(3) compete for the left edge. Propose where each sits, and in
particular whether a project with no snapshot shows anything at all, or
whether archeology is invisible until invoked from somewhere else.

**Constraint, non-negotiable (A1):** no surface may name or recommend a vendor
model. Show the endpoint's display name, its context window, and a computed
estimate. Never a model id, never a price from a table.

---

## 5. What to return

Follow D1's rules: **2–3 genuinely competing readings, no single
recommendation.** For each:

- The two-panel anatomy at 1600px, 1280px, and the Compact window, with real
  pixel budgets and what the canvas is left with.
- Where every row of §3's inventory lands, including the ones you move *out*
  of the left edge — with the reason.
- Collapse and empty states. Specifically: a fresh project with no index, no
  pipeline history, no MCP client, and no archeology snapshot. The empty case
  is the first thing every new user sees and the easiest to leave ugly.
- The archeology placements from §4.
- How each option answers R6's scope mismatch.
- What it costs to build against the current code: `Sidebar.tsx`,
  `ProjectList.tsx`, `SidebarPipelineQueue.tsx`, `SidebarAIGateway.tsx`,
  `AppShell.tsx`, and `App.tsx` (1,352 LOC) / `useDashboardPanels.tsx`
  (1,607 LOC).

Use `@xyflow/react` and `elkjs` where a graph is genuinely called for; they
are already dependencies. No Mermaid. Colours come from the shared tokens —
never a hardcoded hex.

---

## 6. Out of scope

The panel registry's contents, the Standard-vs-Compact canvas layouts, and the
chrome/banner layer are D1's, not this addendum's. Touch them only where the
left edge forces a change, and say which.
