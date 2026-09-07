# Phase 148 — Serve vs Build, Per-Project Controls & Global Resource Toggles

**Status:** Research phase — design seeds for Phase 150 integration.
**Date:** 2026-09-07
**Author:** Devin research pass (codebase + external tool survey)
**Companion docs:** `RESEARCH_global-orchestration-and-state-machine.md` (S0 state machine), `README.md`, `RESEARCH_QUESTIONS.md`
**Related phases:** Phase 150 (Dashboard IA Redesign), Phase 145 (Pipeline UI Reliability), Phase 91 (Queue Refinement), Phase 117 (Rebuild Granularity)

---

## 0. TL;DR

SourcePrep currently has a **single binary toggle** per project: `config.active = true/false`. This controls everything — building, serving, watcher, pipeline. There is no way to say "serve this project's index to my agent but don't build it" or "build this project but don't serve it." There is also no way to globally pause just LLM calls while letting Rust/embedding stages continue, or to pause all building while keeping the daemon alive for MCP queries.

This document proposes splitting the single toggle into **two orthogonal axes** (Serve and Build) at both the global and per-project level, plus **resource-type toggles** (LLM / Embedding / Rust) that can be globally paused independently. This feeds directly into the Phase 150 dashboard redesign as a first-class control surface.

---

## 1. What We Have Today (Current State)

### 1.1 The single binary toggle: `config.active`

**Files:** `src/prep/services/project_helpers.py:180-189`, `src/prep/api/routers/projects/crud.py:300-305`

```python
def is_project_active(project: Project) -> bool:
    if is_project_archived(project):
        return False
    cfg = project.config if isinstance(project.config, dict) else {}
    return cfg.get("active", True)
```

Activity status values:
| Status | Tier | Meaning |
|---|---|---|
| `active` | All | Full functionality: build, pipeline, watcher, MCP serve |
| `inactive` | Pro+ | No auto-sync, manual-only. MCP still serves existing index. |
| `locked` | Free | Archived — fully locked, requires Pro to unlock |

**What the toggle controls today:**
- `ActiveProjectGuard` in `state_machine.py:234-247` blocks `Event.START` for inactive projects — so the pipeline can't start new runs.
- The watcher checks `_is_fast_sync_auto()` which reads `auto_config` — but the watcher itself is started/stopped based on project activity.
- The MCP server (`server.py:787-790`) filters to `active` and `inactive` projects — so `inactive` projects ARE still served to MCP. `locked` projects are excluded.
- Deactivating a project cancels all running pipelines (`useProjectManager.ts:542-546`).

