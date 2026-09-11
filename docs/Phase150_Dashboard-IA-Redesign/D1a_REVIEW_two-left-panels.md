# D1a — Review: the two-left-panel proposal, against the code

**Status:** Review, 2026-09-10
**Reviews:** [`D1a_PROPOSALS_two-left-panels.md`](D1a_PROPOSALS_two-left-panels.md) and
[`.handoff/HANDOFF-PHASE150-TWO-LEFT-PANELS-OPERATIONS-OVERLAY-2026-09-10.md`](../../.handoff/HANDOFF-PHASE150-TWO-LEFT-PANELS-OPERATIONS-OVERLAY-2026-09-10.md)
**Method:** every load-bearing claim checked against the tree, not against the
other documents.

---

## 0. Scope, after the founder narrowing of 2026-09-10

Three things were taken off the table in review and are not treated here:

- **Pixel budgets.** The proposal's breakpoint tables are not the deliverable
  and should be deleted rather than corrected. Two of their claims are false
  anyway (below, §6.4) and correcting them would only lend them authority.
- **The queue and the AI gateway.** `SidebarPipelineQueue` and
  `SidebarAIGateway` are clumsy and are acknowledged as such, but they are
  **out of scope for this round**. See §7 for the seam that keeps them out.
- **Whether the second panel is a panel.** It collapses. That is the design,
  and it is decided.

What remains in scope: **the project row and the per-project operations
surface.**

---

## 1. Verdict

The diagnosis is right and the collapse is the right move. But the proposal
specifies the *expanded* state in detail and the *collapsed* state not at all —
and the collapsed state is the whole point of the change. The panel is open
for seconds and collapsed for hours; the document describes only the seconds.

**The missing deliverable is an indicator vocabulary for the project row.**

---

## 2. The row today is three controls and zero indicators

`packages/ui/src/components/navigation/ProjectList.tsx`, `ProjectListItem`:

| Element | Line | What it is |
|---|---|---|
| Star | `:174-191` | **Control.** Cycles priority through four visual states |
| Project name | `:194` | Text (`truncate max-w-[200px]`) |
| `Toggle` | `:202` | **Control.** Active on/off, always visible |
| `X` | `:211` | **Control.** Reveals on hover, morphs the row into `confirmingDelete` (`:85-133`) |
| Path | `:224` | Text, second line |
| Lock scrim | `:137` | State — the only passive one, and it is invisible (§6.2) |

The row carries three interactive controls and communicates no state passively.
That is exactly inverted from what the redesign needs.

**The redesign's real job is a controls→indicators inversion.** Every control
moves into the collapsible panel; what stays behind on the row is read-only
state. The proposal names only half of this — it says to remove the inline
delete form and the star cycling — and adds a single static
`SlidersHorizontal` gear that carries no state at all.

---

## 3. Most of the indicator data already exists and is rendered nowhere

`ProjectSummary` (`packages/ui/src/types.ts:63-75`) already reaches every row:

| Indicator | Field | Available? | Rendered today |
|---|---|---|---|
| Build state | `status: StatusState` — `fresh \| stale \| building \| pending \| paused \| cancelled \| error \| disabled` | **Yes** | **No** |
| Active / inactive / locked | `activity_status: ActivityStatus` | **Yes** | Only as an interactive `Toggle` |
| Priority | `priority_level: 'none' \| 'boost' \| 'exclusive'` | **Yes** | Only as an interactive star |
| Last build | `last_build_at` | **Yes** | **No** |
| Entity count | `chunk_count` | **Yes** | **No** |
| **Auto-build armed** | `ProjectConfig.auto_rebuild.enabled` | **No — wrong object** | **No** |
| MCP being served | — | **No field anywhere** | — |
| Archeology frozen / stale | `ArcheologyStatus` | Selected project only (`App.tsx:420`) | Canvas header badge |

Two conclusions.

**First:** an eight-state build indicator is already fully funded. `status`
is on the row and has never been drawn. That is the cheapest and most
valuable single addition in this phase.

**Second, and this is the one concrete backend ask:** the *"can auto build"*
indicator named in the directive is **not available to the list**.
`auto_rebuild.enabled` lives on `ProjectConfig`, and `ProjectList` receives
`projects: ProjectSummary[]`. It needs either a derived field on
`ProjectSummary` or a per-project config read. Neither document mentions this.
`serve_mcp` / `dynamic_dispatch` return zero hits repo-wide, so the panel's
other two checkboxes have no backing field either.

