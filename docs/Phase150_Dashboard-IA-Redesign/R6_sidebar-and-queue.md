# R6 — Left Sidebar & Pipeline Queue

**Needs:** repo access (`packages/ui/src/components/navigation`, `team`,
`status`; `src/prep/api/routers/queue.py`, `system.py`).
**Output:** `R6_FINDINGS_sidebar-queue.md` in this directory.
**Runs in parallel with:** R1–R5.
**Read first:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) §5
and [`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md).

> **Decided 2026-09-04 — do not re-open.** Free-form drag-and-drop
> arrangement and per-user layout persistence are **removed**. Compact is
> **a small window shape for the desktop app** carrying a reduced
> information set. See the README decision log.

---

## 1. Research question

**What is the left sidebar for, what belongs in it, and is the pipeline
queue in the right place?**

Plus: does the sidebar exist at all in Compact?

## 2. Why it matters

The sidebar is the only permanently-visible chrome in the product — it
survives every scroll and every panel arrangement, so it is the most
valuable real estate on screen. At a 1600px viewport it takes **280px
(17.5% of the window)**, leaving a 1272px content column — so the
sidebar is about **0.7× the width of one of the three 392px panel
columns it competes with** — reclaiming it would not add a column, but
it would widen all three by ~90px each. It carries four unrelated
concerns stacked with no hierarchy:

1. Project list (303 LOC) — select, star, priority, active toggle,
   archive, delete
2. Pipeline queue (472 LOC) — **cross-project**, with pause / resume /
   cancel / priority writes
3. AI Gateway (344 LOC) — model slot status, opens a details overlay
4. Panel picker — injected into `ProjectList` via an `extraActions` prop

There is a structural oddity worth interrogating: **the sidebar is
otherwise per-project, but the queue is global.** `SidebarPipelineQueue`
polls `/system/pipeline-queue` and can pause or cancel *other* projects'
work from inside the currently-selected project's chrome. That is a
scope mismatch, and it may explain why the queue is hard to reason
about.

It is also the natural home for whatever Compact becomes — a monitor
surface and a permanently-visible sidebar are the same idea at different
scales. That relationship should be deliberate, not accidental.

## 3. What is already known

Evidence §5 — the component inventory with LOC. Plus:

- `Sidebar` is drag-resizable 240–480px, persisted to `localStorage`
  under `prep_sidebar_width`; collapsed state is React state in
  `App.tsx` (**not** persisted — verify and confirm).
- When collapsed (`w-16`), `ProjectList` is not rendered at all; only a
  collapsed `SidebarAIGateway` shows in the footer.
- `AppShell` has a `tabs` prop that `App.tsx` never passes.
- `ProjectTabs` (78 LOC) is used only by `PinnedTextFilesPanel` and
  stories.
- `SyncStatusCard` renders *above* the grid, outside the panel system;
  `TeamSyncIndicator` renders in `ModularDashboard`'s `headerRight`.
  Neither is a panel — there is already an un-audited "chrome" layer.

## 4. Lines of inquiry

### 4.1 Audit each sidebar occupant

For each of the four concerns: what does it show, what can it *do*
(writes are more consequential than reads), how often is it needed, and
does it need to be permanently visible?

Pay particular attention to `ProjectList`'s affordances. It exposes
star, priority cycling, an active toggle, archive and delete, plus an
`exclusiveProjectId` concept. Determine:

- What each state actually means to the backend (`activity_status`,
  `priority_level`, `exclusive`).
- Whether the meanings are discoverable from the UI.
- Whether any of them are vestigial.

Then: how much of this belongs in a permanently-visible list versus a
per-project menu or a projects route?

### 4.2 The queue's scope mismatch

- Confirm the queue is genuinely global and what `/system/pipeline-queue`
  returns (including the `nodes` map — what are compute nodes doing
  here?).
- Is a cross-project control surface inside per-project chrome the right
  model? Consider: a dedicated queue surface, a global header strip, a
  collapsed-by-default drawer, or leaving it where it is.
- The queue has destructive-ish writes (cancel, priority reorder,
  pause). Are they adequately confirmed? Is the current placement
  encouraging accidental cross-project action?
- `SidebarPipelineQueue.stories.tsx` (233 LOC) exists — read it, it
  encodes the intended states, which is useful evidence about design
  intent.

### 4.3 Cost/benefit of 280px

- What is the sidebar worth relative to its cost? Given panels are
  clipped to 392px in a 1272px content column (evidence §2.1), the
  sidebar's 280px is directly in tension with panel readability.
- Evaluate alternatives: a narrower rail with icons and a hover/pinned
  expansion; a collapsible default; a top bar for project selection with
  no persistent sidebar; the current model retained but slimmed.
- Note that collapse currently hides the project list entirely rather
  than reducing it to a rail — that is likely the wrong collapse
  behaviour. Verify and propose.

### 4.4 The chrome layer

`SyncStatusCard`, `TeamSyncIndicator`, the update banner, the project-
limit banner, the daemon-unhealthy banner and the floating settings
button all live outside the panel system, scattered through `App.tsx`'s
render. Inventory them. There is an implicit "chrome" surface that has
never been designed as one — propose what it is and what belongs in it.

The daemon-unhealthy and project-limit banners are `position: fixed` at
the top with z-index 95/100 and can overlap the sidebar header. Check
for collisions.

### 4.5 Sidebar in Compact

Compact is **a small window shape for the desktop app** carrying a
reduced information set — roughly "is it fresh, is it running, is
anything broken" (R3 is testing that definition). At that size a 280px
sidebar is most of the window, so this is a forcing question:

- Does Compact have a sidebar at all, or does it become a single
  header row?
- If Compact shows one project, how is that project chosen and shown,
  given `ProjectList` is gone? A title row, a dropdown, or "whatever
  Standard last selected"?
- **Does the cross-project queue belong in Compact?** It is arguably the
  best reason for Compact to exist — "what is the daemon working on
  right now, across everything" is exactly a monitor question. Make the
  case either way.
- Eric has flagged a **VS Code panel (~320px)** as interesting, not
  decided. Sketch what survives at that width. Do not design it.

### 4.6 Band B: the four collapsed stubs

`00b` §2 shows the hand-tuned layout parks four panels — Agent
Operations, Codebase Audit, MCP Setup Snippet, Process Logs — as
collapsed 64px title bars wedged between the monitoring and knowledge
bands. Two of those (MCP Setup Snippet, Process Logs) are arguably
chrome or utility surfaces rather than dashboard content.

Assess whether any of them should leave the grid entirely — into the
sidebar, a status bar, a drawer, or Settings. This overlaps R2's
disposition work; if you disagree with R2, say so explicitly rather than
silently differing.

### 4.7 Dead code

Confirm and quantify: `AppShell.tabs`, `ProjectTabs`' remaining use, and
whether the sidebar's collapsed state should be persisted. Recommend
deletions with what is lost.

## 5. Deliverable

`R6_FINDINGS_sidebar-queue.md`:

1. **Occupant audit** (§4.1) — one row per concern: purpose, reads,
   writes, frequency, must-be-persistent (Y/N), verdict.
2. **`ProjectList` affordance map** — each control, its backend meaning,
   and whether it is discoverable or vestigial.
3. **Queue placement options** (§4.2) — at least three, with trade-offs,
   including "leave it".
4. **Sidebar cost/benefit** (§4.3) with concrete alternatives and their
   effect on the content budget in pixels.
5. **Chrome-layer inventory** (§4.4) and a proposal for what it is.
6. **Compact sidebar options** (§4.5).
7. **Band B relocation proposal** (§4.6).
8. **Dead-code list** (§4.7).

Observation and recommendation in separate sections.

## 6. Out of scope

- The panel grid and panel disposition — that is R2 and R4.
- Designing the final sidebar. Produce options; `D1` chooses.
- Backend changes to the queue API.
- **Read-only on the working tree.** Do not delete or refactor.

## 7. Quality bar

Every affordance in `ProjectList` must be traced to what it does on the
backend — "star" and "priority" and "exclusive" must have verified
meanings, not guessed ones. The queue placement options must include an
honest case for leaving it exactly where it is.