**The problem:** This is a single axis. "Inactive" means "no auto-sync, manual-only" — but manual builds still work. There's no "serve only, never build" state. There's no "build but don't serve" state (though that's less useful). And there's no way to say "this project's index is frozen — serve it as-is, don't even let the user trigger a manual rebuild."

### 1.2 The per-project auto_config (build mode per group)

**File:** `src/prep/core/watcher.py`, `src/prep/services/pipeline/orchestrator.py:1968-2063`

Each project has an `auto_config` with per-group settings:
```
auto_config: {
    fastSync: "auto" | "manual",
    deepEnrichment: "auto" | "manual",
    finalize: "auto" | "manual",
}
```

- `auto`: watcher detects file changes and triggers the group automatically.
- `manual`: user must click "Update" or "Rebuild" to trigger the group.

This is **build-mode granularity**, not a serve/build split. It controls *when* building happens, not *whether* the index is served.

### 1.3 The stage resource types (Rust / Embedding / LLM)

**File:** `src/prep/services/pipeline/stages.py:161-182`

The 15 stages map to 3 resource types:

| Stage | Group | Resource Type | LLM? | Deterministic? |
|---|---|---|---|---|
| structural | Fast Sync | **Rust** | No | Yes (seconds) |
| inferred_edges | Fast Sync | **LLM** | Yes | No |
| catalogue | Fast Sync | **LLM** | Yes | No |
| validation | Fast Sync | **Rust** | No | Yes |
| knowledge | Fast Sync | **Embedding** | No (ONNX) | Yes |
| enrichment | Deep Enrich | **LLM** | Yes | No |
| group_reasoning | Deep Enrich | **LLM** | Yes | No |
| clustering | Deep Enrich | **LLM** | Yes | No |
| deepening | Deep Enrich | **LLM** | Yes | No |
| deep_knowledge | Deep Enrich | **Embedding** | No (ONNX) | Yes |
| atlas | Finalize | **LLM** | Yes | No |
| rules | Finalize | **Rust** | No | Yes |
| concepts | Finalize | **LLM** | Yes | No |
| audit | Finalize | **LLM** | Yes | No |
| antibodies | Finalize | **Rust** | No | Yes |

**Summary by resource type:**
- **Rust stages (4):** structural, validation, rules, antibodies — CPU-only, no GPU contention, seconds to complete. These are the cheapest stages and can always run.
- **Embedding stages (2):** knowledge, deep_knowledge — ONNX/CoreML/CUDA, separate from LLM server. Can run in parallel with LLM stages. Cost is compute + memory, not LLM API credits.
- **LLM stages (9):** inferred_edges, catalogue, enrichment, group_reasoning, clustering, deepening, atlas, concepts, audit — these are the expensive stages that compete for LLM server slots (Ollama/LM Studio/cloud). This is where API credits get burned.

**The insight:** If LLM credits run out, the 4 Rust stages and 2 embedding stages can still run. A global "LLM pause" that blocks only LLM-queue stages would let the pipeline make progress on the cheap stages while waiting for LLM availability to return. This is a meaningful capability — a project could complete Fast Sync's structural + validation + knowledge stages (3 of 5) even with no LLM access.

### 1.4 The MCP serve path (what "serving" means)

**File:** `src/prep/mcp/server.py:780-809`

The MCP server's `prep()`, `prep_search()`, `prep_impact()`, `prep_audit()`, `prep_concepts()`, `prep_observe()` tools all read from the existing index on disk. They do NOT make LLM calls. They do NOT trigger pipeline runs. They are pure read-only queries against the structural graph, embeddings, and enriched data.

The MCP server filters projects by `activity_status in ("active", "inactive")` — so `inactive` projects are still served. Only `locked` (archived) projects are excluded.

**This means the serve/build split already partially exists:** `inactive` projects are "serve only" (MCP serves, but no auto-build). The problem is that manual builds still work for inactive projects, and the UI doesn't frame it as "serve only" — it frames it as "inactive."

### 1.5 What the dashboard shows today

From Phase 150 R6 findings:
- The project list has a toggle switch (active/inactive) on each row.
- The star icon cycles priority (none/boost/exclusive).
- There is no "serve only" indicator. There is no "build paused" indicator.
- The AI Gateway sidebar widget shows LLM slot health but has no pause/control capability.
- The pipeline queue shows running/paused/queued states but has no global controls.

---

## 2. The Proposed Model: Two Orthogonal Axes + Resource Toggles

### 2.1 The serve/build matrix

Instead of a single `active` flag, each project has two independent flags:

| | Build ON | Build OFF |
|---|---|---|
| **Serve ON** | **Full mode** — index is served to MCP, pipeline can build. This is today's `active`. | **Serve-only mode** — index is served to MCP, no building at all. Watcher disabled, manual rebuilds blocked. The project is a read-only knowledge base. |
| **Serve OFF** | **Build-only mode** — pipeline can build, but MCP doesn't serve this project's index. Useful for background reindexing of projects you're not currently working with. | **Fully off** — not served, not building. Equivalent to today's `inactive` with no manual builds, or `archived`. |

**Why this matters:**
- **Serve-only** is the most important new state. It lets users keep their agent fed with context while preventing accidental builds that burn LLM credits. This is exactly the "I ran out of cloud credits" scenario — switch affected projects to serve-only, keep working with existing context.
- **Build-only** is less common but useful for background reindexing: you have 10 projects, you're working on 2, the other 8 can rebuild in the background without polluting your MCP context.
- **Fully off** replaces today's `inactive` for the "I don't care about this project right now" case.

### 2.2 Global resource toggles (LLM / Embedding / Rust)

In addition to per-project serve/build, there are **global resource toggles** that control which resource types are allowed to run:

| Toggle | Default | What it blocks | What continues |
|---|---|---|---|
| **LLM** | ON | All 9 LLM-queue stages (inferred_edges, catalogue, enrichment, group_reasoning, clustering, deepening, atlas, concepts, audit) | Rust stages, embedding stages, MCP serving |
| **Embedding** | ON | knowledge + deep_knowledge stages | Rust stages, LLM stages (if LLM is ON), MCP serving |
| **Rust** | ON | structural, validation, rules, antibodies stages | LLM stages, embedding stages, MCP serving |

**Use cases:**
- **LLM OFF, others ON:** Cloud credits exhausted. Pipeline continues with Rust + embedding stages. Fast Sync can complete 3 of 5 stages (structural, validation, knowledge). The project's structural graph and embeddings stay fresh even without LLM access.
- **Embedding OFF:** GPU memory is full (can't load the ONNX model). LLM stages still work if LLM is on. Structural + validation still work.
- **Rust OFF:** Rarely needed, but useful if the Rust engine is crashing or if you want to force only LLM-based enrichment.
- **All OFF:** Equivalent to "pause all building" — the daemon becomes serve-only globally. MCP continues. This is the S0 PAUSED_ALL state from the global state machine research.

**Interaction with S0 (global state machine):**
- S0's PAUSING_ALL/PAUSED_ALL state is equivalent to all three resource toggles OFF.
- S0's DEGRADED state could be triggered by LLM OFF (LLM endpoint unavailable) while Embedding and Rust remain ON.
- The resource toggles are the **mechanism** S0 uses to implement its states. S0 doesn't need separate logic — it just sets the toggles.

### 2.3 Global serve/build mode

In addition to per-project serve/build, there's a **global mode** that affects all projects:

| Mode | Behavior |
|---|---|
| **Serve + Build** | Default. All active projects can build and serve. |
| **Serve only** | Global pause of all building. All projects become serve-only regardless of their per-project setting. Daemon stays alive for MCP. Equivalent to S0 PAUSED_ALL. |

This is the "emergency stop" button: one click pauses all building across all projects while keeping the daemon alive for read-only MCP queries. Individual projects can still be set to serve-only permanently, but the global mode is the system-wide switch.

---

## 3. How This Maps to the Existing Architecture

### 3.1 Per-project serve/build flags

**Current:** `config.active: bool` (single flag)
**Proposed:** `config.serve: bool` + `config.build: bool` (two flags)

**Backward compatibility:**
- `config.active = True` maps to `serve=True, build=True`
- `config.active = False` maps to `serve=True, build=False` (today's "inactive" = serve-only)
- `config.archived = True` maps to `serve=False, build=False` (today's "locked")

**Migration:** On daemon startup, projects without `serve`/`build` fields get them derived from `active`/`archived`. No data loss.

**Where the flags are checked:**
- `ActiveProjectGuard` in `state_machine.py` → becomes `BuildGuard`: blocks `Event.START` when `build=False`
- MCP server's project filter → checks `serve` instead of `activity_status`
- Watcher → checks `build` before starting; disabled when `build=False`
- Manual rebuild endpoints → check `build` before allowing

### 3.2 Global resource toggles

**Current:** No global resource toggles. The scheduler manages per-node capacity but doesn't have a "block all LLM" mode.
**Proposed:** Three booleans on the scheduler (or on S0): `llm_enabled`, `embedding_enabled`, `rust_enabled`.

**Where they're checked:**
- `PipelineScheduler.acquire()` → checks the resource toggle for the stage's queue type before allowing acquisition
- `PipelineScheduler.acquire_request()` → checks `llm_enabled` before allowing LLM request gating
- Workers → check the toggle before starting work (belt-and-suspenders with the scheduler check)

**Interaction with existing scheduler features:**
- Swarm windows: if `llm_enabled=False`, swarm windows can't open (all swarm-capable stages are LLM stages)
- AIMD: if `llm_enabled=False`, AIMD backoff is irrelevant (no LLM calls being made)
- Holds: the existing hold mechanism can be reused — setting `llm_enabled=False` is equivalent to setting a global hold on all LLM nodes

### 3.3 Global serve/build mode

**Current:** No global mode. S0 (proposed in companion doc) would provide this.
**Proposed:** S0's `PAUSED_ALL` state = global "serve only" mode. S0's `NORMAL` state = "serve + build" mode.

The global mode is **additive** to per-project settings: if the global mode is "serve only," all projects are serve-only regardless of their per-project `build` flag. When the global mode returns to "serve + build," each project's per-project `build` flag takes effect again.

---

## 4. UI/UX Design Seeds (for Phase 150 integration)

### 4.1 The global control bar

A persistent bar at the top of the dashboard (or in the header) that shows the system mode and provides global controls. This is the S0 state machine's UI surface.

```
┌──────────────────────────────────────────────────────────────────────┐
│  [SourcePrep]          System: NORMAL          [LLM: ON] [Emb: ON]   │
│                        All systems running     [Rust: ON] [Pause All]│
└──────────────────────────────────────────────────────────────────────┘
```

**Degraded state:**
```
┌──────────────────────────────────────────────────────────────────────┐
│  [SourcePrep]    ⚠ DEGRADED — LLM endpoint unreachable               │
│                   Auto-recovery: polling every 60s (3/3 failures)     │
│                   [LLM: OFF] [Emb: ON] [Rust: ON] [Resume All]       │
└──────────────────────────────────────────────────────────────────────┘
```

**Paused state:**
```
┌──────────────────────────────────────────────────────────────────────┐
│  [SourcePrep]    ⏸ PAUSED — User initiated                            │
│                   Daemon serving. No building.                        │
│                   [Resume All]                                        │
└──────────────────────────────────────────────────────────────────────┘
```

**Design principles:**
- The bar is always visible — it's the system's heartbeat.
- Color communicates state: green (normal), amber (degraded), red (emergency), gray (paused).
- The resource toggles are individual pills that can be clicked to toggle.
- "Pause All" is the one-click emergency stop. "Resume All" is the one-click recovery.
- The reason string explains *why* the system is in its current state.

### 4.2 Per-project controls (in the project list / sidebar)

Each project row gets two toggle indicators instead of one:

```
┌──────────────────────────────────────────────────────────────────────┐
│  [★] Project Name              [Serve: ON] [Build: ON]    [⋯]        │
│       Last built: 2h ago                                             │
└──────────────────────────────────────────────────────────────────────┘
```

**Serve-only project:**
```
┌──────────────────────────────────────────────────────────────────────┐
│  [★] Project Name              [Serve: ON] [Build: OFF]   [⋯]        │
│       Index frozen — serving existing context                        │
└──────────────────────────────────────────────────────────────────────┘
```

**Design principles:**
- Two small toggle pills, not a single switch. The user can independently control serve and build.
- The status line below the name explains the current state in plain language.
- "Index frozen" communicates that the index won't change — the user knows their agent's context is stable.
- The `⋯` menu contains: archive, delete, path settings, auto_config (per-group build mode).

**Compact view (Phase 150 Compact surface):**
In the compact/monitor view, the per-project controls collapse to a single status icon:
```
●  Project A — serving + building
◐  Project B — serving only (index frozen)
○  Project C — off
```

### 4.3 The resource toggle panel (settings or header dropdown)

A more detailed view of the resource toggles, accessible from the global control bar or settings:

```
┌─────────────────────────────────────────────────┐
│  Resource Controls                              │
├─────────────────────────────────────────────────┤
│  LLM Stages (9)                    [ ON / OFF ]│
│  ├─ inferred_edges, catalogue,                  │
│  │  enrichment, group_reasoning,                │
│  │  clustering, deepening, atlas,               │
│  │  concepts, audit                             │
│  │  → Blocks: Ollama, LM Studio, cloud APIs    │
│  │                                              │
│  Embedding Stages (2)               [ ON / OFF ]│
│  ├─ knowledge, deep_knowledge                   │
│  │  → Blocks: ONNX/CoreML/CUDA embedder        │
│  │                                              │
│  Rust Stages (4)                   [ ON / OFF ]│
│  ├─ structural, validation, rules,              │
│  │  antibodies                                  │
│  │  → Blocks: Rust engine (CPU-only)           │
│  │                                              │
│  ─────────────────────────────────────────────  │
│  When LLM is OFF:                               │
│  ●  Rust + Embedding stages continue            │
│  ●  MCP serving continues                       │
│  ●  Pipeline pauses at LLM stages               │
│  ●  Auto-recovery polls LLM health              │
└─────────────────────────────────────────────────┘
```

### 4.4 Blue sky: the "cost dashboard" concept

A longer-term vision: a panel that shows the **cost implications** of building, so users can make informed decisions about when to build.

```
┌─────────────────────────────────────────────────┐
│  Build Cost Estimate                            │
├─────────────────────────────────────────────────┤
│  Project: my-app                                │
│  Changed files: 12                              │
│                                                 │
│  If you rebuild now:                            │
│  ├─ Rust stages:     ~3s    (free)              │
│  ├─ Embedding:       ~12s   (free, local)       │
│  ├─ LLM stages:      ~$0.42 (Ollama Cloud)      │
│  │  └─ 9 stages × ~46 files × $0.001/file      │
│  └─ Total:           ~15s   ~$0.42              │
│                                                 │
│  [Build Now]  [Serve Only]  [Schedule for 2am]  │
└─────────────────────────────────────────────────┘
```

This is a **seed**, not a v1 feature. But it illustrates the direction: the serve/build decision becomes a **cost-aware** decision, not just a binary toggle. The user can see "this rebuild will cost $0.42 in cloud credits" and decide whether to proceed.

### 4.5 Blue sky: the "freshness envelope" indicator

SourcePrep's `prep()` MCP tool already includes a freshness envelope in its response — it tells the agent how stale the index is. The dashboard should surface this too:

```
┌─────────────────────────────────────────────────┐
│  Context Freshness                              │
├─────────────────────────────────────────────────┤
│  Project: my-app                                │
│                                                 │
│  Structural graph:   ● Fresh (2m ago)           │
│  Embeddings:         ● Fresh (2m ago)           │
│  Epistemic enrich:   ◐ Stale (4h ago)           │
│  │  └─ 12 files changed since last enrich       │
│  Atlas/modules:      ◐ Stale (4h ago)           │
│  Concepts:           ● Fresh (yesterday)        │
│  Audit:              ● Fresh (yesterday)        │
│                                                 │
│  [Rebuild Stale]  [Serve As-Is]                 │
└─────────────────────────────────────────────────┘
```

This connects to the serve/build decision: the user can see exactly what's stale and decide whether to rebuild or serve as-is. The agent is already getting this information via MCP — the human should see it too.

### 4.6 Blue sky: per-project LLM budget

A per-project LLM budget that automatically pauses building when the budget is exhausted:

```
┌─────────────────────────────────────────────────┐
│  Project: my-app                                │
│  LLM Budget: $5.00/month                        │
│  Used: $3.42  Remaining: $1.58                  │
│  ████████████████░░░░░░░░░  68%                 │
│                                                 │
│  [Adjust Budget]  [Pause at $4.00]              │
└─────────────────────────────────────────────────┘
```

When the budget is hit, the project automatically switches to serve-only. This is the **automated version** of the serve/build toggle — the user sets a budget, and the system manages the toggle for them.

---

## 5. External Research: How Other Tools Handle Serve vs Build

A comprehensive survey of 20+ tools across search engines, build tools, IDEs, AI coding assistants, databases, containers, and observability platforms reveals consistent patterns.

### 5.1 The universal pattern: separate indexer from server

Every tool that handles both indexing and querying separates them into distinct processes, APIs, or modes:

| Tool | Indexer | Server | Separation mechanism |
|---|---|---|---|
| Sourcegraph | `zoekt-indexserver` | `zoekt-webserver` | Separate binaries, shared index dir, atomic shard swap |
| Algolia | Indexing process (low nice) | Search process (high nice) | Separate processes, atomic data structure swap |
| Meilisearch | Async task queue | Search reads current index | Task queue + atomic `/swap-indexes` |
| Elasticsearch | Write segments + refresh | Search across segments | `index.blocks.*` API |
| Vite | `vite build` | `vite preview` / `vite dev` | Separate commands |
| esbuild | `ctx.build()` / `ctx.watch()` | `ctx.serve()` | Separate API methods on same context |
| Webpack | `webpack --watch` | `webpack serve` | Separate commands; `watching.suspend()/resume()` |
| Docker | `docker compose build` | `docker compose up` | Separate commands; `--no-build` flag |
| JetBrains | Background indexer | `DumbService` / `SmartService` | Dumb mode vs smart mode |
| VS Code C/C++ | `cpptools` parser | Language server queries | `pauseParsing` / `pauseCodeAnalysis` notifications |

**Key insight for SourcePrep:** The daemon already separates indexing (pipeline) from serving (MCP). The proposed serve/build split makes this explicit in the UI and API. SourcePrep is architecturally closer to Sourcegraph (separate indexer + server sharing an index directory) than to a build tool (where serve and build are the same process).

### 5.2 Pause/resume controls — what tools actually ship

| Tool | Has explicit pause/resume? | Mechanism |
|---|---|---|
| **Webpack** | **Yes** — `watching.suspend()` / `watching.resume()` | Node API; stops recompilation, dev server serves last bundle (stale) |
| **JetBrains** | **Yes** — Processes dialog pause button | Pauses "Analyzing project" step; "Scanning files" cannot be paused |
| **VS Code C/C++** | **Yes** — `cpptools/pauseParsing` | Notification-based; pauses workspace parsing |
| **Continue extension** | **Yes** — `pauseCodebaseIndexOnStart` + UI button | Pauses codebase indexing on startup |
| **Elasticsearch** | **Yes** — `index.blocks.write: true` | API-based; blocks writes, search continues |
| **Docker Compose** | **Yes** — `--no-build` flag | CLI flag; serves existing image without rebuilding |
| **Kubernetes** | **Yes** — `kubectl rollout pause/resume` | Pauses Deployment rollout (not pod execution) |
| **Postgres replication** | **Yes** — `pg_wal_replay_pause()` / `resume()` | Pauses WAL replay on replica; replica serves stale |
| **Grafana** | **Yes** — pause alert evaluation, pause auto-refresh | Per-rule and per-dashboard |
| **Next.js (experimental)** | **Yes** — `pause_compilation` / `compile_and_resume` | MCP plugin for Claude Code integration |
| Sourcegraph | No — stop the indexer sidecar | Operational workaround |
| Algolia | No — crawler has `pause` API, index does not | |
| Meilisearch | No — cancel/delete tasks only | |
| Cursor | No — disable indexing per workspace | |
| Windsurf | No — community reports a status bar option | |
| Copilot | No — policy-controlled, no user pause | |

**Key insight:** Explicit pause/resume is more common in IDEs and build tools than in search engines. Search engines favor atomic swaps (you always get a complete index, never a partial one). IDEs and build tools favor suspend/resume (you get stale results during pause, fresh results after resume).

**SourcePrep should follow the IDE/build-tool pattern** (suspend/resume with stale serving) rather than the search-engine pattern (atomic swap). This is because SourcePrep's index is consumed by an agent that needs to keep working — the agent would rather have stale context than no context. This is the same reasoning as JetBrains' dumb mode: degraded operation is better than no operation.

### 5.3 Staleness communication patterns

| Tool | How staleness is surfaced |
|---|---|
| **JetBrains** | Status bar progress bars; `DumbService.isDumb()` queryable by plugins; smart features restricted |
| **VS Code Copilot** | Status bar: `CheckingStatus` / `NotYetIndexed` / `BuildingIndex` / `Ready` / `NotIndexable` |
| **Cursor** | Settings > Codebase Indexing: "Indexing" / "loading..." / "Indexing failed" |
| **Grafana** | `Normal (MissingSeries)` state; `No Data` / `Error` states; dotted lines for non-reporting |
| **Datadog** | `No Data` state; dotted lines; Data Observability `Freshness` monitors; `time()` function |
| **Elasticsearch** | `/_cluster/health`; index stats; 503 for write attempts in read-only mode |
| **Typesense** | `/health` endpoint; 503 `Not Ready or Lagging`; `--healthy-read-lag` threshold |
| **Postgres** | `pg_stat_replication` lag; `pg_last_wal_replay_lsn()` |
| **Sourcegraph** | `lastStats`/`lastStatsTS` on shards; admin UI shows indexing queue |

**Key insight:** The best staleness communication is a **state machine with named states**, not a boolean "stale/fresh" flag. Copilot's `CodeSearchRepoStatus` enum (`CheckingStatus` / `NotYetIndexed` / `BuildingIndex` / `Ready` / `NotIndexable`) is the closest analog to what SourcePrep needs. SourcePrep's freshness envelope (already in the `prep()` MCP response) should be surfaced in the dashboard as a similar state machine.

### 5.4 Degraded vs blocking — the universal default

| Pattern | Tools | When |
|---|---|---|
| **Degraded by default** | Sourcegraph, Algolia, Meilisearch, Cursor, Windsurf, Copilot, JetBrains, VS Code, Grafana, Datadog, Docker (running container serves old image) | Normal operation — serve stale while building |
| **Blocking opt-in** | Elasticsearch (`index.blocks.read`), Postgres (`WAIT FOR`), Kubernetes (`Recreate`), Typesense (503 on restart), esbuild (serve blocks for latest build) | When consistency is critical |

**The universal default is degraded (serve stale).** Blocking is opt-in and rare. SourcePrep already follows this pattern — MCP serves the existing index while the pipeline builds a new one. The proposed serve-only mode makes this explicit: "I know the index is stale, serve it anyway."

### 5.5 Patterns observed in the codebase

The SourcePrep codebase already has partial implementations of several patterns:

1. **Stale-while-revalidate:** The MCP server serves the existing index even while a rebuild is in progress. The agent gets the previous version's context while the new version is being built. This is implicit — there's no explicit "stale" flag, but the index files are only replaced atomically at stage completion.

2. **Read-only mode:** `inactive` projects are already in a partial read-only mode — MCP serves them, but the watcher doesn't auto-build. The proposed serve/build split makes this explicit.

3. **Resource-type separation:** The `QueueType` enum (RUST/EMBEDDING/LLM) already separates resource types. The scheduler already has separate embedding slots. The proposed resource toggles are a natural extension of this existing separation.

4. **Degraded operation:** Workers already handle "no LLM configured" by skipping stages with `progress_cb("Skipped (no LLM configured)", 1, 1)` (see `workers/__init__.py:758`). The pipeline doesn't fail — it skips LLM stages and continues with Rust/embedding stages. This is exactly the behavior we want from "LLM OFF" — but today it's per-project-config-driven, not a global toggle.

### 5.2 Patterns from similar tools (to be enriched)

**Search/indexing engines (Algolia, Meilisearch, Elasticsearch):**
- These tools universally separate indexing from querying. You can always query while indexing. The index is atomic — a reindex creates a new version and swaps atomically.
- Algolia has "virtual indices" for A/B testing — you can serve multiple versions of an index simultaneously.
- Elasticsearch has `_search` (serve) and `_index` (build) as completely separate APIs. You can pause indexing via index settings (`index.blocks.write: true`).

**Build tools (Vite, Webpack, esbuild):**
- Vite has `vite build` (build once) vs `vite dev` (serve + watch). The serve mode includes HMR (hot module replacement) which is a form of "serve while building."
- Webpack has `watch` mode vs `build once` mode. Watch mode rebuilds on file change but serves continuously.
- The pattern: **serve is the default state; building is an event that happens within serve mode.** This inverts SourcePrep's current model where building is the default and serving is a side effect.

**Database read replicas:**
- The "serve stale data" pattern is well-established. `stale-while-revalidate` (SWR) is a standard React hook pattern. The idea: serve the cached version immediately, trigger a rebuild in the background, and swap when the rebuild completes.
- SourcePrep's MCP already does this implicitly. Making it explicit (with a "serving stale" indicator) would improve user understanding.

### 5.6 External research sources

**Search/indexing engines:**
- Sourcegraph: [architecture](https://sourcegraph.com/docs/admin/architecture), [Zoekt architecture](https://deepwiki.com/sourcegraph/zoekt/1.1-architecture), [atomic shard replacement](https://github.com/sourcegraph/zoekt/issues/1109), [scale docs](https://sourcegraph.com/docs/self-hosted/deploy/scale.md)
- Algolia: [indexing vs search](https://algolia-tech-blog.netlify.app/developers-tech-blog/under-the-hood/inside-the-algolia-engine-part-1-indexing-vs-search), [async operations](https://www.algolia.com/doc/guides/sending-and-managing-data/send-and-update-your-data/in-depth/index-operations-are-asynchronous), [crawler pause API](https://www.algolia.com/doc/rest-api/crawler/pause-crawler)
- Meilisearch: [async operations](https://www.meilisearch.com/docs/capabilities/indexing/tasks_and_batches/async_operations), [zero-downtime swap](https://www.meilisearch.com/blog/zero-downtime-index-deployment)
- Typesense: [server configuration](https://typesense.org/docs/29.0/api/server-configuration.html), [FAQs 503](https://typesense.org/docs/guide/faqs.html)
- Elasticsearch: [index blocks](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/index-modules-blocks.html), [Enterprise Search read-only](https://www.elastic.co/guide/en/enterprise-search/current/read-only-mode.html)

**AI coding assistants:**
- Cursor: [codebase indexing](https://cursordocs.com/en/docs/context/codebase-indexing)
- Windsurf: [context docs](https://docs.windsurf.com/llms-full.txt), [large-repo performance](https://afterbuildlabs.com/platforms/windsurf-developer/problems/large-codebase-performance)
- GitHub Copilot: [repository indexing](https://docs.github.com/en/copilot/concepts/context/repository-indexing), [workspace context](https://github.com/microsoft/vscode-docs/blob/main/docs/copilot/reference/workspace-context.md), [CodeSearchRepoStatus source](https://github.com/microsoft/vscode-copilot-chat/blob/4995bb86/src/platform/workspaceChunkSearch/node/codeSearch/codeSearchRepo.ts)
- Sourcegraph Cody: [local indexing](https://sourcegraph.com/docs/cody/core-concepts/local-indexing)

**Build tools:**
- Webpack: [watch options](https://webpack.js.org/configuration/watch/), [suspend/resume PR](https://github.com/webpack/webpack/pull/9214)
- Vite: [build watch](https://vitejs.dev/config/build-options.html#build-watch), [disable watcher issue](https://github.com/vitejs/vite/issues/14189)
- esbuild: [API (watch, serve, context)](https://esbuild.github.io/api/)
- Turbopack: [incremental compilation](https://frontend-build-tooling.com/esbuild-turbopack-workflows/turbopack-incremental-compilation/), [Next.js pause/resume plugin](https://github.com/vercel/next.js/pull/92429)

**Containers/orchestration:**
- Docker Compose: [up docs](https://docs.docker.com/reference/cli/docker/compose/up/), [build docs](https://docs.docker.com/reference/cli/docker/compose/build/)
- Kubernetes: [rolling updates](https://kubernetes.io/docs/tasks/run-application/update-deployment-rolling/), [Deployment strategies](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)

**Databases:**
- PostgreSQL: [WAIT FOR](https://www.postgresql.org/docs/19/sql-wait-for.html), [replication lag patterns](https://ndlab.blog/posts/replication-lag-consistency-guarantees-2026)
- Percona: [causality checks](https://www.percona.com/blog/preventing-stale-reads-on-percona-xtradb-cluster-by-enforcing-causality-checks-on-a-per-query-basis/)

**IDEs:**
- JetBrains: [project analysis](https://www.jetbrains.com/help/idea/project-analysis.html), [DumbService / indexing](https://plugins.jetbrains.com/docs/intellij/indexing-and-psi-stubs.html)
- VS Code C/C++: [pause parsing source](https://github.com/microsoft/vscode-cpptools/blob/main/Extension/src/LanguageServer/client.ts)
- Continue extension: [pause/resume issue](https://github.com/continuedev/continue/issues/2949)
- rust-analyzer: [cache priming PR](https://github.com/rust-lang/rust-analyzer/pull/18180)

**Observability:**
- Grafana: [stale alert instances](https://grafana.com/docs/grafana/latest/alerting/fundamentals/alert-rule-evaluation/stale-alert-instances/), [No Data states](https://grafana.com/docs/grafana/latest/alerting/fundamentals/alert-rule-evaluation/nodata-and-error-states/)
- Datadog: [No Data troubleshooting](https://docs.datadoghq.com/monitors/guide/troubleshooting-no-data.md), [Data Observability freshness](https://docs.datadoghq.com/monitors/types/data_observability.md)

---

## 6. Implementation Surface (what would change)

### 6.1 Per-project serve/build flags

| File | Change |
|---|---|
| `src/prep/core/project_registry.py` | Add `serve` and `build` to project config schema. Migration from `active`/`archived`. |
| `src/prep/services/project_helpers.py` | `is_project_active()` → `is_project_serve()` + `is_project_build()`. `get_project_activity_status()` updated to return serve/build status. |
| `src/prep/services/pipeline/state_machine.py` | `ActiveProjectGuard` → `BuildGuard`: checks `build` flag, not `active`. |
| `src/prep/mcp/server.py` | Project filter checks `serve` instead of `activity_status`. |
| `src/prep/core/watcher.py` | Checks `build` flag before starting. Disabled when `build=False`. |
| `src/prep/api/routers/projects/crud.py` | `update_project` handles `serve`/`build` config fields. Archive/unarchive map to serve=False/build=False. |
| `src/prep/dashboard/src/hooks/useProjectManager.ts` | `handleToggleActive` → `handleToggleServe` + `handleToggleBuild`. |
| `packages/ui/src/components/navigation/ProjectList.tsx` | Two toggle pills instead of one switch. |

### 6.2 Global resource toggles

| File | Change |
|---|---|
| `src/prep/services/pipeline/scheduler.py` | Add `llm_enabled`, `embedding_enabled`, `rust_enabled` booleans. `acquire()` checks the toggle for the stage's queue type. |
| `src/prep/services/pipeline/global_state.py` (new) | S0 state machine sets/clears resource toggles as part of state transitions. |
| `src/prep/api/routers/global_control.py` (new) | `POST /system/resources/llm`, `POST /system/resources/embedding`, `POST /system/resources/rust` endpoints. |
| `src/prep/api/routers/queue.py` | Include resource toggle state in queue response. |
| `src/prep/dashboard/src/App.tsx` | Global control bar component. |

### 6.3 Global serve/build mode

| File | Change |
|---|---|
| `src/prep/services/pipeline/global_state.py` (new) | S0's PAUSED_ALL state = all resource toggles OFF. NORMAL = all toggles ON (subject to per-project settings). |
| `src/prep/api/routers/global_control.py` (new) | `POST /system/pause-all`, `POST /system/resume-all` endpoints. |

---

## 7. Open Questions for the Next Researcher

**Q11: Should serve/build be per-project or also per-group?**
The current `auto_config` has per-group (fastSync/deepEnrichment/finalize) settings. Should serve/build also be per-group? E.g., "serve the structural graph but don't serve the epistemic enrichment because it's stale." Or is per-project sufficient for v1?

**Q12: What happens to in-flight stages when a resource toggle is turned OFF?**
- Option A: In-flight stages continue to completion, new stages are blocked. (Schedule pause — like Temporal.)
- Option B: In-flight stages are cancelled immediately. (Execution pause — like vLLM's `/pause`.)
- Recommendation: Option A for resource toggles (gentle), Option B for "Pause All" (emergency stop).

**Q13: Should the resource toggles be persisted across daemon restarts?**
If the user turns off LLM and restarts the daemon, should LLM stay off? Probably yes — the user turned it off for a reason (credits exhausted). The toggle should persist.

**Q14: How does the serve/build split interact with the Free tier slot limit?**
Currently, Free tier has max 3 active projects. With the split, should the limit be on "serve" projects or "build" projects? Probably "serve" — the user can have unlimited build-only projects (background reindexing) but only 3 served projects.

**Q15: Should there be a "schedule" mode?**
"I want to serve-only during the day and build at night." This is the `Schedule for 2am` button in the cost dashboard concept. Is this a v1 feature or a seed? Probably a seed — but the serve/build split is the foundation for it.

**Q16: How does this interact with Phase 150's Compact view?**
The Compact view is a monitor surface. The global control bar must be visible in Compact. The per-project controls can be collapsed to status icons. The resource toggles can be in a dropdown. The "Pause All" button must be accessible in one click from Compact.

**Q17: Should the resource toggles show cost implications?**
When turning LLM ON, should the UI show "This will enable LLM stages for all building projects. Estimated cost: $X/hour at current rates." This is the cost dashboard concept — probably a seed, not v1.

**Q18: How does "build-only" interact with MCP auto-registration?**
The MCP server auto-registers projects with `.sourceprep/` folders. If a project is build-only (serve=False), should it be auto-registered? Probably not — build-only means "don't serve to MCP."

---

## 8. Relationship to Phase 150 (Dashboard IA Redesign)

This research directly feeds Phase 150's design pass (D1). The specific integration points:

1. **Global control bar** → becomes part of the "chrome layer" that R6 identified as unmanaged. Instead of three competing banners, there's one unified system status bar.

2. **Per-project serve/build toggles** → replace the single active/inactive toggle in `ProjectList.tsx`. This is a direct change to the sidebar's project list affordance map (R6 §2).

3. **Resource toggles** → become part of the AI Gateway sidebar widget (R6 §1). Instead of just showing LLM slot health, the widget shows and controls the resource toggles.

4. **Compact view** → the global control bar and per-project status icons are the primary controls in Compact. The "Pause All" button is the most important action in Compact — it's the emergency stop.

5. **Task model alignment** → R3's task T15 ("Is my LLM endpoint connected and healthy?") is answered by the resource toggle panel. R3's task T12 ("Is my agent connected and getting good context?") is answered by the freshness envelope indicator. Both become first-class surfaces in the redesigned dashboard.

6. **R3's "supervising an agent" framing** → the serve/build split directly supports this. The steady-state user is supervising an agent that's consuming the served index. "Serve only" is the steady state; "build" is the event that happens when the user decides to update.

---

## 9. Recommended Next Steps

1. **Read this document + the companion `RESEARCH_global-orchestration-and-state-machine.md`.** The S0 state machine and the serve/build split are designed to work together.

2. **Read Phase 150's R3 task model findings.** The serve/build split directly supports R3's "supervising an agent" framing.

3. **Read Phase 150's R6 sidebar/queue findings.** The per-project toggle redesign is a direct change to the sidebar's project list.

4. **Prototype the global control bar** as a standalone component. It can be built and tested independently of the S0 state machine — it just needs a `systemState` prop.

5. **Prototype the per-project serve/build toggles** in `ProjectList.tsx`. This is a UI-only change initially — the backend can keep using `active` until the serve/build flags are implemented.

6. **Design the resource toggle panel** as part of the AI Gateway widget redesign. This is a natural extension of the existing widget.

7. **Integrate with D1 design pass.** The global control bar, per-project toggles, and resource panel should be inputs to D1's Standard and Compact layout options.
