# Phase 148 — Global Orchestration & State Machine Research

**Status:** Research complete — design seeds planted, awaiting deeper investigation.
**Date:** 2026-09-07
**Author:** Devin research pass (codebase + external tool survey)
**Predecessor docs:** `README.md`, `RESEARCH_QUESTIONS.md` (both in this folder)
**Related phases:** Phase 145 (Pipeline UI Reliability), Phase 91 (Queue Refinement), Phase 25B (state machine), Phase 119 (Concurrency Stability)

---

## 0. TL;DR

SourcePrep has **no app-level state machine**. The `PipelineOrchestrator` is a module-level singleton holding a `dict[(project_id, group), PipelineGroupStateMachine]` plus ad-hoc bookkeeping dicts. Cross-project coordination is delegated to the `PipelineScheduler` (resource allocation) and the queue API (read-only aggregation). There is no formal notion of "daemon state" or "system mode" — no GLOBAL_RUNNING, GLOBAL_PAUSED, DEGRADED, or EMERGENCY state. This is a primary source of the UI misalignment and cross-project awkwardness documented across Phase 145's 20+ findings.

This document maps what exists, what similar tools do, and proposes a design direction: a **lightweight global state machine layer** above the existing per-group state machines, coupled with an **LLM availability probe** and a **global pause/resume mechanism** that preserves the daemon and MCP read-only tools.

---

## 1. What We Have Today (Current Architecture)

### 1.1 The per-group state machine (S1)

**File:** `src/prep/services/pipeline/state_machine.py`

`PipelineGroupStateMachine` is a thread-safe, per-project, per-group state machine with:

- **10 states:** IDLE, QUEUED, RUNNING, PAUSING, PAUSED, CANCELLING, CANCELLED, COMPLETED, FAILED, RECOVERING
- **15 events:** START, ENQUEUE, CAPACITY_AVAILABLE, STAGE_COMPLETED, ALL_STAGES_DONE, PAUSE, STAGE_FLUSHED, RESUME, CANCEL, STAGE_STOPPED, STAGE_FAILED, CRASH_DETECTED, RECOVERY_SUCCEEDED, RECOVERY_FAILED, RESET
- **Guard functions:** `ActiveProjectGuard` blocks START for inactive projects
- **Transition history:** bounded to 100 records
- **Stage snapshots:** worker-updated, status-endpoint-read (lock-free immutable pattern)

Each project has up to 3 groups: `fast_sync` (stages 1-5), `deep_enrichment` (stages 6-10), `finalize` (stages 11-15). Groups within a project are mutually exclusive (they share files).

**Key limitation:** This state machine knows nothing about other projects. It has no concept of "the system is paused" or "LLM is unavailable." It only knows its own group's stage progression.

### 1.2 The PipelineOrchestrator (the "closest thing to an app-level coordinator")

**File:** `src/prep/services/pipeline/orchestrator.py` (5254 lines)

Module-level singleton: `pipeline_orchestrator = PipelineOrchestrator()`

Internal state:
```python
self._runs: dict[tuple[str, str], PipelineGroupStateMachine]  # (project_id, group) -> SM
self._run_metadata: dict[tuple[str, str], Any]
self._incremental_runs: set[str]
self._changed_paths: dict[str, set[str]]
self._chain_deep: dict[str, bool]       # fast_sync -> deep_enrichment chaining
self._chain_finalize: dict[str, bool]   # deep_enrichment -> finalize chaining
self._force_from_start_runs: set[str]
self._drain_timer: threading.Timer | None
```

**What it does:**
- Sequences the 3 groups for a project (run_all chains fast_sync -> deep -> finalize)
- Handles pause/resume/cancel per group
- Manages crash recovery on startup (`startup_recovery()`, `_hydrate_paused_runs_from_disk()`)
- Runs a drain timer (30s periodic) for swarm window timeout enforcement
- Bridges state transitions to SSE events

**What it does NOT do:**
- No global state tracking. There is no `self._global_state` or `self._system_mode`.
- No cross-project coordination beyond what the scheduler provides.
- No awareness of LLM availability. If LLM calls fail, individual stages fail, but there's no "the system is degraded" signal.
- No "pause all" method. Pause is per-group: `pause_fast_sync(project_id)`, `pause_deep_enrichment(project_id)`, `pause_finalize(project_id)`.
- The `_runs` dict is the entire coordination surface. Cross-project logic is implicit: "iterate over all runs and do X."

### 1.3 The PipelineScheduler (resource allocation)

**File:** `src/prep/services/pipeline/scheduler.py` (2800+ lines)

Module-level singleton: `pipeline_scheduler`

This is the most sophisticated cross-project coordinator. It manages:

- **Compute slots:** per-node `ComputeSlot` with AIMD-discovered `current_limit`, `dynamic_capacity`, `in_flight_requests`
- **Four-tier priority:** Swarm > Exclusive > Boost > Normal (Phase 91 design)
- **Swarm windows:** temporary exclusive mode for swarm-capable stages (group_reasoning, clustering, atlas, concepts, audit)
- **Capacity change broadcasts:** event bus that notifies batch engines when their worker budget changes
- **Holds:** soft-hold primitive (Phase 127) — workers poll `is_held()` before each LLM dispatch
- **Drain timeouts:** 10-minute timeout for stages that need to yield to swarm/exclusive
- **Queue:** FIFO per compute node with dedup on (project_id, stage)