---

## 4. Collapse is broken today, in the direction the design depends on

`src/prep/dashboard/src/App.tsx:1226`:

```tsx
{!sidebarCollapsed && (<ProjectList … />)}
```

Collapsing the sidebar **unmounts the project list**. The proposal's §6 lists
this as *"**Fixed.** The 280px sidebar remains mounted and persistent"* — but
§7's changes never touch this line, so it survives verbatim. If the design
premise is "tuck UI away and leave indicators," the existing collapse must
first stop hiding the thing the indicators live on. `sidebarCollapsed` is also
`useState(false)` with no persistence, while the sidebar *width* right beside
it already persists to `localStorage['prep_sidebar_width']`.

---

## 5. Archeology: three of the four components are already placed

`§2.2` of the handoff says the suite is *"Already Built, Awaiting Placement."*
That is true of one component.

| Component | Actual state |
|---|---|
| `ArcheologyFreezeBadge` | **Placed** — `App.tsx:1310`, `ModularDashboard` `headerRight`, with `onViewBlueprints` and `onCopyMcpSnippet` wired |
| `ArcheologyWaves` | **Placed** — `GraphEnrichmentPipeline.tsx:2013` |
| `SubsystemBlueprintsPanel` | **Registered** — `panelRegistry.ts:384`; already carries `onRunArcheology` for its empty state |
| `ArcheologyPreflightModal` | **Unplaced** — exported at `index.ts:313`, imported nowhere |

The gap is one launch affordance plus a preflight fetch. Three consequences the
proposal does not address:

1. Rendering `ArcheologyWaves` in the panel creates a **second** live-progress
   surface competing with the canvas one — and the panel's copy is the one that
   disappears when you click the canvas.
2. Zone 4's `[Copy MCP Prompt Snippet]` **duplicates** the call already wired at
   `App.tsx:1318`.
3. State 2's three actions already have two owners — `ArcheologyFreezeBadge`
   (`onViewBlueprints`, `onRerun`, `onCopyMcpSnippet`) and `ArcheologyWaves`
   (`onCancel`, `onDiscard`, `onRerun`). The proposal invents a third without
   retiring either.

Under a collapse-first reading the answer is cleaner than the proposal's:
**archeology's resting state is an indicator on the row; its progress and
consent live in the panel; its reading surface stays on the canvas.** The
freeze badge does not move — staleness has to be visible while the panel is
shut.

The components are also not drop-in at panel width: `ArcheologyWaves.tsx:107`
is `grid-cols-2 lg:grid-cols-3`, a **viewport** breakpoint rather than a
container query, so the cluster grid renders three columns inside the panel at
any normal desktop size. A compact variant is new work, not placement.

---

## 6. Defects in the spec as written

### 6.1 `z-30` puts the panel under the click-catchers

The claimed scale ("canvas z-0, modals z-50, banners z-100") is not this
codebase. `z-100` appears nowhere. `z-50` is shared by modals, dropdowns and
sticky headers. **`z-40` is the full-screen click-catcher layer** —
`ArcheologyFreezeBadge.tsx:125` (`fixed inset-0 z-40`), `PanelPicker.tsx:89`,
`OpportunitiesPanel.tsx:517,757`, and the `App.tsx:1202` FAB.

A panel at `z-30` sits beneath all of them. Concretely: opening the freeze
badge's popover throws an invisible full-screen backdrop over the entire panel
and eats every click.

### 6.2 The colour tokens in the spec do not exist — and neither do four already in `ProjectList`

`--color-surface-elevated` and `--color-border` are not defined. Tokens are HSL
triplets consumed as `hsl(var(--surface))`; `tailwind.config` maps only
`surface`, `surface-raised`, `border`, `border-subtle`. Because the spec
supplies hex **fallbacks**, the hardcoded zinc values are what would actually
ship — across all fourteen themes (`styles/themes/direction-a…n.css`) and in
light mode. A missing token with a fallback is worse than a missing token.

The same class of error is already live in the file being redesigned. Four dead
colour classes in `ProjectList.tsx`:

| Line | Class | Intended effect | Actual |
|---|---|---|---|
| `:77` | `bg-surface-base` | mute a locked row | nothing |
| `:137` | `bg-surface-base/50` | scrim behind the padlock | nothing |
| `:214` | `hover:bg-surface-elevated` | delete-button hover | nothing |
| `:254` | `bg-surface-sunken` | list container ground | nothing |

