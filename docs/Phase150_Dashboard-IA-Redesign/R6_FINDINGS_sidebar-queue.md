# R6 — Left Sidebar & Pipeline Queue Findings

**Phase:** Phase 150 — Dashboard Information Architecture & Layout Redesign  
**Brief:** [R6 — Left Sidebar & Pipeline Queue](R6_sidebar-and-queue.md)  
**Output:** `R6_FINDINGS_sidebar-queue.md`  
**Date:** 2026-09-04  
**Author:** AI Research Agent  
**Baseline & Evidence Inputs:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) (§5, §2.1–§2.3, §6), [`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md) (§2, §4)  
**Code Inputs Consulted:**
- Navigation: `packages/ui/src/components/navigation/Sidebar.tsx` (143 LOC), `ProjectList.tsx` (304 LOC), `SidebarPipelineQueue.tsx` (473 LOC), `SidebarPipelineQueue.stories.tsx` (234 LOC), `SidebarAIGateway.tsx` (345 LOC), `AppShell.tsx` (49 LOC), `ProjectTabs.tsx` (79 LOC)
- Chrome / Team: `packages/ui/src/components/team/SyncStatusCard.tsx` (109 LOC), `TeamSyncIndicator.tsx` (105 LOC), `src/prep/dashboard/src/components/UpdateBanner.tsx` (215 LOC), `Toast.tsx` (119 LOC)
- Dashboard Integration: `src/prep/dashboard/src/App.tsx` (1,353 LOC), `src/prep/dashboard/src/hooks/useProjectManager.ts` (716 LOC)
- Backend API & Services: `src/prep/api/routers/queue.py` (378 LOC), `src/prep/api/routers/projects/crud.py` (721 LOC), `src/prep/services/pipeline/scheduler.py` (2,923 LOC), `src/prep/services/project_helpers.py` (838 LOC)

---

## Executive Summary

The left sidebar occupies **280px (17.5%)** of horizontal screen real estate on a standard 1600px display and survives all scrolling. Yet an audit of its four stacked occupants (`ProjectList`, `SidebarPipelineQueue`, `SidebarAIGateway`, `PanelPicker`) reveals an acute architectural mismatch:

1. **Scope Mismatch:** The sidebar is visually structured as per-project navigation, but houses a **global, multi-project execution engine** (`SidebarPipelineQueue`). A user looking at Project A can pause, cancel, or prioritize Project B's background pipeline with a single unconfirmed click.
2. **Infrequent Concerns Consuming Prime Real Estate:** The project list and project lifecycle actions (add, delete, archive, toggle active, cycle priority) are touched only at session boundaries, yet consume the most prominent vertical column on screen, starving the panel canvas where content is clipped to 392px.
3. **Broken Collapse State:** When collapsed to `w-16` (64px), `ProjectList` is completely unmounted. The user cannot see which project is selected and cannot switch projects. Furthermore, collapsed state is stored in ephemeral React state (`App.tsx:127`) and is **never persisted** to `localStorage`.
4. **Unmanaged "Chrome" Layer:** Outside the panel grid and sidebar, ten ad-hoc chrome components float uncoordinated. Three separate full-width banners (`DaemonUnhealthyBanner`, `ProjectLimitBanner`, `UpdateBanner`) all hardcode `fixed inset-x-0 top-0` at `z-[100]`, `z-[95]`, and `z-[90]`, clobbering each other and overlapping the sidebar header. Two separate components (`SyncStatusCard` and `TeamSyncIndicator`) simultaneously render the exact same S3 sync status.

Following the brief's rules, this document strictly separates **Part I: Observations (What is True)** from **Part II: Recommendations (What D1 Should Consider)**.

---

# Part I: Observations (What is True — Verified Facts & Measurements)

## 1. Sidebar Occupant Audit

The sidebar container (`Sidebar.tsx`) renders a fixed-height 64px header (logo + "SourcePrep" + collapse button), a scrollable body (`children`), a footer slot, and an absolute-positioned drag-resize handle (240–480px, defaulting to 280px).

In `App.tsx:1209-1264`, `Sidebar` is populated with four distinct concerns stacked with no clear visual hierarchy:

| Concern | Component & LOC | Primary Purpose | Data Reads | State Writes | User Frequency | Must Be Persistent? | Verdict |
|---|---|---|---|---|---|---|---|
| **Project List** | `ProjectList.tsx` (304 LOC) | Select active project, view project status (`active`/`inactive`/`locked`), manage project lifecycle (add, delete, archive), cycle priority. | Project summaries, license tier (`isPro`), `selectedProjectId`, `exclusiveProjectId`. | Select project, toggle active, cycle priority, archive, unarchive, delete/purge. | **Very Low** (typically 1 project per coding session). | **NO** | Demote from persistent 280px list to a header project switcher / workspace selector with dialog-based management. |
| **Pipeline Queue** | `SidebarPipelineQueue.tsx` (473 LOC) | Real-time monitoring of all active daemon workloads (pipeline runs, build threads, scheduler queue) and compute node saturation. | Polls `GET /system/pipeline-queue` every 10s (or on SSE `queue_changed`). | Pause run, resume run, cancel run, cycle project priority (`none` → `boost` → `exclusive`). | **Medium** during active builds; **Zero** when idle. | **NO** | Relocate to a dedicated execution surface (global header status pill + activity drawer, or dedicated Workflows view). |
| **AI Gateway** | `SidebarAIGateway.tsx` (345 LOC) | Display model slot connection health (Embedding, Fast, Thinking, Coordinator, Code) and in-flight request/swarm status. | Polls `/llm/slots/status` via `useLLMStatus`. | None directly (triggers details overlay or Settings). | **Low to Medium** (glance value during pipeline runs). | **NO** | Consolidate with system status into a header health indicator or settings overlay. |
| **Panel Picker** | `PanelPicker.tsx` (injected via `extraActions` in `ProjectList:295-300`) | Toggle visibility of 29 panels, reset layout, reflow layout, copy/paste layout JSON. | `dashboardLayout`, flat array of 29 panel definitions. | `togglePanelVisibility`, `resetLayout`, `reflowLayout`, `copyLayout`, `pasteLayout`. | **Extremely Low** (one-time setup). | **NO** | Relocate to dashboard view controls menu or eliminate if fixed task layouts replace free-form canvas. |

### Architectural Findings from Code Inspection

1. **Arbitrary Slot Injection (`beforeActions` & `extraActions`):** `ProjectList` was designed as a pure list of projects, but was contorted into a general-purpose sidebar container. `SidebarPipelineQueue` and `SidebarAIGateway` are injected together into a prop called `beforeActions` (`App.tsx:1223-1234`), which is rendered *below* the scrollable project list but *above* the footer action buttons. `PanelPicker` is injected into `extraActions` inside the bottom button group next to "Add Project".
2. **Asymmetric Render in Collapsed Mode:** When `sidebarCollapsed` is true (`App.tsx:1213-1221`):
   - `ProjectList` is **completely omitted** (`{!sidebarCollapsed && <ProjectList ... />}`).
   - `SidebarPipelineQueue` is **completely omitted** (it lives inside `ProjectList.beforeActions`).
   - `SidebarAIGateway` is rendered via `Sidebar.footer` in a special `<CollapsedView>` showing 5 vertical dots and a CPU icon.
   - Result: Collapsing the sidebar leaves a 64px rail with a logo at the top and 5 dots at the bottom. **There is no way to see what project is active or switch projects while collapsed.**
3. **Unpersisted Collapse State:** In `Sidebar.tsx:40-43`, the drag width is read from and saved to `localStorage['prep_sidebar_width']`. In `SidebarPipelineQueue.tsx:153-157`, the queue's accordion state is saved to `localStorage['prep_queue_collapsed']`. But in `App.tsx:127`:
   ```tsx
   const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
   ```
   The collapsed state is pure in-memory component state. Refreshing the browser or opening a new tab always restores the full 280px sidebar.

---

## 2. `ProjectList` Affordance Map & Backend Trace

Each row in `ProjectList.tsx` contains five distinct interaction affordances. Every affordance was traced through `useProjectManager.ts`, the REST API routers, and the backend services:

```
┌────────────────────────────────────────────────────────────────────────┐
│  [★] Project Name                      [ (o) ]  [ x ]                  │
│   │                                       │       │                    │
│   ▼                                       ▼       ▼                    │
│ Priority Cycle                       Active Toggle Delete/Archive      │
│ (none/boost/exclusive)               (active/      (inline form:       │
│                                       inactive)     purge vs lock)     │
└────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Star Icon & Priority Cycling (`onCyclePriority`)
- **UI Mechanism:** Clicking the star icon at the left of the project row invokes `handleCyclePriority(projectId)` in `useProjectManager.ts:598`.
- **States:**
  - `none`: Muted outline (`opacity-20`). Tooltip: *"Click to boost priority"*.
  - `boost`: Filled gold star (`fill-primary text-primary`). Tooltip: *"Boosted (click for exclusive priority)"*.
  - `exclusive`: Filled gold star with drop-shadow glow and a focus ring (`fill-primary drop-shadow-[0_0_4px_var(--color-primary)] ring-1 ring-primary/40 rounded-full`). Tooltip: *"Exclusive priority (click to remove)"*.
  - `deprioritized` (when *another* project is exclusive): Red outline star (`text-destructive opacity-60`). Tooltip: *"Queued — another project has exclusive priority"*.
- **Backend Trace & Reality:**
  - Handled by `api.updateProject(projectId, { config: { priority_level: next, is_starred: next !== 'none' } })`.
  - In `src/prep/api/routers/projects/crud.py:429-442`, changes to `priority_level` call `pipeline_scheduler.set_priority(project_id, new_level)`.
  - In `src/prep/services/pipeline/scheduler.py:602-710`:
    - `none`: Standard fair-share round-robin scheduling.
    - `boost`: Queue-jump priority + proportional cloud budget allocation. Multiple projects can be boosted concurrently.
    - `exclusive`: Queue-jump + **100% of cloud LLM budget**. Setting exclusive demotes all other projects to `boost`. Crucially, lines 688–707 **stamp soft-holds on every other active project across all non-embedding nodes**, halting other projects' LLM stages until exclusive work finishes.
- **Discoverability & Cognitive Mismatch:**
  - **Severe semantic collision:** In virtually all software (GitHub, browser bookmarks, file managers), a star indicates "Favorite" or "Pin to top". In SourcePrep, a star controls **background concurrency thread budgeting and holds**.
  - **Severe visual collision with Queue:** In `SidebarPipelineQueue.tsx:387`, exclusive priority is rendered as a **red star** (`text-red-500 fill-red-500`) and boost is amber. But in `ProjectList.tsx:156-161`, exclusive is **glowing gold**, while **red star** means *deprioritized/starved by someone else*! Red star means "I am in total control" in the queue, but "I am blocked" in the project list.

### 2.2 Active Status Toggle (`onToggleActive`)
- **UI Mechanism:** Toggle switch on the right side of the project row (`ProjectList.tsx:201-209`).
- **Backend Trace & Reality:**
  - Calls `api.updateProject(projectId, { config: { active } })` via `handleToggleActive` (`useProjectManager.ts:520`).
  - In `src/prep/services/project_helpers.py:230-260` (`get_project_activity_status`):
    - **Free Tier:** Active slots are capped at `_FREE_ACTIVE_SLOTS = 1`. A project is either `active` or `locked`. The toggle is disabled if the project is already active (users cannot deactivate the single active project; they can only toggle an inactive project ON, which steals the active slot via `touch=True`).
    - **Paid Tiers (Pro/Team/Enterprise):** Projects have explicit `active` or `inactive` state.
  - When deactivating (`active = false`, `src/prep/api/routers/projects/crud.py:463-503`):
    - Stops file system watcher (`_project_watchers.pop()`).
    - **Immediately cancels all running pipelines** (`cancel_fast_sync`, `cancel_deep_enrichment`).
    - Clears runtime scheduler priority (`pipeline_scheduler.set_priority(project_id, "none")`).
- **Discoverability & Risk:**
  - F-69 established that deactivating immediately aborts running pipelines with fire-and-forget. Placing an unconfirmed toggle switch on a crowded sidebar row makes accidental pipeline termination trivially easy.

### 2.3 Archive vs Delete / Purge (`onDeleteProject`, `onArchiveProject`)
- **UI Mechanism:** Hovering a project row exposes an "X" button (`ProjectList.tsx:211-222`). Clicking "X" morphs the entire row into an inline confirmation widget (`confirmingDelete` state, lines 86–133).
- **Backend Trace & Reality:**
  - **Free Tier:** Renders an explanatory note (*"Archiving locks the project but saves your index data. Deleting permanently wipes it."*) and three buttons: `Archive (Lock)`, `Delete & Purge`, and `Cancel`.
    - `Archive (Lock)`: Calls `api.archiveProject(projectId)` (`crud.py:231`). Sets `config.archived = true`. Status becomes `locked`. Index remains on disk.
    - `Delete & Purge`: Calls `api.deleteProject(projectId, purge=true)` (`crud.py:168`). Completely wipes the `.sourceprep/` directory and index files from disk.
  - **Pro Tier:** Renders *"Delete project?"* with `Delete` and `Cancel`.
    - `Delete`: Calls `api.deleteProject(projectId, purge=false)`. Unregisters the project from the registry but **leaves all index data on disk**.
- **Discoverability & Form-Factor Breakdown:**
  - Inside a 280px sidebar row, morphing into a multi-line form with up to three buttons causes dramatic vertical expansion and horizontal crampedness.
  - Asymmetry: Free-tier delete destroys disk data (`purge=true`); Pro-tier delete preserves disk data (`purge=false`). This distinction is invisible to Pro users.

### 2.4 Padlock Overlay & Selection
- If `activity_status === 'locked'` (Free tier limit exceeded or explicitly archived), lines 136–142 render a full-row lock icon overlay.
- Clicking a locked row is blocked from selecting the project; instead, it triggers `onUnarchive()` or an upgrade upsell modal.

---

## 3. The Queue Scope Mismatch & Action Safety

### 3.1 Verification of Cross-Project Scope
`SidebarPipelineQueue` is rendered inside `ProjectList` (which represents the user's workspace projects), but queries the global daemon endpoint `GET /system/pipeline-queue` (`src/prep/api/routers/queue.py:190-218`).

An inspection of `_build_queue_sync()` (`queue.py:220-343`) confirms the payload is strictly **cross-project and daemon-global**:

```python
# 1. Active runs from ALL orchestrator state machines across all projects
for (pid, group), sm in pipeline_orchestrator._runs.items():
    ...
# 1b. Active build tasks from ProgressManager across all projects
for entry in get_progress_manager().list_active():
    ...
# 2. Queued entries from scheduler nodes across all projects
for _node_id, node_info in nodes.items():
    ...
# 3. Complete compute node status map
node_summary[nid] = { ... "discovered_ceiling", "locked_until", "aimd_mode", "state", ... }
```

### 3.2 What Are Compute Nodes Doing in the Sidebar?
In `SidebarPipelineQueue.tsx:320-370`, the top section of the queue renders the `nodes` map:
```
cloud:default_ollama     2 / 51 🔒 (cap 10)
```
- This surfaces the daemon's Phase 119 AIMD latency-aware concurrency manager: in-flight requests, discovered ceiling, AIMD lock state (🔒 locked, 🔻 backing off, ↗ recovering, 📈 probing), and soft caps.
- **Finding:** Compute node throughput and cloud provider rate-limit tracking are **infrastructure-level daemon health metrics**. Placing them inside a project navigation sidebar alongside source code project names is a major abstraction leak.

### 3.3 Destructive Writes & Confirmation Guards
`SidebarPipelineQueue` exposes four write actions directly on each queue row (`SidebarPipelineQueue.tsx:413-464`):

| Action | API Call | Confirmation Guard | Side Effect on Other Projects |
|---|---|---|---|
| **Pause** | `POST /projects/{id}/pipeline/pause` | **None** (immediate execution on click). | Pauses the target project's active stage. |
| **Resume** | `POST /projects/{id}/pipeline/resume` | **None** (immediate execution on click). | Resumes execution, consuming shared worker slots. |
| **Priority** | `POST /system/pipeline-queue/priority` | **None** (immediate execution on click). | Cycling to `exclusive` **immediately stamps holds on all other projects**, starving their active builds. |
| **Cancel** | `POST /projects/{id}/pipeline/cancel` | **No dialog.** Handled by `useCancelToast` (`packages/ui/src/hooks/useCancelToast.ts`). | Cancels run immediately. Emits toast with rolling 5-minute counter offering manual switch on 2nd cancel. |

- **Finding:** A developer actively inspecting Project A sees Project B's background build in their sidebar. A single errant click on the `X` (cancel) or `Pause` icon immediately interrupts Project B's pipeline run. There is no modal confirmation, no undo window, and no scoping barrier.

### 3.4 Design Intent from Storybook
`SidebarPipelineQueue.stories.tsx` (234 LOC) contains three stories: `RandomWalkBug`, `LockedCeiling`, and `BackingOff`.
- All three stories test **node summary pills** (pre- vs post-Phase-119 AIMD scheduler state).
- **Finding:** The component's development focus was on cloud concurrency discovery and scheduler debugging rather than user navigation or queue ergonomics.

---

## 4. Sidebar Geometry & Content Budget Analysis

### 4.1 Pixel Measurements Across Viewports

Baseline measurements established in `00_EVIDENCE_baseline.md` (§2.1–§2.3) demonstrate how the 280px sidebar directly damages canvas readability:

```
At 1600×1000 (Design Target):
┌──────────┬─────────────────────────────────────────────────────────────────┐
│ Sidebar  │ Content Column: 1272px (1600 - 280 sidebar - 48 main padding)   │
│ 280px    ├───────────────────┬───────────────────┬─────────────────────────┤
│ (17.5%)  │ Col 1: 392px      │ Col 2: 392px      │ Col 3: 392px            │
│          │ (Graph Scope)     │ (Graph Enrich)    │ (Knowledge Scope)       │
│          ├───────────────────┴───────────────────┴─────────────────────────┤
│          │ Canvas Fill Rate: 59% (41% empty space / dead zones)            │
│          │ Truncation: 184px shown of 727px path string (25% visible)      │
└──────────┴─────────────────────────────────────────────────────────────────┘

At 1280×800 (Common Laptop):
┌──────────┬─────────────────────────────────────────────────────┐░░░░░░░░░░░░│
│ Sidebar  │ Content Column: 952px (1280 - 280 - 48)             │ 200px     │
│ 280px    ├───────────────────┬───────────────────┬─────────────┤ OVERFLOW  │
│ (21.8%)  │ Col 1: 392px      │ Col 2: 392px      │ Col 3: 392px│ CLIPPED   │
│          │                   │                   │ (partially  │ NO SCROLL │
│          │                   │                   │  visible)   │ PERSISTS  │
└──────────┴───────────────────┴───────────────────┴─────────────┴░░░░░░░░░░░│
```

- **Content Budget Impact:** At 1600px, the 280px sidebar is **0.71× the width of an entire panel column (392px)**. Reclaiming 224px (reducing sidebar to a 56px rail) expands the content column to 1496px, allowing three 466px columns (+19% wider per panel) or four 350px columns.
- **The 1280px Laptop Failure:** At 1280px width, `DashboardGrid` defaults to a minimum grid width of 1200px (`DashboardGrid.tsx:32`). With a 280px sidebar and 48px padding, the viewport content column is only 952px. The remaining 200px of the right-hand column overflows and is clipped with **no horizontal scrollbar** (`overflow-x-hidden`).
- **The Hand-Tuned Layout Evidence:** [`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md) (§3.4) proves that even when hand-tuned by an expert, the canvas fill rate stalled at 59% because panels could not expand horizontally into the space monopolized by the sidebar.

---

## 5. The Unmanaged Chrome Layer

Ten distinct user-interface elements live outside the panel grid in `src/prep/dashboard/src/App.tsx`. They have never been designed or managed as a cohesive system:

| # | Element | Source File & Lines | Render Position & Z-Index | Condition / Trigger | Structural Conflict |
|---|---|---|---|---|---|
| 1 | **DaemonUnhealthyBanner** | `App.tsx:1120-1125` | `fixed inset-x-0 top-0 z-[100]` | `isDaemonUnhealthy` | Collides at `top-0` with ProjectLimitBanner and UpdateBanner; masks sidebar header. |
| 2 | **ProjectLimitBanner** | `App.tsx:1099-1118` | `fixed inset-x-0 top-0 z-[95]` | `isOverProjectLimit && !dismissed` | Shares identical `top-0` coordinates with DaemonUnhealthyBanner; occluded when daemon warning fires. |
| 3 | **UpdateBanner** | `UpdateBanner.tsx:175`, `App.tsx:1098` | `fixed inset-x-0 top-0 z-[90]` | Tauri desktop app + update ready/available | Shares identical `top-0` coordinates with both banners above; occluded without vertical stacking. |
| 4 | **SyncStatusCard** | `SyncStatusCard.tsx`, `App.tsx:1269-1289` | In document flow, above grid | `projectStatus?.sync?.enabled` | Sits outside grid, pushing all panels down ~120px. **Duplicates TeamSyncIndicator.** |
| 5 | **TeamSyncIndicator** | `TeamSyncIndicator.tsx`, `App.tsx:1321` | In `ModularDashboard.headerRight` | `projectStatus?.sync?.enabled` | **Duplicates SyncStatusCard.** Renders adjacent pill badge for the identical data. |
| 6 | **Git Branch Badge** | `App.tsx:1305-1320` | In `ModularDashboard.headerRight` | `pipelineEvents?.[id]?.branch` | Ad-hoc header badge with pulse indicator for restored branch state. |
| 7 | **Toast Notification** | `Toast.tsx`, `App.tsx:1097` | `fixed bottom-6 left-1/2 -translate-x-1/2 z-[100]` | `toast !== null` | Floating pill; occludes bottom-center panels and prompt buffer. |
| 8 | **Floating Settings FAB** | `App.tsx:1192-1200` | `fixed bottom-4 right-4 z-40` | Always visible | Unanchored button; hovers over bottom-right panel contents and resize handles. |
| 9 | **SettingsOverlay** | `SettingsOverlay.tsx`, `App.tsx:1126-1190` | `fixed inset-0 z-[110]` | `settingsOpen` | Fullscreen modal overlay masking entire application. |
| 10 | **Background Overlay** | `App.tsx:1201-1206` | `fixed inset-0 z-[-1]` | `bgImage !== null` | Custom background image container. |

### 5.1 The `top-0` Collision Stack
`DaemonUnhealthyBanner` (`z-[100]`), `ProjectLimitBanner` (`z-[95]`), and `UpdateBanner` (`z-[90]`) are all coded with `className="fixed inset-x-0 top-0"`. 
- None of the banners compute dynamic top offsets or push the application viewport down.
- If two or three conditions occur simultaneously (e.g., daemon connection drops while an update is available on a project-limited account), the banners stack on top of each other at coordinates `(0, 0)`. The lower z-index banners become completely invisible and unreachable.
- Because they span `inset-x-0`, they stretch across the top of both the sidebar and the main content area, obscuring the sidebar's collapse toggle and SourcePrep logo.

### 5.2 The Remote Sync Redundancy
`SyncStatusCard` (109 LOC) renders a full-width bordered box above the panel grid displaying remote commit, sync duration, and a "Sync Now" button. Simultaneously, `ModularDashboard`'s `headerRight` renders `TeamSyncIndicator` (105 LOC), which displays an identical cloud icon, status string, and hover portal tooltip. Having both rendered on screen at the same time is a direct duplication of state.

---

## 6. Dead & Misused Code Inventory

| Artifact | Location | Measured State | Loss if Removed |
|---|---|---|---|
| **`AppShell.tabs`** | `packages/ui/src/components/navigation/AppShell.tsx:6,38` | Prop defined on `AppShellProps` (`tabs?: ReactNode`) and rendered in header slot. `App.tsx:1208` **never passes this prop**. | **None.** Completely unused dead code. |
| **`ProjectTabs`** | `packages/ui/src/components/navigation/ProjectTabs.tsx` (79 LOC) | Designed as a project-switching tab bar ("Open project tabs for quick switching"). The only non-story consumer in the entire codebase is `PinnedTextFilesPanel.tsx:78`, where it was repurposed to render open *file* tabs inside a panel. | **None for project navigation.** If file pinning survives, extract a dedicated `FileTabs` component and delete `ProjectTabs`. |
| **`sidebarCollapsed` persistence** | `src/prep/dashboard/src/App.tsx:127` | Pure React state `useState(false)`. Never written to `localStorage`. Sidebar width is persisted under `prep_sidebar_width`, but collapsed state is forgotten on every page reload. | Defect fix: persistence should be added or sidebar redesigned. |
| **`ProjectList.beforeActions`** | `packages/ui/src/components/navigation/ProjectList.tsx:24,280` | Ad-hoc slot prop created solely to inject `SidebarPipelineQueue` and `SidebarAIGateway` into the project list container. | Prune when Queue and Gateway are relocated. |

---

# Part II: Recommendations (What D1 Should Consider — Proposals & Trade-offs)

## 1. Occupant Disposition Verdicts

Based on the measurements and usage frequency, the four concerns currently forced into the 280px sidebar should be disposed as follows:

```
┌────────────────────────────────────────────────────────────────────────┐
│ DISPOSITION SUMMARY                                                    │
│                                                                        │
│ 1. Project List    ──► Demote from persistent list to Header Switcher  │
│ 2. Pipeline Queue  ──► Relocate to Global Header Pill + Drawer         │
│ 3. AI Gateway      ──► Consolidate into Global Header Health Indicator │
│ 4. Panel Picker    ──► Move to View Controls or eliminate in IA        │
└────────────────────────────────────────────────────────────────────────┘
```

1. **Project List:** Displace from the persistent sidebar. A developer selects a project once and remains in that context for hours. Project switching belongs in a compact workspace dropdown/popover in the top header or rail. Project lifecycle management (Add, Archive, Delete, Active toggle) belongs in a dedicated project settings dialog or management view.
2. **Pipeline Queue:** Displace from the sidebar. The queue is a global execution concern, not a navigation concern. Move it to the global application header as an ambient activity indicator that expands into a full slide-over drawer or dedicated view on click.
3. **AI Gateway:** Displace from the sidebar. Model slot availability is an infrastructure health property. It should be represented as a compact status dot in the header/tray next to daemon health, opening the existing `llm-status` overlay when clicked.
4. **Panel Picker:** Remove from the navigation tree. Free-form panel toggling should be replaced by task-focused layout presets (Standard vs Compact) governed by D1.

---

## 2. Queue Placement Options

Four viable placement options exist for the pipeline queue, evaluated against scope integrity, space efficiency, and action safety:

```
Option 1: Status Quo              Option 2: Header Pill + Drawer
┌──────┬──────────────────────┐   ┌───────────────────────────[ ⚡ 2 active ]┐
│ Proj │                      │   │                           ┌─────────────┐│
├──────┤   Canvas             │   │   Canvas                  │ Active Runs ││
│Queue │                      │   │                           │ Node AIMD   ││
├──────┤                      │   │                           │ Controls    ││
│ AI   │                      │   │                           └─────────────┘│
└──────┴──────────────────────┘   └──────────────────────────────────────────┘

Option 3: Dedicated Full Route    Option 4: Dual-Tier (Local + Global)
┌─────────────────────────────┐   ┌──────┬───────────────────────────────────┐
│ [Overview] [Queue] [Config] │   │ Proj │ Current Project Pipeline Status   │
├─────────────────────────────┤   ├──────┼───────────────────────────────────┤
│ Full-screen Run Table       │   │      │                                   │
│ Scheduler Node Gauges       │   │ Rail │ Canvas                            │
│ Run-over-run History Graph  │   │      │                                   │
└─────────────────────────────┘   └──────┴───────────────────────────────────┘
```

### Option 1: Retain in Left Sidebar (Status Quo with Fixes)
- **Description:** Keep the queue in the left sidebar, but collapse it by default, persist its accordion state, and move the infrastructure `nodes` summary into Settings.
- **Trade-offs:**
  - *Pros:* Zero layout disruption; minimal code changes; familiar to existing users.
  - *Cons:* Preserves the scope mismatch (global queue in local project chrome); continues to steal ~150–200px of vertical sidebar space; invisible when sidebar is collapsed; horizontal truncation (140px) remains severe.
- **Safety Fix Required:** Any write action (Pause, Cancel, Priority) must require explicit confirmation to avoid accidental cross-project disruption.

### Option 2: Global Header Activity Pill & Slide-Over Drawer (Recommended)
- **Description:** 
  - Place a unified activity indicator in the top application header:
    - *Idle:* Subtle indicator (`All pipelines idle · 0 in queue`).
    - *Active:* High-contrast pulsing pill displaying active stage, worker count, and project name (`⚡ SourcePrep: Fast Sync (3/10) · 1 queued`).
  - Clicking the pill opens a 380px slide-over **Activity Drawer** from the right:
    - Shows all active runs, queued runs, and compute node AIMD meters.
    - Houses Pause, Resume, Cancel (with confirmation dialog), and Priority controls.
- **Trade-offs:**
  - *Pros:* Completely eliminates the scope mismatch; frees 100% of the sidebar space for navigation; survives sidebar collapse; provides ample horizontal width (380px) to display full file paths, stage names, and durations without truncation; centralizes destructive actions in a dedicated management drawer with confirmation modals.
  - *Cons:* Requires one click to access pause/cancel controls when a run is active.

### Option 3: Dedicated "Workflows & Pipelines" Top-Level Route
- **Description:** Elevate the queue into a first-class route/page alongside the dashboard (`Dashboard` | `Workflows` | `Settings`).
  - The Workflows view consumes the rich backend data currently ignored by the frontend: `/pipeline/history` (run-over-run history), `/pipeline/runs/{id}` (manifests), and real-time node AIMD throughput curves.
- **Trade-offs:**
  - *Pros:* Transforms an unrendered backend capability into a major product feature; gives power users full visibility into multi-project scheduling, worker allocation, and ghost locks.
  - *Cons:* Removes live pipeline progress from the immediate peripheral view of the developer working on code graphs.

### Option 4: Dual-Tier Model (Local Pipeline Bar + Global Drawer)
- **Description:** 
  - The currently active project's pipeline status is rendered directly in the project header/banner (e.g., above Graph Enrichment).
  - Background runs for *other* projects only appear in a global notification drawer.
- **Trade-offs:**
  - *Pros:* Cleanest cognitive separation: you only see what matters to the project you are currently viewing; prevents any accidental cross-project cancellations.
  - *Cons:* Higher UI complexity; developer cannot see why local jobs are queued behind background jobs without opening the global drawer.

---

## 3. Sidebar Cost/Benefit & Pixel Budget Alternatives

Evaluating four concrete sidebar configurations against the 1600px and 1280px viewports:

| Configuration | Sidebar Width | Content Column (1600px) | 3-Column Panel Width | Content Column (1280px) | Readability & Truncation Impact |
|---|---|---|---|---|---|
| **A. Status Quo (Persistent 280px)** | 280px | 1272px | **392px** | 952px | **Fails on 1280px** (clips 200px). Severe text truncation (184px/727px visible). 280px locked to rare actions. |
| **B. Slim Icon Rail (56px)** | 56px | 1496px | **466px** (+19%) | 1176px | **Solves 1280px overflow**. Reclaims 224px. Panels gain +74px width, eliminating truncation for standard paths and stage names. |
| **C. Responsive Rail (240px desktop / 56px laptop)** | 240px (≥1440px) / 56px (<1440px) | 1312px (1600px) / 1496px (rail) | **405px** (desktop) / **466px** (rail) | 1176px | Preserves expanded sidebar on ultra-wide displays while automatically protecting 1280px laptops from clipping. |
| **D. Pure Top Bar (0px sidebar)** | 0px | 1552px | **485px** (+24%) | 1232px | Maximizes canvas width. Panels gain +93px each. Project switcher becomes a standard top-left dropdown. |

### Redesigning the Collapsed Rail Behavior
If a sidebar or rail is retained, its collapsed mode must be rewritten:
1. **Never unmount navigation:** The collapsed rail must render the active project's avatar/monogram icon.
2. **Project Switcher Popover:** Clicking the active project icon in the rail must open a floating project switcher dropdown.
3. **Ambient Badges:** Display a mini pulsing badge on the rail when background pipelines are active.
4. **Persist State:** Persist the collapsed state in `localStorage['prep_sidebar_collapsed']`.

---

## 4. Chrome Layer Architecture Proposal

To eliminate the top-0 collision stack and duplicate cards, the chrome layer should be consolidated into two coordinated systems:

```
┌────────────────────────────────────────────────────────────────────────┐
│ SYSTEM BANNER MANAGER (Pushes viewport down dynamically)              │
│ [ ⚠ Connection to SourcePrep daemon lost. Reconnecting... (z-100)    ] │
├────────────────────────────────────────────────────────────────────────┤
│ APPLICATION TOP BAR (Height: 48px)                                     │
│ [SourcePrep Logo] [Project Switcher ▾] ── [⚡ Active Run] [☁ Synced] [⚙]│
├────────────────────────────────────────────────────────────────────────┤
│ WORKSPACE CANVAS / PANELS                                              │
│                                                                        │
└────────────────────────────────────────────────────────────────────────┘
```

1. **System Banner Manager (`BannerStack`):**
   - Replace the three uncoordinated `fixed inset-x-0 top-0` elements with a single managed stack.
   - Priority hierarchy:
     1. `DaemonUnhealthyBanner` (Critical system outage — red)
     2. `ProjectLimitBanner` (License barrier — amber)
     3. `UpdateBanner` (Non-blocking application update — blue)
   - The banner manager must sit in normal document flow above the application header (or compute dynamic padding), pushing the viewport down so no navigation chrome is obscured.
2. **Deduplicate Remote Sync:**
   - **Delete `SyncStatusCard`** from above the panel grid. It occupies ~120px of prime vertical canvas space for a status that is static 99% of the time.
   - **Retain `TeamSyncIndicator`** in the top chrome bar. Clicking the indicator opens the sync details (commit hash, time behind, Sync Now button) inside a clean popover.
3. **Relocate Settings FAB:**
   - Remove the unanchored floating button at `fixed bottom-4 right-4`.
   - Place Settings in the top-right header or at the bottom of the navigation rail alongside user/license indicators.

---

## 5. Compact Sidebar Options

Compact is defined as a **monitor surface** answering *"is it fresh, is it running, is anything broken"* with a deliberately reduced information set.

Three structural options for the sidebar in Compact mode:

```
Compact Option A: Zero Sidebar     Compact Option B: Mini Rail   Compact Option C: Single Column
┌───────────────────────────────┐  ┌────┬──────────────────────┐  ┌───────────────────────────┐
│ [Project ▾]    [Status: Fresh]│  │    │ Project Monitor Card │  │ [Project ▾]               │
├───────────────────────────────┤  │Mini│ ──────────────────── │  │ ───────────────────────── │
│ Pipeline Progress (if active) │  │Rail│ Freshness & Health   │  │ ⚡ Active Pipeline Progress│
│ Health & Alerts Overview      │  │    │                      │  │ ───────────────────────── │
└───────────────────────────────┘  └────┴──────────────────────┘  │ Freshness & Immune Alerts │
                                                                  └───────────────────────────┘
```

1. **Option A: Zero Sidebar (Embedded Monitor View):**
   - Completely eliminate the sidebar (`display: none`).
   - Project selection is handled by a compact dropdown in the header (`SourcePrep ▾`).
   - The entire viewport is dedicated to the monitor cards.
   - **Future-proofing:** This model translates directly into a VS Code extension webview (~300–400px width) or desktop menubar window.
2. **Option B: 48px Mini Rail (Dashboard Mode):**
   - If Compact is an in-browser dashboard mode, collapse the sidebar into an icon-only 48px rail.
   - Shows active project monogram, a green/amber traffic light for index health, and a settings gear.
3. **Option C: Unified Single-Column Stream:**
   - Merge sidebar and canvas into a single scrollable feed (360–400px wide).
   - Top: Project selector and pipeline status.
   - Middle: Graph freshness and active stage progress.
   - Bottom: Immune system alerts and audit warnings.

---

## 6. Dead Code Cleanup Plan

Before implementing the new IA, the following verified dead and vestigial code should be pruned:

1. **Delete `AppShell.tabs`:** Remove the `tabs` prop from `AppShellProps` and line 38 of `AppShell.tsx`.
2. **Decommission `ProjectTabs` as a Navigation Component:**
   - In `packages/ui/src/components/project/PinnedTextFilesPanel.tsx:78`, extract an internal `FileTabs` component or inline tab strip.
   - Remove `ProjectTabs` from `packages/ui/src/components/navigation/index.ts`.
3. **Persist Sidebar Collapse State:**
   - Add `localStorage.getItem('prep_sidebar_collapsed')` to `App.tsx:127`.
4. **Remove `ProjectList.beforeActions`:**
   - When `SidebarPipelineQueue` and `SidebarAIGateway` are moved out of the sidebar, remove the `beforeActions` prop from `ProjectList.tsx`.

---

## 7. Key Decisions for D1

The D1 design brief must resolve three explicit forks based on these findings:

1. **Fork 1: Sidebar vs Top Bar for Project Selection**
   - *Option 1A:* Retain a persistent 56px icon rail with flyout project switcher.
   - *Option 1B:* Eliminate the vertical sidebar entirely in favor of a 48px top header bar containing the project selector.
2. **Fork 2: Queue Surface Placement**
   - *Option 2A:* Global header activity pill opening a 380px slide-over Activity Drawer (recommended).
   - *Option 2B:* Dedicated top-level "Workflows & Pipelines" route with full run history.
3. **Fork 3: Priority Control Exposure**
   - *Option 3A:* Completely remove priority cycling stars from project rows; relocate scheduler priority to the Queue Activity Drawer with explicit labels ("Boost", "Exclusive").
   - *Option 3B:* Retain priority controls inside Project Settings rather than on primary project cards.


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

### Specific to R6

- **Your "Global Header Activity Pill & Slide-Over Drawer" recommendation
  is unaffected** by the arrangement decision and reads as the strongest
  answer to the queue's scope mismatch. It also survives Compact better
  than a sidebar does.
- **Compact is now concretely a small desktop-app window**, not a
  breakpoint. At that size a 280px sidebar is most of the window, so
  §4.5 becomes a forcing question rather than a hypothetical: does
  Compact have a sidebar at all, or a single header row? Please state a
  target window size.
- **The `PanelPicker` is going away** with arrangement and persistence.
  It is currently injected into `ProjectList` via `extraActions`; that
  slot and its plumbing can be removed. If that changes your sidebar
  disposition table, please update it.
- **Band B (the four collapsed stubs)** — with the grid becoming fixed,
  relocating `mcp-snippet` and `log-console` out of the panel system
  into chrome or a drawer is now cheaper, not harder. Worth revisiting
  if you hedged.

### Content review — 2026-09-04

**Verdict: accept.**

**The Option 2 header-pill + slide-over drawer is the strongest
structural proposal in the research set.** It resolves the scope
mismatch cleanly (a global concern gets global chrome rather than
per-project chrome), reclaims sidebar width, survives sidebar collapse,
and gives the queue 380px — enough to show full paths, which directly
addresses the truncation in baseline §3.1. It also survives Compact
better than any sidebar-based option, which matters now that Compact is
a small desktop-app window rather than a breakpoint.

**Convergence `D1` should notice:** your drawer, R3's T20 verdict
(daemon logs are an incident tool that should expand on demand, not
occupy permanent space), and R2's `keep` on `log-console` all point at
the same missing primitive — **an on-demand incident surface**. Three
independent tracks arrived at it. `D1` should treat that as one design
element, not three.

**Still outstanding** (from the feedback section above): a target window
size for Compact, and whether the cross-project queue belongs in it. I
lean yes — "what is the daemon doing right now, across everything" is
close to the purest monitor question available, and R3's amended set
puts agent-supervision at its centre. Make the argument either way.