**What it does NOT do:**
- No global pause. The scheduler can block new acquisitions (swarm/exclusive does this for non-owner projects), but there's no "pause all new work" mode.
- No LLM availability probing. It knows about compute node capacity (concurrency limits), but not whether the LLM endpoint is actually healthy/available.
- No system-level state. The `status()` method returns node load + queue + swarm window, but there's no "system mode" field.

### 1.4 The Queue API (cross-project view)

**File:** `src/prep/api/routers/queue.py`

`GET /system/pipeline-queue` aggregates:
1. Active runs from `pipeline_orchestrator._runs`
2. Active tasks from `ProgressManager` (index/trace/knowledge builds outside the pipeline)
3. Queued entries from `pipeline_scheduler`

Returns a sorted list of queue items with per-item state (running, paused, queued, held, swarm_active) plus a node summary with capacity/load/AIMD state.

**This is read-only.** The only mutation endpoints are:
- `POST /system/pipeline-queue/priority` — set project priority (none/boost/exclusive)
- `POST /system/pipeline-queue/purge-ghosts` — manual ghost lock purge

There is no `POST /system/pipeline-queue/pause-all` or similar.

### 1.5 The 9 state stores (the drift problem)

From Phase 145's `EVIDENCE_s1-vs-everyone-sync-table.md`:

| # | Store | Where | What it knows |
|---|---|---|---|
| S1 | `PipelineGroupStateMachine` | `state_machine.py` | Run-level state + per-stage terminal status |
| S2 | `BuildOrchestrator` slot phase | `build_orchestrator.py` | Per build-type slot phase |
| S3 | `pipeline_run_metadata.json` | `.sourceprep/` | Durable per-run metadata + skip reasons |
| S4 | `<stage>_manifest.json` | `.sourceprep/` | Per-stage provenance: model, hashes, quality |
| S5 | `provenance.state` (derived) | `pipeline_provenance.py` | Model comparison only (match/drift/missing) |
| S6 | Disk flags | `.sourceprep/` | Reset barriers, guard rejections, checkpoints |
| S7 | Scheduler per-node load | `scheduler.py` | Slot capacity, AIMD state, active stages |
| S8 | UI `compute*State` derivations | `GraphEnrichmentPipeline.tsx` | Per-row state for dashboard |
| S9 | `AutoRebuildWatcher` state | `watcher.py` | enabled/disabled/idle/pending |

**The core problem:** S1 was supposed to be canonical (Phase 25B), but today it's one signal among nine. The UI reads S4/S8 (derived), the scheduler reads S7, the watcher reads S9 — none of them converge on S1. Phase 145's `PROPOSAL_state-machine-re-centering-v1.md` proposes making S1 canonical for the UI, but that proposal is still in draft/scrutiny.

**For global orchestration, this means:** even if we add a global state machine (S0), it must be designed to avoid becoming a 10th drifting store. It should be the single source of truth for "what mode is the system in" and should be the first thing the UI, scheduler, and orchestrator consult.

### 1.6 LLM availability — what exists today

**File:** `src/prep/api/routers/llm.py`

- `GET /llm/slots/status` — checks connectivity for configured model slots (embedding, small, large, code). Makes HTTP requests to each endpoint with a 3s timeout. Returns `reachable`, `model_found`, `status` per slot.
- `GET /embedding/status` — native embedder availability + cache status.
- No periodic health checking. No "LLM is down" signal that feeds into the orchestrator or scheduler.
- No cloud credit/quota checking. The system has no idea if Ollama Cloud credits are exhausted until LLM calls start failing.
- The scheduler's AIMD system reacts to 503s and rate-limit headers by backing off `current_limit`, but this is per-node congestion control, not a system-wide "LLM unavailable" signal.

### 1.7 The unfinished June 2026 state machine work

Phase 145 documented that the state machine is "incomplete" in several ways:

1. **No `"skipped"` value in S1's `stage_results`** — freshness skips fire `STAGE_COMPLETED` which writes `"completed"`, losing the skip distinction. (OQ1 in REFERENCE_canonical-pipeline-behavior.md)

2. **`capacity_changed` events can cancel running stages instead of resizing them** — Phase 145 §2k documented that starting a second project caused the first project's run to "shut off mid-stage with apparent work loss." The scheduler's `capacity_changed` broadcast is supposed to resize, not cancel, but the implementation doesn't match the design. (PROPOSAL_thread-A-v1)

3. **Reset barriers don't clear on failure** — `.reset_barrier` only clears on success paths, leaking on failed finalize. (FINDING_reset-barrier-stuck-on-failed-finalize)

4. **The UI's `compute*State` functions never read S1** — they read S4 manifest fields, causing 6 of 18 open findings. (EVIDENCE_findings-replayed-against-pure-s1.md)

5. **No cross-group invariant enforcement** — the state machine allows multiple groups to show `running` simultaneously in the UI (§2r), which violates the sequential group contract.

These are all symptoms of the same root cause: **the per-group state machine was designed for single-project stage progression, but the system now needs cross-project, cross-group, and system-level coordination that it was never designed to provide.**