**The "locked" treatment the code believes it has is largely invisible.** The
proposal's own snippet adds a fifth (`hover:bg-surface-muted`). Fix these while
the file is open; they are free.

### 6.3 Fields the panel displays that nothing supplies

Zone 1 asks for a git branch, a commit SHA and an S3 sync pill.
`ProjectSummary` has none of the three, and the props declare
`project: ProjectSummary`. Zone 4 (connected MCP clients, tool counts, "98%
fresh") has no type, no endpoint and no prop. Zone 3's State 0 stat chips need
`ArcheologyPreflight`, which is a *fetch* — the props interface has no
`preflight`, no `loading` and no error field.

`ProjectConfig.active` is declared "replaced" by the checkbox bank, but none of
the three checkboxes carries its semantics and `onToggleActive` is still wired
at `App.tsx:1246`. Say what happens to it.

### 6.4 Two "Fixed" claims that are not

- *"Fixes the 200px overflow clipping defect."* That defect is
  `DashboardGrid.tsx:34` `useState(1200)` plus `:93` `overflow-x-hidden` —
  TODO S1a. Nothing in this proposal touches either. **Keep S1a separate; it is
  the actual fix and it is independent of the left edge.**
- *"Broken Sidebar Collapse → Fixed."* See §4.

### 6.5 A1 drift

The panel displays an invented tier label, *"Frontier Architecture Reasoner."*
A1 and the built components both say use **the endpoint's display name** —
`ArcheologyPreflight.endpoint.display_name`. Inventing a marketing tier is the
failure A1 forbids, one step removed.

The wireframe's `Tokens: ~420k est. (128k window)` also compares the wrong
pair: the fit test is `largest_prompt_tokens` against `window_tokens`, not
`total_input_tokens` against it. As printed it tells the user the run cannot
fit. Two states are missing besides — `window_tokens` is nullable (*"null =
unknown; the modal must ask"*), and the preflight carries three independent
refusals (`fits`, `locality.satisfied`, `gate.allowed`) with no blocked state
in the card.

### 6.6 Cheap things left out

- **Accessibility.** No focus management, no return-focus-to-trigger, no
  `aria-expanded` / `aria-controls`, no decision on focus trapping (it must not
  trap). The proposed trigger is icon-only with `title` alone —
  `Sidebar.tsx` already does better on its own toggle.
- **Storybook.** S8 made Storybook the spec home for new components. 93 stories
  exist; `SidebarPipelineQueue.stories.tsx` is in the same folder. The
  implementation plan specifies none.
- **Empty state.** A fresh project with no index, no history, no MCP client and
  no snapshot — required by the brief, absent from both documents. Under a
  collapse-first design this is just "which indicators are dark," so it is
  nearly free to specify and ugly to leave out.
- **Escape.** Closes the panel *and* dismisses the preflight modal launched
  from it. No stack is specified.
- The wireframe draws the panel as a **table column between sidebar and
  canvas** — a push layout, the opposite of the document's own claim — and is
  duplicated verbatim in both files.

---

## 7. How to leave the queue alone

`SidebarPipelineQueue` and `SidebarAIGateway` are passed into `ProjectList` as
`beforeActions` (`App.tsx:1228-1237`) and render in a pinned `flex-shrink-0`
block *below* the scrolling list and *above* Add Project
(`ProjectList.tsx:280-284`).

That is already a clean boundary. This round touches `ProjectListItem` and adds
the panel; `beforeActions` is untouched.

**One correction to the tracker:** TODO S1c lists `ProjectList.beforeActions`
as dead code "when queue moves." The queue is not moving. `beforeActions` is
load-bearing and must not be removed.

---

## 8. What to change in the documents

1. **Demote the handoff** from "Approved Design Plan / Specification" to a
   proposal. Nothing approved it, and it currently outranks S2, S3, S4 and S6
   on paper.
2. **Specify the collapsed state.** An indicator vocabulary for the row: which
   states, which glyph or dot, which colour token, what each means at a glance,
   and what a fresh project shows. This is the deliverable.
3. **Fix the factual base** — §5's three placed components, §6.1's z-scale,
   §6.2's tokens, §6.3's missing fields.
4. **Add the one backend ask** — an auto-build signal reachable from
   `ProjectSummary`.
5. **Delete the breakpoint tables** rather than correcting them, and pull S1a
   out into its own row.
