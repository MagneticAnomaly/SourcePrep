# D1a — Proposals: Two-Left-Panels Architecture & Project Operations Overlay

**Status:** Completed Proposal, 2026-09-10  
**Origin:** Founder directive (2026-09-10) and UX scoping session  
**Input to:** [`D1_design-pass-brief.md`](D1_design-pass-brief.md)  
**Detailed Technical Specification:** [`.handoff/HANDOFF-PHASE150-TWO-LEFT-PANELS-OPERATIONS-OVERLAY-2026-09-10.md`](../../.handoff/HANDOFF-PHASE150-TWO-LEFT-PANELS-OPERATIONS-OVERLAY-2026-09-10.md)  
**Related Documents:**
- Addendum: [`D1a_ADDENDUM_two-left-panels.md`](D1a_ADDENDUM_two-left-panels.md)
- Research Findings: [`R6_FINDINGS_sidebar-queue.md`](R6_FINDINGS_sidebar-queue.md)
- Baseline Facts: [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md)

---

## 1. Overview & Core Architecture

Responding to the requirements in [`D1a_ADDENDUM_two-left-panels.md`](D1a_ADDENDUM_two-left-panels.md), this document establishes the architecture for the two-panel left edge:

1. **Panel 1 — Persistent Left Sidebar (~280px):**
   Retains the existing left panel layout as the clean workspace anchor. Strip out inline deletion widgets, sprawling wave grids, and unconfirmed toggles. It serves strictly as a project list and high-level health column.
2. **Panel 2 — Project Operations Overlay (~340px–380px):**
   A dedicated, collapsible flyout panel anchored to the right border of Panel 1 (`left: 280px`).
3. **Canvas Impact — Float Over, Do Not Push:**
   Panel 2 floats directly **over** the main dashboard canvas (`position: fixed`, `z-index: 30`, box-shadow). It **does not push or resize the canvas**, preventing layout reflow, column recalculation, or graph jumps when opened or closed.
4. **Dedicated Home for the Heavy-Duty Reverse Engineering Pipeline:**
   Panel 2 provides the wide, dedicated surface required to safely gate, launch, and monitor the new frontier reverse-engineering pipeline (Archeology), while housing all granular checkboxes, metadata labels, active MCP telemetry, and danger-zone actions.

---

## 2. Visual Layout & Spatial Anatomy

```
┌────────────────────┬───────────────────────────────────────┬────────────────────────────────────────────────────────┐
│ EXISTING LEFT      │ COLLAPSIBLE OPERATIONS OVERLAY        │ MAIN DASHBOARD CANVAS                                  │
│ PANEL (~280px)     │ (~340px–380px, FLOATS OVER CANVAS)    │ (Zero reflow / zero column jumping)                    │
├────────────────────┼───────────────────────────────────────┼────────────────────────────────────────────────────────┤
│ [Logo] SourcePrep  │ ┌───────────────────────────────────┐ │                                                        │
│                    │ │ PROJECT: SourcePrep            [✕]│ │ [Graph Scope]         [Enrichment]      [Atlas]        │
│ PROJECTS           │ │ /Volumes/4TB-BAD/.../CoDRAG       │ │                                                        │
│                    │ ├───────────────────────────────────┤ │                                                        │
│ > SourcePrep  [⚙❯]─┼─► TOGGLES & BACKGROUND TASKS        │ │                                                        │
│   OkHttp           │ │  [x] Serve MCP Daemon             │ │                                                        │
│   Bat              │ │  [x] File Watcher (Auto-index)    │ │                                                        │
│   Alamofire        │ │  [ ] Dynamic Dispatch Edges       │ │                                                        │
│                    │ │  Priority: (•) Standard ( ) Boost │ │                                                        │
│                    │ ├───────────────────────────────────┤ │                                                        │
│                    │ │ ⚡ REVERSE-ENGINEER (FRONTIER)     │ │                                                        │
│                    │ │  Heavy-Duty Application Modeler   │ │                                                        │
│                    │ │  Status: Not run · Consent req.   │ │                                                        │
│                    │ │  Clusters: 8 subsystems detected  │ │                                                        │
│                    │ │  Tokens: ~420k est. (128k window) │ │                                                        │
│                    │ │  [ Launch Preflight & Consent… ]  │ │                                                        │
│                    │ ├───────────────────────────────────┤ │                                                        │
│                    │ │ STANDARD PIPELINE                 │ │                                                        │
│                    │ │  Status: Idle · 14,200 entities   │ │                                                        │
│                    │ │  [ Run Fast Sync ] [ Re-index ]   │ │                                                        │
│                    │ ├───────────────────────────────────┤ │                                                        │
│                    │ │ ACTIVE MCP CLIENTS                │ │                                                        │
│                    │ │  ● Cursor (connected · 12 tools)  │ │                                                        │
│                    │ │  ○ Claude Desktop (idle)          │ │                                                        │
│                    │ ├───────────────────────────────────┤ │                                                        │
│                    │ │ DANGER ZONE                       │ │                                                        │
│                    │ │  [ Archive Project ]              │ │                                                        │
│                    │ │  [ Delete & Purge Index… ]        │ │                                                        │
│                    │ └───────────────────────────────────┘ │                                                        │
│                    │   ▲ (Z-30, Soft Shadow, Floating)   │ │                                                        │
└────────────────────┴───┴───────────────────────────────────┴────────────────────────────────────────────────────────┘
```

---

## 3. Pixel Budgets Across Breakpoints

| Viewport Width | Overlay State | Left Sidebar | Overlay Width | Main Canvas Remaining | Canvas User Experience |
|---|---|---|---|---|---|
| **1600px (Desktop)** | **Closed** | 280px | 0px | **1320px** | Generous 3-column layout @ 420px each. Zero clipping. |
| **1600px (Desktop)** | **Open (Floating)** | 280px | 360px (Floats above) | **1320px (Preserved)** | Canvas stays stable; user configures overlay without loss of context. |
| **1280px (Laptop)** | **Closed** | 280px | 0px | **1000px** | Clean 2-column or 3-compact column layout. **Fixes the 200px overflow clipping defect.** |
| **1280px (Laptop)** | **Open (Floating)** | 280px | 360px (Floats above) | **1000px (Preserved)** | Floats over first canvas column; easily dismissed with Escape or clicking canvas. |
| **Compact (<900px)** | **Open** | 0px (Hidden) | 100% Sheet | Full window | Converts to a full-screen drawer or modal sheet on small desktop windows. |

---

## 4. Full Specification

For the complete interaction details, component props, state machine wiring, and code touch sites, consult the comprehensive handoff document:
👉 [`.handoff/HANDOFF-PHASE150-TWO-LEFT-PANELS-OPERATIONS-OVERLAY-2026-09-10.md`](../../.handoff/HANDOFF-PHASE150-TWO-LEFT-PANELS-OPERATIONS-OVERLAY-2026-09-10.md)