---

## 2. What Similar Tools Do (External Research)

### 2.1 Summary table

| Tool | Global state machine? | Global pause? | Resource exhaustion detection | Cross-workflow coordination | UI pattern |
|---|---|---|---|---|---|
| **Ray** | No — GCS tracks metadata, not a state machine | No — cancel tasks/actors individually or stop cluster | Scheduling: Feasible/Infeasible node classification. GPU: `CUDA_VISIBLE_DEVICES` only. cgroup v2 OOM prevention (v2.51+) | Logical resources (CPU/GPU/memory/custom). Multi-tenancy explicitly weak — "one cluster per user" | Dashboard: Jobs/Cluster/Actors/Metrics views |
| **Prefect** | No — server tracks deployments, work pools, queues, GCLs | **Yes** — `prefect deployment schedule pause --all`, work pool/queue pause | Work-pool/queue concurrency limits. Global concurrency limits (slot leases). Rate limits | Subflows, `run_deployment`, events, automations. Work queue priorities | Work Pools page (READY/PAUSED/NOT_READY), Concurrency page, Runs page |
| **Dagster** | No — daemon manages run queue + concurrency pools | No single button — set `max_concurrent_runs: 0`, disable schedules, stop daemon | Concurrency pools (per-asset/op), run queue limits, tag/branch limits. Stale slot cleanup needed | Sensors inspect run records, emit SkipReason. Automation conditions. Asset graph | Deployment config, daemon heartbeats, Runs (Queued/In Progress tabs) |
| **Airflow** | No — scheduler + metadata DB over DagRun/TaskInstance | Per-DAG toggle; bulk via regex `airflow dags pause '.*'` | Pools (slot-based, `pool_slots` for heavy tasks). DAG/run limits. Executor-specific resources | `TriggerDagRunOperator`, `ExternalTaskSensor`, Datasets (data-aware scheduling) | DAG grid/graph, per-DAG toggle, Admin > Pools, Datasets view |
| **Argo Workflows** | No — controller reconciles Workflow CRD status | Per-workflow `argo suspend`/`argo resume`. No cluster-wide pause | Synchronization (semaphores/mutexes via ConfigMap/DB). Controller/namespace parallelism. Pod resources | Shared semaphores/mutexes across workflows. Labels for bulk operations | Workflow list with phase, per-node graph, synchronization status |
| **Tekton** | No — controller reconciles PipelineRun/TaskRun CRDs | No — create TaskRuns in Pending state, or scale controller to zero | Kubernetes ResourceQuota/LimitRange (partially supported). Metrics expose throttling | No first-class cross-pipeline dependency. Triggers + CloudEvents for chaining | Dashboard: PipelineRun/TaskRun lists with status, metrics for queue depth |
| **Temporal** | No — each Workflow Execution is its own durable state machine | Per-workflow pause (not bulk). Schedule pause/unpause. No namespace pause | Worker slot limits (MaxConcurrent*). Resource-based slot suppliers. APS limits. Activity retries | Signals, Updates, Child Workflows. Separate Task Queues for isolation | Namespace selector, workflow list, per-workflow pause/resume, schedule toggle |
| **Celery** | No — state distributed across broker + workers | No — `control shutdown` (graceful), `purge` (deletes waiting) | Worker concurrency/autoscale. Per-task rate limits (per-worker, not global). `acks_late` | Routing to dedicated queues/workers | Flower (third-party): tasks, workers, queues, revoked |
| **RQ** | No — state in Redis | **Yes** — `rq suspend`/`rq resume` stops all workers across all queues | Concurrency-based rate limits. Queue priority via multiple queues + worker binding | Multiple queues, worker assignment | `rq info` CLI, third-party dashboards |
| **vLLM** | N/A (serving, not orchestration) | **Yes** — `/pause`, `/resume`, `/is_paused` admin endpoints | `/health` (200/503), Prometheus metrics (running/waiting/waiting_by_reason, KV cache usage) | N/A | Metrics endpoint, admin endpoints |
| **Ollama** | N/A | No | `OLLAMA_MAX_QUEUE` (503 when exceeded), `OLLAMA_NUM_PARALLEL`, `OLLAMA_MAX_LOADED_MODELS` | N/A | `ollama ps` / `/api/ps` (loaded models, VRAM, processor split) |
| **LM Studio** | N/A | No | Max Concurrent Predictions, JIT loading with idle TTL + Auto-Evict | N/A | `lms ps --json`, REST `/api/v1/models` (loaded_instances) |

### 2.2 Key patterns extracted

**Pattern 1: No tool has a true "global state machine."** They all use a central admission controller (queue + pool + schedule on/off) plus per-execution state machines. The global layer is thin: it answers "can new work start?" not "what stage is project X on?"

**Pattern 2: Global pause is rare and usually operational.** Only RQ (`rq suspend`/`rq resume`) and vLLM (`/pause`/`/resume`) have true global pause. Most tools require per-workflow pause, scaling workers to zero, or setting concurrency to 0.

**Pattern 3: Separate schedule pause from execution pause.** Prefect, Temporal, and Airflow all distinguish:
- **Schedule pause:** no new runs start. In-flight work continues.
- **Execution pause:** in-flight work is held/suspended. Stronger but riskier.

This distinction is critical for SourcePrep: a global LLM pause should probably be an execution pause (stop making LLM calls), while keeping the daemon alive for read-only MCP queries.

**Pattern 4: Slot/lease-based resource control beats priorities.** Airflow pools, Prefect GCLs, Dagster concurrency pools, Argo semaphores — all model capacity as countable slots. Priorities only reorder within capacity; they don't create capacity.

**Pattern 5: Stale lock/slot cleanup is a known anti-pattern trap.** Dagster needs `free_slots_after_run_end_seconds`. Argo semaphores can strand. Airflow deferred sensors need cleanup. SourcePrep already has `purge_ghost_locks()` — this pattern is already present but should be extended to the global pause mechanism.

**Pattern 6: GPU/model availability is API/CLI-based, not standardized.** Ollama exposes `/api/ps` (loaded models, VRAM, processor split). vLLM exposes `/health` + Prometheus metrics. LM Studio exposes `/api/v1/models` + `lms ps --json`. There is no standard "GPU capacity" schema. A SourcePrep availability probe would need to be provider-aware.

**Pattern 7: Event-driven cross-workflow coordination beats polling.** Temporal Signals, Airflow Datasets, Prefect automations, Argo events — all favor push over pull. SourcePrep already has an event bus (`get_event_bus()`) and capacity change broadcasts. The global state machine should emit events, not require polling.

### 2.3 Anti-patterns to avoid

| Anti-pattern | Why it's risky | Relevance to SourcePrep |
|---|---|---|
| Conflating schedule pause with execution pause | Stopping only schedules leaves dangerous in-flight tasks running | A global LLM pause must stop in-flight LLM calls, not just prevent new pipeline starts |
| Relying on priorities to fix capacity problems | Priorities reorder; they don't create capacity | The existing boost/exclusive system doesn't help when ALL LLM access is down |
| Using namespaces/projects as strong isolation | Logical boundaries, not resource boundaries | SourcePrep projects share the same LLM endpoints — pausing one doesn't free resources for others if the endpoint itself is down |
| Letting cancelled/failed executions hold locks | Strands capacity | The global pause must clean up holds, swarm windows, and scheduler slots on activation |
| Polling for cross-workflow state | Inefficient, race-prone | The global state should be push-based via the event bus |
| Implementing "pause all" by killing workers | Loses in-flight work, breaks recovery | The daemon must stay alive for MCP read-only queries |

---

## 3. The Proposed Direction: A Global Orchestrator State Machine (S0)

### 3.1 Design principle: thin global layer, thick per-group layer

Following the pattern from every tool surveyed: **do not build a monolithic global state machine that tries to track every project's stage.** Instead, build a thin global layer that answers one question — "what mode is the system in?" — and let the existing per-group state machines (S1) continue to track stage progression.

The global layer is an **admission controller + mode tracker**, not a replacement for S1.

### 3.2 Proposed states for the Global Orchestrator State Machine (S0)

```
NORMAL          — System is operating normally. New work accepted.
                  All per-group state machines operate independently.

PAUSING_ALL     — Global pause requested. In-flight LLM calls are being drained.
                  No new pipeline stages can start. Watcher is paused.
                  Per-group state machines transition to PAUSED as stages flush.
                  Read-only MCP queries still served.

PAUSED_ALL      — Global pause complete. No LLM calls in flight.
                  No new work starts. Daemon + MCP alive for read-only.
                  Per-group state machines are all PAUSED or terminal.
                  User can unpause or the system can auto-unpause when LLM becomes available.

DEGRADED        — LLM availability probe detected a problem (credits exhausted,
                  GPU OOM, endpoint unreachable, model won't load).
                  System is still operational but LLM-dependent stages will fail.
                  New LLM stages are blocked; non-LLM stages (Rust, embeddings) may continue.
                  User is notified with reason. Auto-recovery polling is active.

EMERGENCY       — Critical system state. Multiple LLM endpoints down, or daemon
                  resource exhaustion (RSS ceiling hit). All pipeline work halted.
                  Requires manual intervention or automated recovery.
```

### 3.3 Proposed transition table

```
NORMAL ────────────→ PAUSING_ALL ────→ PAUSED_ALL
  ↑                      │                  │
  │                      │                  │
  │                      ↓                  │
  │                  DEGRADED ←─────────────┘ (LLM probe fails while paused)
  │                      │
  │                      ↓
  │                  EMERGENCY
  │                      │
  └──────────────────────┘ (manual or auto recovery)

PAUSED_ALL ──→ NORMAL (user unpause or auto-recovery when LLM available)
DEGRADED ────→ NORMAL (LLM probe succeeds, user confirms)
EMERGENCY ───→ DEGRADED → NORMAL (staged recovery)
```

### 3.4 Key design decisions to make (open questions for the next researcher)

**Q1: Where does S0 live?**
- Option A: New field on `PipelineOrchestrator` (`self._global_state: GlobalOrchestratorState`)
- Option B: New singleton class (`GlobalOrchestratorStateMachine`) that the orchestrator consults
- Option C: Extend `PipelineScheduler` (it already has cross-project state)

**Recommendation:** Option B. A new singleton keeps the concern separated. The orchestrator stays focused on per-project sequencing; the scheduler stays focused on resource allocation; the global state machine focuses on system mode. All three are singletons that reference each other.

**Q2: How does S0 interact with S1 (per-group state machines)?**
- When S0 transitions to PAUSING_ALL, it iterates all active S1 instances and fires `Event.PAUSE` on each.
- When S0 transitions to NORMAL (unpause), it iterates all PAUSED S1 instances and fires `Event.RESUME`.
- S1's existing PAUSE/PAUSING/PAUSED/RESUME transitions handle the mechanics — S0 just triggers them in bulk.

**Q3: Should the watcher (S9) be paused by S0?**
- Yes. When S0 is PAUSING_ALL or DEGRADED, the `AutoRebuildWatcher` should stop enqueuing new work. This prevents a file change from triggering a new pipeline run while the system is paused.
- The watcher already has `_state ∈ {disabled, idle, pending}` — S0 would set it to `disabled` during pause and restore it on unpause.

**Q4: Should read-only MCP tools be blocked during global pause?**
- No. `prep`, `prep_search`, `prep_audit`, `prep_impact`, `prep_concepts` all read from the existing index — they don't make LLM calls. They should continue working during PAUSED_ALL.
- `prep_observe` is write-to-disk, not LLM — should also continue.
- The MCP server (`mcp_direct.py`) would need to check S0 state only for mutation endpoints (if any future MCP tool triggers LLM work).

**Q5: How does S0 detect LLM availability?**
- **Seed idea (manual):** User clicks "Pause All" in the UI. S0 transitions to PAUSING_ALL. No automatic detection.
- **Seed idea (polling):** A background thread polls `GET /llm/slots/status` every N seconds. If all slots are unreachable, S0 transitions to DEGRADED.
- **Seed idea (Halbert MCP):** Call Halbert MCP to ask about GPU availability. If GPU is too full to load a model, S0 transitions to DEGRADED.
- **Seed idea (cloud credit panel):** A panel that has access to the user's cloud AI credit accounts. If credits are exhausted, S0 transitions to DEGRADED.
- **Seed idea (reactive):** When LLM calls fail with specific patterns (402 Payment Required, 429 with quota-exceeded header, 503 with model-load-failed), the scheduler signals S0 to transition to DEGRADED.

**Recommendation:** Start with reactive (the scheduler already sees these errors via AIMD). Add polling as a second phase. The Halbert MCP and cloud credit panel are longer-term seeds.

**Q6: How does S0 handle the drain?**
- When PAUSING_ALL is entered, S0 sets a flag that the scheduler checks before any new `acquire()`. No new stages start.
- In-flight stages continue until their current LLM call completes, then they flush (same as per-group PAUSE -> PAUSING -> PAUSED).
- A drain timeout (configurable, default 10 minutes — matching the existing swarm drain timeout) force-cancels any stage that doesn't flush.
- After all stages are PAUSED or terminal, S0 transitions to PAUSED_ALL.

**Q7: How does S0 persist across daemon restarts?**
- S0 state should be persisted to disk (similar to how paused runs are persisted via `.pipeline_user_pause_{group}.json`).
- On daemon startup, `startup_recovery()` should check for a persisted S0 state and restore it.
- If S0 was PAUSED_ALL when the daemon crashed, it should come back as PAUSED_ALL (not auto-resume).

**Q8: What does the UI look like?**
- **Global status banner:** A persistent banner at the top of the dashboard showing the current system mode (NORMAL / PAUSED / DEGRADED / EMERGENCY) with a reason string.
- **Pause/Resume All button:** A single button in the header or queue panel that toggles between NORMAL and PAUSING_ALL.
- **Per-project rows unchanged:** The existing pipeline panel continues to show per-group state from S1. The global banner is additive.
- **Degraded indicator:** When S0 is DEGRADED, the banner shows which LLM endpoints are down and whether auto-recovery is active.
- **Queue panel:** When S0 is PAUSING_ALL or PAUSED_ALL, the queue panel shows "System Paused" instead of individual queue items (or shows them all as paused).

### 3.5 Relationship to existing Phase 145 work

The global state machine (S0) is **complementary** to the Phase 145 state-machine re-centering proposal, not a replacement:

- **Phase 145 T1** (UI re-centering on S1) makes S1 canonical for per-stage state. This is about *within a project*.
- **Phase 148 S0** makes a new global layer canonical for *system mode*. This is about *across all projects*.

If T1 ships first, the UI's `compute*State` functions would consult S1 for stage state and S0 for system mode. If S0 ships first, it would need to work with the current (drifting) UI state and be updated when T1 lands.

**Recommended sequencing:** S0 should be designed to be UI-agnostic. The global banner can be added independently of the per-row re-centering. The two efforts can ship in either order.

### 3.6 Relationship to the swarm manager

The user noted that the swarm manager is "the closest thing to what we need to expand upon." This is accurate:

- The swarm manager (`open_swarm_window` / `close_swarm_window` in the scheduler) already implements a **temporary global mode** — when a swarm window is open, other projects can't start new stages. This is a microcosm of what S0 needs to do.
- The drain timeout mechanism (10-minute force-cancel for stages that don't yield) is exactly the pattern S0's PAUSING_ALL state needs.
- The capacity change broadcast (`_broadcast_capacity_change`) is the event-driven notification pattern S0 should use.
- The hold primitive (`is_held()` polled by workers before each LLM dispatch) is the mechanism S0 could use to block in-flight LLM calls during PAUSING_ALL — set a global hold that all workers check.

**However:** the swarm manager is tightly coupled to the scheduler and is complex (AIMD, concurrency discovery, drain targets, cooldowns). The goal is to **simplify**, not to add more complexity to the scheduler. S0 should be a separate, simpler state machine that *uses* the scheduler's primitives (holds, capacity broadcasts) but doesn't *extend* the scheduler's logic.

**Design principle:** S0 is a mode switch. The scheduler is a resource allocator. S0 tells the scheduler "stop accepting new work" and the scheduler already knows how to do that (it does it for swarm/exclusive). S0 doesn't need to know about AIMD, concurrency discovery, or drain timeouts — it just needs to call `scheduler.set_global_hold(True)` and let the scheduler handle the mechanics.

---

## 4. Implementation Surface (what files would change)

This is a **seed for the next researcher**, not an implementation plan. Files are listed by concern, not by execution order.

### 4.1 New files

| File | Purpose |
|---|---|
| `src/prep/services/pipeline/global_state.py` | `GlobalOrchestratorStateMachine` — the S0 state machine, states, events, transition table, persistence |
| `src/prep/services/pipeline/llm_availability.py` | LLM availability probe — periodic health check of configured endpoints, provider-aware (Ollama `/api/ps`, vLLM `/health`, cloud status) |
| `src/prep/api/routers/global_control.py` | API endpoints: `GET /system/global-state`, `POST /system/pause-all`, `POST /system/resume-all` |
| `docs/Phase148_Global-LLM-Pause/PROPOSAL_global-orchestrator-state-machine.md` | The actual proposal (to be written by the next researcher) |

### 4.2 Modified files

| File | Change |
|---|---|
| `src/prep/services/pipeline/orchestrator.py` | Consult S0 before starting new groups. Wire `pause_all()` / `resume_all()` methods that iterate `_runs` and fire PAUSE/RESUME on each. |
| `src/prep/services/pipeline/scheduler.py` | Add `set_global_hold(bool)` — when True, `acquire()` returns False for all new requests. Reuse existing hold mechanism. |
| `src/prep/services/pipeline/state_machine.py` | No changes to S1 itself, but S0's bulk PAUSE/RESUME will call `transition(Event.PAUSE)` on each S1 instance. |
| `src/prep/core/watcher.py` | Check S0 state before enqueuing new work. S0 PAUSING_ALL/PAUSED_ALL/DEGRADED -> watcher disabled. |
| `src/prep/api/routers/queue.py` | Include S0 state in the queue response. Add pause-all/resume-all endpoints (or put them in a new router). |
| `src/prep/api/routers/llm.py` | Wire the availability probe results into S0's DEGRADED transition. |
| `src/prep/server.py` | Initialize S0 on daemon startup. Restore persisted S0 state. |
| `src/prep/dashboard/src/App.tsx` | Add global status banner component. |
| `src/prep/dashboard/src/hooks/useEnrichment.ts` | Consult S0 state to determine if new pipeline actions are allowed. |
| New dashboard component | `GlobalStatusBanner.tsx` — persistent banner showing system mode + reason + pause/resume button. |

### 4.3 What does NOT change

- The per-group state machine (S1) — its states, events, and transition table are unchanged.
- The 15-stage pipeline — stages, groups, and sequencing are unchanged.
- The scheduler's AIMD, concurrency discovery, swarm windows — these continue to operate under S0.
- The MCP server's read-only tools — `prep`, `prep_search`, `prep_audit`, `prep_impact`, `prep_concepts`, `prep_observe` all continue working during PAUSED_ALL.
- The journal, manifest store, recovery manager — these continue to operate (recovery might need to check S0 state before resuming paused runs).

---

## 5. Seeds for Future Investigation (explicitly not solved here)

### 5.1 LLM availability detection

The user mentioned several possible approaches. These are seeds, not decisions:

1. **Polling GPU status:** Call Ollama `/api/ps` to check loaded models and VRAM. If the target model isn't loaded and VRAM is insufficient, transition to DEGRADED. vLLM's `/health` and `/metrics` provide similar signals. LM Studio's `lms ps --json` shows loaded models + queued predictions.

2. **Halbert MCP integration:** If Halbert MCP exposes GPU availability, S0 could call it before allowing a new pipeline run. This would be a custom integration point — no standard tool does this.

3. **Cloud credit panel:** A UI panel that connects to cloud AI provider accounts (Ollama Cloud, OpenAI, Anthropic) and shows remaining credits/quota. If credits are exhausted, S0 transitions to DEGRADED. This requires API integrations with each provider's billing/quota endpoint.

4. **Reactive failure detection:** The scheduler already sees 503s, 429s, and rate-limit headers via AIMD. Extend this to signal S0 when failures cross a threshold (e.g., "5 consecutive 503s from the same endpoint" or "402 Payment Required").

5. **Hybrid:** Combine reactive (immediate) with polling (background). Reactive catches acute failures; polling catches chronic unavailability.

### 5.2 Auto-restart logic

The user explicitly said "we don't need to solve all the details exactly for automatically restarting." These are seeds:

1. **Probe-based auto-recovery:** When S0 is DEGRADED, the LLM availability probe runs on a configurable interval (default 60s). When the probe succeeds N consecutive times (default 3), S0 transitions back to NORMAL and paused runs auto-resume.

2. **User-gated recovery:** S0 transitions to DEGRADED automatically but requires user confirmation to transition back to NORMAL. The UI shows "LLM appears to be available again — click Resume to continue."

3. **Scheduled retry:** S0 attempts recovery at increasing intervals (1m, 5m, 15m, 1h) to avoid hammering a dead endpoint.

4. **Partial recovery:** If only one of multiple LLM endpoints is available, S0 could transition to a "PARTIAL" state where only non-LLM stages and stages using the available endpoint can run.

### 5.3 The "simplify" goal

The user's stated goal is to "simplify things in the end." The current system has:
- 9 state stores that drift
- A 5254-line orchestrator
- A 2800-line scheduler
- 20+ open UI reliability findings

S0 should not add to this complexity. Design principles for simplification:

1. **S0 should be small.** Target: under 300 lines for the state machine itself. The complexity should be in the integration points, not the state machine.

2. **S0 should reduce the number of cross-project coordination paths.** Today, cross-project logic is spread across the orchestrator (iterate `_runs`), the scheduler (swarm/exclusive/boost), the queue API (aggregation), and the UI (per-project polling). S0 should centralize the "what mode is the system in" question so these other components can delegate to it.

3. **S0 should make the UI simpler.** Instead of the UI polling 9 state stores and deriving state, it should poll S0 for system mode and S1 for per-project state. The global banner is a single component, not a per-project derivation.

4. **S0 should make pause/resume simpler.** Today, pausing all projects requires iterating all active runs and calling `pause_*()` on each group. S0's `pause_all()` should be a single call that handles the iteration, drain, and state persistence.

5. **The long-term simplification path:** S0 + Phase 145 T1 (S1 re-centering) together would give the UI two clear sources: S0 for system mode, S1 for per-project state. This would replace the current 9-store drift with a 2-store hierarchy. The other 7 stores (S2-S9) become derived views or internal implementation details, not UI-consultiing sources.

---

## 6. Recommended Next Steps for the Next Researcher/AI

1. **Read this document + Phase 148 README + RESEARCH_QUESTIONS.md.** This is the starting point.

2. **Read Phase 145's `REFERENCE_canonical-pipeline-behavior.md`** for the state-store inventory and the proposed ownership rule. S0 needs to fit into this framework as the canonical store for "system mode."

3. **Read Phase 145's `PROPOSAL_state-machine-re-centering-v1.md`** to understand the existing re-centering effort. S0 should be designed to compose with T1, not compete with it.

4. **Read Phase 91's `01_Resource_Allocation_Design.md`** to understand the scheduler's existing tier system. S0's PAUSING_ALL is conceptually similar to a global exclusive window.

5. **Trace the code path** for a two-project scenario: start project A, let it reach stage 6 (enrichment), start project B. Follow how the scheduler, orchestrator, and UI each react. This is the scenario that exposed §2k (cross-project work loss) and it's the scenario that S0 needs to handle gracefully.

6. **Write `PROPOSAL_global-orchestrator-state-machine.md`** with:
   - Exact state definitions and transition table
   - Integration points with orchestrator, scheduler, watcher, MCP server
   - Persistence and recovery design
   - UI design (global banner + pause/resume button)
   - LLM availability probe design (start with reactive, add polling as phase 2)
   - TDD step list
   - Risk register

7. **Scrutinize the proposal** before any execution. The Phase 145 corpus has shown that proposals in this codebase need scrutiny — 11 defects were found in the v1 re-centering proposal.

8. **Consider the Halbert MCP integration** as a separate workstream. If Halbert can expose GPU availability, it would be a unique capability that no other tool has. But it's a dependency on an external system and should not block the core S0 design.

---

## 7. Appendix — External Tool Sources

### Tools surveyed

| Tool | Documentation sources |
|---|---|
| Ray | [Scheduling](https://docs.ray.io/en/latest/ray-core/scheduling/index.html), [Resources](https://docs.ray.io/en/latest/ray-core/scheduling/resources.html), [GCS](https://docs.ray.io/en/latest/ray-core/fault_tolerance/gcs.html), [Namespaces](https://docs.ray.io/en/latest/ray-core/namespaces.html), [Multi-tenancy FAQ](https://docs.ray.io/en/master/cluster/faq.html), [cgroup v2](https://docs.ray.io/en/latest/ray-core/resource-isolation-with-cgroupv2.html), [Serve Multiplexing](https://docs.ray.io/en/releases-2.49.1/serve/model-multiplexing.html), [Dashboard](https://docs.ray.io/en/latest/ray-observability/getting-started.html) |
| Prefect | [Work Pools](https://docs.prefect.io/v3/concepts/work-pools), [Bulk Schedule Pause](https://docs.prefect.io/v3/how-to-guides/deployments/manage-schedules), [Global Concurrency Limits](https://docs.prefect.io/v3/concepts/global-concurrency-limits), [Automations](https://docs.prefect.io/v3/concepts/automations), [Per-Worker Concurrency](https://docs.prefect.io/v3/examples/per-worker-task-concurrency) |
| Dagster | [Managing Concurrency](https://docs.dagster.io/guides/operate/managing-concurrency), [Run Queue Limits](https://docs.dagster.io/guides/operate/managing-concurrency/run-queue-limits), [Concurrency Pools](https://docs.dagster.io/guides/operate/managing-concurrency/concurrency-pools), [Troubleshooting](https://docs.dagster.io/guides/operate/managing-concurrency/troubleshooting-concurrency), [Daemon](https://docs.dagster.io/deployment/execution/dagster-daemon) |
| Airflow | [Scheduler](https://airflow.apache.org/docs/apache-airflow/3.0.1/administration-and-deployment/scheduler.html), [Tasks](https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/tasks.html), [Pools](https://airflow.apache.org/docs/apache-airflow/stable/administration-and-deployment/pools.html), [CLI](https://airflow.apache.org/docs/apache-airflow/stable/cli-and-env-variables-ref.html), [Datasets](https://airflow.apache.org/docs/apache-airflow/2.9.3/authoring-and-scheduling/datasets.html) |
| Argo Workflows | [Concepts](https://argoproj.github.io/argo-workflows/workflow-concepts/), [Suspend](https://argo-workflows.readthedocs.io/en/latest/walk-through/suspending), [Synchronization](https://argo-workflows.readthedocs.io/en/latest/synchronization/), [Parallelism](https://argo-workflows.readthedocs.io/en/latest/parallelism/) |
| Tekton | [PipelineRun Status](https://tekton.dev/docs/pipelines/pipelineruns/), [Events](https://tekton.dev/docs/pipelines/events/), [Compute Resources](https://tekton.dev/docs/pipelines/compute-resources/), [Metrics](https://tekton.dev/docs/pipelines/metrics/) |
| Temporal | [Workflows](https://docs.temporal.io/workflows), [Event History](https://docs.temporal.io/encyclopedia/event-history), [Workflow Pause](https://docs.temporal.io/encyclopedia/workflow/workflow-pause), [Worker Tuning](https://docs.temporal.io/develop/worker-tuning-reference), [Task Queue](https://docs.temporal.io/task-queue), [Child Workflows](https://docs.temporal.io/child-workflows), [Web UI](https://docs.temporal.io/web-ui) |
| Celery | [Control API](https://docs.celeryq.dev/en/latest/reference/celery.app.control.html), [Tasks](https://docs.celeryq.dev/en/main/userguide/tasks.html), [Optimizing](https://docs.celeryq.dev/en/stable/userguide/optimizing.html) |
| RQ | [Suspend/Resume](https://python-rq.org/docs/), [Rate Limiting](https://python-rq.org/rq_internals/rate_limit/), [Monitoring](https://python-rq.org/docs/monitoring/) |
| Dramatiq | [Worker source](https://dramatiq.io/_modules/dramatiq/worker.html), [Advanced](https://dramatiq.io/advanced.html), [Guide](https://dramatiq.io/guide.html) |
| vLLM | [Health](https://docs.vllm.ai/en/stable/api/vllm/entrypoints/serve/instrumentator/health/), [Online Serving](https://docs.vllm.ai/en/stable/serving/online_serving/), [Metrics](https://docs.vllm.ai/en/stable/usage/metrics/), [Metrics Design](https://docs.vllm.ai/en/stable/design/metrics/) |
| Ollama | [/api/ps](https://docs.ollama.com/api/ps), [FAQ/GPU](https://docs.ollama.com/faq), [GPU Support](https://docs.ollama.com/gpu) |
| LM Studio | [REST API](https://lmstudio.ai/docs/developer/rest), [List Models](https://lmstudio.ai/docs/developer/rest/list), [Load](https://lmstudio.ai/docs/developer/rest/load), [CLI ps](https://lmstudio.ai/docs/cli/local-models/ps), [Parallel Requests](https://lmstudio.ai/docs/app/advanced/parallel-requests), [TTL/Auto-Evict](https://lmstudio.ai/docs/developer/core/ttl-and-auto-evict) |

### Key takeaway from the survey

**No tool in the surveyed set has a true "global state machine" that tracks system-wide mode.** The universal pattern is: a thin admission controller (queue/pool/schedule on-off) + per-execution state machines. SourcePrep's S0 should follow this pattern — be the thin layer, not a monolith.

The closest analogues to what SourcePrep needs are:
- **RQ's `suspend`/`resume`** — global pause that stops all workers from picking up new jobs while in-flight jobs continue. This is the "schedule pause" half.
- **vLLM's `/pause`/`/resume`** — global pause for a serving engine. This is the "execution pause" half.
- **Prefect's work pool pause** — pauses a category of work while leaving the orchestration server alive. This is the "daemon stays alive" pattern.
- **Temporal's per-workflow pause** — the mechanics of pausing a state machine (no new tasks dispatched, in-flight continues, signals queued). This is how S0 should interact with S1.
