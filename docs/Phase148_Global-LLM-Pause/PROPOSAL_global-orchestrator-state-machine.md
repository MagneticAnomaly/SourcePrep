# PROPOSAL: Global Orchestrator State Machine (S0)

**Status:** Superseded for review by [v2](PROPOSAL_global-orchestrator-state-machine-v2.md), drafted 2026-11-14. Do not implement or send this v1 for external review; its serve/build split, QUEUED handling and unconditional resume of user-paused runs are obsolete.
**Date:** 2026-09-08
**Author:** Devin research pass
**Predecessor docs:**
- `RESEARCH_global-orchestration-and-state-machine.md` (architecture analysis + 12-tool survey)
- `RESEARCH_serve-vs-build-and-resource-toggles.md` (serve/build split + 20-tool survey)
- `RESEARCH_QUESTIONS.md` (18 open questions, 4 answered)
**Related phases:** Phase 145 (Pipeline UI Reliability), Phase 150 (Dashboard IA Redesign), Phase 91 (Queue Refinement), Phase 117 (Rebuild Granularity)

---

## Reviewer's Guide

This proposal is structured for scrutiny, not approval. Each section is independently checkable.

1. **Section 1** — the state machine itself. Check the transition table for missing or impossible transitions.
2. **Section 2** — integration with existing code. Every file path and method name is cited. Verify the claims against the actual code.
3. **Section 3** — the serve/build split. Check the migration logic and backward compatibility.
4. **Section 4** — resource toggles. Check the interaction with the existing scheduler hold mechanism.
5. **Section 5** — persistence and recovery. Check that daemon restart behavior is correct.
6. **Section 6** — API surface. Check that endpoints are sufficient and consistent.
7. **Section 7** — UI design. Check against Phase 150's R3 task model and R6 sidebar findings.
8. **Section 8** — implementation sequence. Check dependencies and ordering.
9. **Section 9** — risk register. Check for missing risks.
10. **Section 10** — TDD plan. Check that tests cover the risk register.

**Key claims to verify:**
- That `PipelineOrchestrator._pause_group()` can be called on every active run simultaneously without deadlock (it acquires `self._lock`).
- That the scheduler's `set_hold()` mechanism can be used as a global gate by setting holds on all (project, endpoint) pairs.
- That `inactive` projects are already served by MCP (server.py:787-790 filters to `activity_status in ("active", "inactive")`).
- That the watcher's `_state` field can be set to `"disabled"` externally to stop it from enqueuing work.
- That `startup_recovery()` in orchestrator.py:4792 can be extended to restore S0 state.

---

## 1. The S0 State Machine

### 1.1 States

```
NORMAL          System is operating normally.
                New pipeline work accepted for all building projects.
                All resource toggles ON (subject to per-project settings).

PAUSING_ALL     Global pause requested. Drain in progress.
                No new pipeline stages can start.
                In-flight LLM calls drain to completion (or drain timeout).
                Watcher is disabled (no new file-change triggers).
                Per-group state machines transition RUNNING -> PAUSING -> PAUSED.
                MCP read-only tools continue serving.

PAUSED_ALL      Global pause complete. No LLM/embedding/Rust stages in flight.
                No new work starts. Daemon + MCP alive for read-only queries.
                All per-group state machines are PAUSED or terminal.
                Persisted to disk — survives daemon restart.

DEGRADED        LLM availability probe detected a problem.
                LLM resource toggle is OFF; Embedding + Rust toggles remain ON.
                Rust + Embedding stages continue; LLM stages are blocked.
                New non-LLM pipeline work continues for building projects.
                Auto-recovery polling is active (if configured).
                User is notified with reason + recovery status.

EMERGENCY       Critical system state. All resource toggles OFF.
                All pipeline work halted. Daemon + MCP alive.
                Requires manual intervention or automated recovery.
```

### 1.2 Transition table

```
                    ┌─────────────────────────────────────────────┐
                    │                                             │
                    v                                             │
NORMAL ──pause_all()──> PAUSING_ALL ──drain_complete──> PAUSED_ALL │
  │                        │                                     │
  │                        │                                     │
  │                        │ llm_probe_fail                       │
  │                        v                                     │
  │                     DEGRADED <──resume_all()── PAUSED_ALL     │
  │                        │                      (if probe still  │
  │                        │                       failing)        │
  │                        v                                      │
  │                     EMERGENCY                                  │
  │                        │                                      │
  └────────────────────────┘                                      │
  (manual recovery or                                             │
   auto-recovery success)                                         │
                                                                   │
PAUSED_ALL ──resume_all()──> NORMAL (if LLM available)            │
PAUSED_ALL ──resume_all()──> DEGRADED (if LLM still unavailable)  │
DEGRADED ────llm_probe_ok──> NORMAL (auto or manual)              │
DEGRADED ────all_probes_fail──> EMERGENCY                         │
EMERGENCY ──manual_reset──> NORMAL                                │
```

### 1.3 Transition rules

| From | Event | To | Guard / Condition |
|---|---|---|---|
| NORMAL | `pause_all()` | PAUSING_ALL | User-initiated or system-initiated |
| PAUSING_ALL | all runs PAUSED or terminal | PAUSED_ALL | Drain complete (all S1 instances flushed) |
| PAUSING_ALL | drain_timeout (10 min) | PAUSED_ALL | Force-cancel remaining stages |
| PAUSING_ALL | `resume_all()` | NORMAL | User cancels the pause before it completes |
| PAUSED_ALL | `resume_all()` | NORMAL | LLM probe succeeds (or no probe configured) |
| PAUSED_ALL | `resume_all()` | DEGRADED | LLM probe fails |
| NORMAL | `llm_probe_fail` | DEGRADED | Auto-detected LLM unavailability |
| DEGRADED | `llm_probe_ok` (N consecutive) | NORMAL | Auto-recovery (N default 3) |
| DEGRADED | `resume_all()` | NORMAL | Manual override — user forces resume |
| DEGRADED | `all_probes_fail` | EMERGENCY | All resource probes failing |
| EMERGENCY | `manual_reset()` | NORMAL | Requires explicit user action |
| Any | daemon_restart | (restore from disk) | Persisted state is restored |

### 1.4 State machine implementation

```python
# src/prep/services/pipeline/global_state.py

class GlobalState(str, enum.Enum):
    NORMAL = "normal"
    PAUSING_ALL = "pausing_all"
    PAUSED_ALL = "paused_all"
    DEGRADED = "degraded"
    EMERGENCY = "emergency"

class GlobalOrchestratorStateMachine:
    """Thin global state machine (S0) above the per-group state machines (S1).

    S0 owns:
      - Global execution mode (NORMAL / PAUSING_ALL / PAUSED_ALL / DEGRADED / EMERGENCY)
      - Resource toggles (llm_enabled, embedding_enabled, rust_enabled)
      - Pause reason + recovery status
      - Persistence to disk for daemon restart recovery

    S0 does NOT own:
      - Per-project pipeline state (that's S1 / PipelineGroupStateMachine)
      - Resource allocation (that's PipelineScheduler)
      - File watching (that's AutoRebuildWatcher)
      - MCP serving (that's the MCP server)

    S0 coordinates: it tells the scheduler, orchestrator, and watcher
    what mode the system is in. Those components make their own decisions
    within the constraints S0 sets.
    """

    _DRAIN_TIMEOUT_SECONDS = 600  # 10 minutes, matching swarm drain timeout
    _PERSIST_FILE = "global_state.json"  # in data_dir

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: GlobalState = GlobalState.NORMAL
        self._reason: str = ""
        self._llm_enabled: bool = True
        self._embedding_enabled: bool = True
        self._rust_enabled: bool = True
        self._drain_deadline: float = 0.0
        self._listeners: list[Callable[[GlobalState, str], None]] = []

    # ── State queries ──
    @property
    def state(self) -> GlobalState: ...
    @property
    def reason(self) -> str: ...
    @property
    def is_building_allowed(self) -> bool: ...
    @property
    def llm_enabled(self) -> bool: ...
    @property
    def embedding_enabled(self) -> bool: ...
    @property
    def rust_enabled(self) -> bool: ...

    # ── Transitions ──
    def pause_all(self, reason: str = "user_initiated") -> bool: ...
    def resume_all(self, reason: str = "user_initiated") -> bool: ...
    def set_llm_enabled(self, enabled: bool, reason: str = "") -> bool: ...
    def set_embedding_enabled(self, enabled: bool, reason: str = "") -> bool: ...
    def set_rust_enabled(self, enabled: bool, reason: str = "") -> bool: ...
    def mark_degraded(self, reason: str) -> bool: ...
    def mark_emergency(self, reason: str) -> bool: ...
    def mark_recovered(self, reason: str = "auto_recovery") -> bool: ...

    # ── Drain management ──
    def _check_drain_complete(self) -> bool: ...
    def _force_drain_timeout(self) -> None: ...

    # ── Persistence ──
    def persist(self) -> None: ...
    def restore(self) -> None: ...

    # ── Event bus ──
    def add_listener(self, fn: Callable[[GlobalState, str], None]) -> None: ...
    def _notify(self, new_state: GlobalState, reason: str) -> None: ...

    # ── Status (for API/UI) ──
    def status(self) -> dict[str, Any]: ...
```

### 1.5 Module-level singleton

```python
# src/prep/services/pipeline/global_state.py (bottom of file)

global_state = GlobalOrchestratorStateMachine()
```

Following the existing pattern of `pipeline_orchestrator` and `pipeline_scheduler` singletons.

---

## 2. Integration with Existing Code

### 2.1 PipelineOrchestrator

**File:** `src/prep/services/pipeline/orchestrator.py`

**Change:** Add `pause_all()` and `resume_all()` methods that iterate all active runs.

```python
def pause_all(self, reason: str = "user_initiated") -> bool:
    """Pause all active pipeline runs across all projects and groups.

    Iterates self._runs and fires Event.PAUSE on each active (RUNNING)
    state machine. Does NOT touch PAUSED or terminal state machines.
    Returns True if any runs were paused.
    """
    paused_any = False
    with self._lock:
        active_keys = [
            key for key, run in self._runs.items()
            if run.is_active  # RUNNING or PAUSING
        ]
    for key in active_keys:
        project_id, group = key
        if self._pause_group(project_id, group):
            paused_any = True
    return paused_any

def resume_all(self, reason: str = "user_initiated") -> bool:
    """Resume all paused pipeline runs across all projects and groups."""
    resumed_any = False
    with self._lock:
        paused_keys = [
            key for key, run in self._runs.items()
            if run.is_paused
        ]
    for key in paused_keys:
        project_id, group = key
        if self.resume_paused(project_id, group):
            resumed_any = True
    return resumed_any
```

**Why this works:** `_pause_group()` already acquires `self._lock` internally for the transition, then releases it before waiting for the worker flush. Calling it in a loop is safe — each call is independent. The 30-second worker-flush wait in `_pause_group()` means `pause_all()` may take up to 30 seconds per active run. For N concurrent runs, this is sequential. This is acceptable for the expected case (1-3 active runs).

**Concurrency concern:** If `_pause_group()` is slow (30s per run), `pause_all()` could take minutes with many active runs. Mitigation: the drain timeout in S0 (10 minutes) provides an upper bound. If `pause_all()` hasn't completed by the drain deadline, S0 force-cancels remaining runs.

**Alternative considered:** Parallelize the pause calls with threads. Rejected — `_pause_group()` writes to `self._runs` under `self._lock`, and parallel calls would contend. The sequential approach is simpler and correct.

### 2.2 PipelineScheduler

**File:** `src/prep/services/pipeline/scheduler.py`

**Change:** Add a global resource gate that `acquire()` checks before allowing any stage to start.

```python
# In PipelineScheduler.__init__:
self._global_llm_enabled: bool = True
self._global_embedding_enabled: bool = True
self._global_rust_enabled: bool = True

def set_global_resource_enabled(self, queue_type: str, enabled: bool) -> None:
    """Globally enable/disable a resource type (llm/embedding/rust).

    When disabled, acquire() returns False for stages of that queue type.
    In-flight stages are NOT cancelled — they drain naturally.
    """
    with self._lock:
        if queue_type == "llm":
            self._global_llm_enabled = enabled
        elif queue_type == "embedding":
            self._global_embedding_enabled = enabled
        elif queue_type == "rust":
            self._global_rust_enabled = enabled
```

**Where to check:** In `acquire()` on `ComputeSlot`:

```python
# In ComputeSlot.acquire() — add at the top:
def acquire(self, project_id: str, stage_id: str, queue_type: str = "llm") -> bool:
    # Global resource gate (S0)
    if not self._scheduler._is_resource_enabled(queue_type):
        return False
    if not self.has_capacity:
        return False
    ...
```

**Alternative considered:** Use the existing hold mechanism (`set_hold()` on all (project, endpoint) pairs). Rejected — holds are per-(project, endpoint), so a global hold would require iterating all projects and all endpoints. The resource gate is simpler: one boolean per resource type, checked in one place.

**Interaction with holds:** The resource gate and the hold mechanism are independent. A stage must pass BOTH the resource gate AND the hold check to start. This is correct: the resource gate is "is this resource type globally enabled?" and the hold is "is this specific (project, endpoint) pair blocked by exclusive/swarm?"

### 2.3 AutoRebuildWatcher

**File:** `src/prep/core/watcher.py`

**Change:** Check S0 state before enqueuing new work.

```python
# In AutoRebuildWatcher._on_file_change() or _trigger_build() — add at the top:
from prep.services.pipeline.global_state import global_state

def _trigger_build(self, paths: set[str]) -> None:
    if not global_state.is_building_allowed:
        # System is paused — don't trigger. File changes are on disk
        # and will be detected on the next debounce after unpause.
        return
    # ... existing trigger logic ...
```

**Why this is safe:** The watcher already has `_enabled` and `_state` fields. S0 doesn't modify those — it adds a check before the trigger. When S0 returns to NORMAL, the watcher's existing debounce mechanism will detect any file changes that occurred during the pause and trigger a rebuild.

**Edge case:** If the watcher is in the middle of a debounce timer when S0 enters PAUSING_ALL, the timer fires but `_trigger_build()` returns early. The pending paths are still in `_pending_paths` and will be re-triggered on the next debounce after unpause. No work is lost.

### 2.4 MCP Server

**File:** `src/prep/mcp/server.py`

**Change:** No changes needed for read-only tools.

The MCP server's read-only tools (`prep`, `prep_search`, `prep_audit`, `prep_impact`, `prep_concepts`, `prep_observe`) do not make LLM calls. They read from the existing index on disk. They continue working during PAUSED_ALL.

The project filter at `server.py:787-790` already filters to `activity_status in ("active", "inactive")`. With the serve/build split (Section 3), this filter would check `serve=True` instead. But for v1, no change is needed — the existing filter is sufficient.

### 2.5 Server Startup

**File:** `src/prep/server.py`

**Change:** Restore S0 state on daemon startup.

```python
# In lifespan() startup, after pipeline_orchestrator.startup_recovery():
from prep.services.pipeline.global_state import global_state
global_state.restore()
if global_state.state == GlobalState.PAUSED_ALL:
    logger.info("Restoring global pause state — system starting in PAUSED_ALL")
    # Don't auto-resume — the user paused for a reason.
    # Pipeline orchestrator's startup_recovery() will hydrate paused runs
    # but they won't start because S0 is PAUSED_ALL.
```

**Interaction with existing recovery:** `startup_recovery()` calls `_hydrate_paused_runs_from_disk()` which creates PAUSED state machines for runs that were paused when the daemon crashed. With S0 in PAUSED_ALL, these runs are hydrated as PAUSED (correct) and won't auto-start (because the scheduler's resource gate blocks acquisition). When the user calls `resume_all()`, S0 transitions to NORMAL, the resource gate opens, and the orchestrator's `resume_all()` fires RESUME on each PAUSED S1 instance.

---

## 3. The Serve/Build Split

### 3.1 Config schema change

**Current:** `config.active: bool` (single flag)
**Proposed:** `config.serve: bool` + `config.build: bool` (two flags)

### 3.2 Migration

```python
# In ProjectRegistry or project_helpers.py — migration on first load:

def _migrate_serve_build(config: dict) -> dict:
    """Migrate legacy active/archived flags to serve/build."""
    if "serve" in config and "build" in config:
        return config  # Already migrated
    if "archived" in config and config["archived"]:
        config["serve"] = False
        config["build"] = False
    else:
        active = config.get("active", True)
        config["serve"] = True  # inactive projects are still served
        config["build"] = active
    return config
```

### 3.3 Where the flags are checked

| Location | Current check | New check |
|---|---|---|
| `state_machine.py` `ActiveProjectGuard` | `is_project_active()` | `is_project_build()` |
| `mcp/server.py` project filter | `activity_status in ("active", "inactive")` | `is_project_serve()` |
| `watcher.py` start/stop | (implicit via activity) | `is_project_build()` |
| `crud.py` manual rebuild endpoints | `require_project_writable()` | `require_project_buildable()` |
| `orchestrator.py` `run_fast_sync()` | `_check_project_active()` | `_check_project_build()` |

### 3.4 Backward compatibility

- `config.active = True` → `serve=True, build=True` (full mode)
- `config.active = False` → `serve=True, build=False` (serve-only — today's "inactive")
- `config.archived = True` → `serve=False, build=False` (fully off — today's "locked")
- Projects without `serve`/`build` fields get them derived on first load. No data loss.
- The API continues to accept `config.active` for backward compatibility — it maps to `build`.

### 3.5 Free tier interaction

Currently, Free tier has max 3 active projects. With the split:
- The limit applies to **serve** projects (not build projects).
- A user can have unlimited build-only projects (background reindexing).
- Only 3 projects can be served to MCP simultaneously.

This is a policy decision that needs confirmation from Eric.

---

## 4. Resource Toggles

### 4.1 The three toggles

| Toggle | Default | Stages blocked when OFF | Stages that continue |
|---|---|---|---|
| LLM | ON | 9 LLM stages (inferred_edges, catalogue, enrichment, group_reasoning, clustering, deepening, atlas, concepts, audit) | 4 Rust + 2 Embedding stages |
| Embedding | ON | 2 Embedding stages (knowledge, deep_knowledge) | 4 Rust + 9 LLM stages |
| Rust | ON | 4 Rust stages (structural, validation, rules, antibodies) | 9 LLM + 2 Embedding stages |

### 4.2 Implementation

The toggles live on S0 (not the scheduler). S0 calls `scheduler.set_global_resource_enabled()` when a toggle changes.

```python
# In GlobalOrchestratorStateMachine:

def set_llm_enabled(self, enabled: bool, reason: str = "") -> bool:
    with self._lock:
        if self._state == GlobalState.EMERGENCY:
            return False  # Can't toggle resources in emergency
        self._llm_enabled = enabled
    # Apply to scheduler
    pipeline_scheduler.set_global_resource_enabled("llm", enabled)
    # If turning off LLM, also pause all LLM-queue stages
    if not enabled:
        pipeline_orchestrator.pause_stages_by_queue_type(QueueType.LLM)
    # If turning on LLM, resume stages that were paused by the LLM toggle
    else:
        pipeline_orchestrator.resume_stages_paused_by_resource_toggle("llm")
    self.persist()
    self._notify(self._state, reason or f"llm_{'enabled' if enabled else 'disabled'}")
    return True
```

### 4.3 In-flight stage behavior

When a resource toggle is turned OFF:
- **In-flight stages continue to completion** (schedule pause, not execution pause).
- **New stages of that queue type are blocked** (scheduler `acquire()` returns False).
- **Queued stages of that queue type remain queued** (they'll start when the toggle is turned back ON).

When a resource toggle is turned ON:
- **Queued stages of that queue type start** (scheduler dequeues them normally).
- **No automatic resume of paused stages** — the user must call `resume_all()` or the per-project resume.

### 4.4 Interaction with Pause All

`pause_all()` sets all three resource toggles to OFF. `resume_all()` restores them to their pre-pause values (not necessarily all ON — the user may have had LLM OFF before the pause).

---

## 5. Persistence and Recovery

### 5.1 What is persisted

```json
// <data_dir>/global_state.json
{
    "state": "paused_all",
    "reason": "user_initiated",
    "llm_enabled": true,
    "embedding_enabled": true,
    "rust_enabled": true,
    "paused_at": "2026-09-08T14:30:00Z"
}
```

### 5.2 Daemon restart behavior

| S0 state at crash | Behavior on restart |
|---|---|
| NORMAL | Restore as NORMAL. Normal startup. |
| PAUSING_ALL | Restore as PAUSED_ALL (the pause was in progress; treat as complete). |
| PAUSED_ALL | Restore as PAUSED_ALL. Don't auto-resume. User must call `resume_all()`. |
| DEGRADED | Restore as DEGRADED. Resume LLM probe polling. |
| EMERGENCY | Restore as EMERGENCY. Require manual reset. |

### 5.3 Interaction with per-group pause markers

The existing per-group pause markers (`.pipeline_user_pause_{group}.json`) are independent of S0's persistence. A run can be:
- Paused by S0's `pause_all()` → S0 persists PAUSED_ALL, per-group markers are written by `_pause_group()`.
- Paused by the user per-group → per-group marker is written, S0 stays NORMAL.
- On restart: S0 is restored as PAUSED_ALL. `startup_recovery()` hydrates paused runs from per-group markers. The runs are PAUSED (correct). S0 blocks new work (correct). When the user calls `resume_all()`, S0 transitions to NORMAL and the orchestrator resumes all PAUSED runs.

**Edge case:** A run was paused per-group (user paused fast_sync manually) and then S0 entered PAUSED_ALL. On restart, S0 is PAUSED_ALL. The per-group marker exists. `startup_recovery()` hydrates the run as PAUSED. When the user calls `resume_all()`, S0 transitions to NORMAL and `orchestrator.resume_all()` fires RESUME on the PAUSED run. This is correct — the user's manual pause was superseded by the global pause, and the global resume un-pauses everything.

**Alternative considered:** Track which runs were paused by S0 vs by the user, and only resume S0-paused runs on `resume_all()`. Rejected — this adds complexity for a rare edge case. The user can re-pause individual runs after `resume_all()` if needed.

---

## 6. API Surface

### 6.1 New endpoints

```python
# src/prep/api/routers/global_control.py

router = APIRouter(prefix="/system/global", tags=["global-control"])

@router.get("/state")
def get_global_state() -> Dict[str, Any]:
    """Get the current global system state."""
    return ok(global_state.status())

@router.post("/pause-all")
def pause_all(req: PauseAllRequest) -> Dict[str, Any]:
    """Pause all pipeline work across all projects.
    Daemon + MCP remain alive for read-only queries."""
    success = global_state.pause_all(reason=req.reason or "user_initiated")
    return ok({"paused": success, "state": global_state.status()})

@router.post("/resume-all")
def resume_all(req: ResumeAllRequest) -> Dict[str, Any]:
    """Resume all paused pipeline work."""
    success = global_state.resume_all(reason=req.reason or "user_initiated")
    return ok({"resumed": success, "state": global_state.status()})

@router.post("/resources/{resource}")
def set_resource_toggle(resource: str, req: ResourceToggleRequest) -> Dict[str, Any]:
    """Enable/disable a resource type (llm/embedding/rust)."""
    if resource not in ("llm", "embedding", "rust"):
        raise ApiException(400, "INVALID_RESOURCE", f"Unknown resource: {resource}")
    success = global_state.set_resource_enabled(resource, req.enabled, reason=req.reason)
    return ok({"resource": resource, "enabled": req.enabled, "state": global_state.status()})
```

### 6.2 Queue API extension

**File:** `src/prep/api/routers/queue.py`

Add S0 state to the queue response:

```python
# In GET /system/pipeline-queue response:
return ok({
    "queue": [...],
    "nodes": {...},
    "global_state": global_state.status(),  # NEW
})
```

### 6.3 SSE events

S0 emits state-change events on the existing event bus. The dashboard's SSE listener receives these and updates the global control bar.

```python
# S0 emits:
event_bus.emit("global_state_changed", {
    "state": "paused_all",
    "reason": "user_initiated",
    "llm_enabled": True,
    "embedding_enabled": True,
    "rust_enabled": True,
})
```

---

## 7. UI Design

### 7.1 Global control bar

A persistent bar at the top of the dashboard showing system mode and controls.

```
Normal:
┌──────────────────────────────────────────────────────────────────────┐
│  [SourcePrep]   System: Running              [LLM] [Emb] [Rust]      │
│                 All systems operational       [Pause All]            │
└──────────────────────────────────────────────────────────────────────┘

Degraded:
┌──────────────────────────────────────────────────────────────────────┐
│  [SourcePrep]   System: Degraded              [LLM: OFF] [Emb] [Rust]│
│                 LLM endpoint unreachable       [Resume All]          │
│                 Auto-recovery: polling (3/3)                        │
└──────────────────────────────────────────────────────────────────────┘

Paused:
┌──────────────────────────────────────────────────────────────────────┐
│  [SourcePrep]   System: Paused                [Resume All]           │
│                 User initiated — daemon serving                      │
└──────────────────────────────────────────────────────────────────────┘
```

### 7.2 Per-project controls

Each project row in the sidebar gets two toggle indicators:

```
┌──────────────────────────────────────────────────────────────────────┐
│  [star] my-app         [Serve: ON] [Build: ON]    [...]              │
│         Last built: 2h ago                                           │
│                                                                      │
│  [star] legacy-api     [Serve: ON] [Build: OFF]   [...]              │
│         Index frozen — serving existing context                      │
└──────────────────────────────────────────────────────────────────────┘
```

### 7.3 Phase 150 integration

- The global control bar replaces the three competing banners (`DaemonUnhealthyBanner`, `ProjectLimitBanner`, `UpdateBanner`) identified by R6 §4.4.
- The per-project serve/build toggles replace the single active/inactive switch in `ProjectList.tsx` (R6 §2.2).
- The resource toggles extend the `SidebarAIGateway` widget (R6 §1) from display-only to display-and-control.
- In Compact view, the global control bar is the primary control surface. The "Pause All" button is the most important action in Compact.

### 7.4 Iconography

No emojis (per project rules). Use icon fonts or SVG:
- Running: filled circle (green)
- Paused: two vertical bars
- Degraded: triangle with exclamation (amber)
- Emergency: octagon (red)
- LLM toggle: chip/cpu icon
- Embedding toggle: vector/embedding icon
- Rust toggle: gear/engine icon
- Serve: eye icon
- Build: hammer/wrench icon

---

## 8. Implementation Sequence

### Phase A: S0 state machine + resource toggles (backend, no UI)

**Files:**
1. `src/prep/services/pipeline/global_state.py` (new — ~300 lines)
2. `src/prep/services/pipeline/scheduler.py` (add `set_global_resource_enabled`, `_is_resource_enabled`, check in `acquire()`)
3. `src/prep/services/pipeline/orchestrator.py` (add `pause_all()`, `resume_all()`, `pause_stages_by_queue_type()`)
4. `src/prep/core/watcher.py` (add S0 check in `_trigger_build()`)
5. `src/prep/server.py` (restore S0 on startup)
6. `src/prep/api/routers/global_control.py` (new — ~80 lines)
7. `src/prep/api/routers/queue.py` (add `global_state` to response)

**Tests:**
8. `tests/test_global_state.py` (new — state machine transitions, persistence, drain timeout)
9. `tests/test_global_resource_toggles.py` (new — scheduler gate, in-flight behavior)

**Exit criteria:** S0 can be controlled via API. `POST /system/global/pause-all` pauses all runs. `POST /system/global/resume-all` resumes them. Resource toggles block new stages. No UI changes yet.

### Phase B: Serve/Build split (backend + config migration)

**Files:**
1. `src/prep/services/project_helpers.py` (add `is_project_serve()`, `is_project_build()`, migration)
2. `src/prep/services/pipeline/state_machine.py` (`ActiveProjectGuard` → `BuildGuard`)
3. `src/prep/mcp/server.py` (filter by `serve` instead of `activity_status`)
4. `src/prep/core/watcher.py` (check `build` flag)
5. `src/prep/api/routers/projects/crud.py` (handle `serve`/`build` config fields)
6. `src/prep/services/pipeline/orchestrator.py` (`_check_project_active` → `_check_project_build`)

**Tests:**
7. `tests/test_serve_build_split.py` (new — migration, MCP serving, build blocking)

**Exit criteria:** Projects have independent serve/build flags. Serve-only projects are served by MCP but can't build. Config migration is transparent.

### Phase C: UI (dashboard)

**Files:**
1. `src/prep/dashboard/src/components/GlobalControlBar.tsx` (new)
2. `src/prep/dashboard/src/hooks/useGlobalState.ts` (new — polls `/system/global/state`)
3. `packages/ui/src/components/navigation/ProjectList.tsx` (replace single toggle with serve/build pills)
4. `src/prep/dashboard/src/hooks/useProjectManager.ts` (split `handleToggleActive` into serve/build)
5. `src/prep/dashboard/src/App.tsx` (mount GlobalControlBar, replace competing banners)
6. `packages/ui/src/components/navigation/SidebarAIGateway.tsx` (add resource toggle controls)

**Tests:**
7. `tools/playwright_smoke.py` (add assertions for global control bar visibility and state)

**Exit criteria:** Dashboard shows global state bar. User can pause/resume all. Per-project serve/build toggles work. Resource toggles are visible and controllable.

### Phase D: LLM availability probe (optional, can ship after A-C)

**Files:**
1. `src/prep/services/pipeline/llm_availability.py` (new — periodic health check)
2. `src/prep/services/pipeline/global_state.py` (wire probe results to DEGRADED transition)
3. `src/prep/api/routers/llm.py` (expose probe results)

**Exit criteria:** S0 automatically transitions to DEGRADED when LLM endpoints are unreachable. Auto-recovery polls and transitions back to NORMAL when LLM becomes available.

### Dependencies

```
Phase A (S0 + resource toggles) ──> Phase C (UI)
Phase B (serve/build split)    ──> Phase C (UI)
Phase A (S0)                   ──> Phase D (LLM probe)
Phase B and Phase A can run in parallel.
Phase C depends on both A and B.
Phase D depends on A, can run in parallel with B and C.
```

---

## 9. Risk Register

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | `pause_all()` deadlocks because `_pause_group()` acquires `self._lock` | Low | High | `_pause_group()` releases the lock before waiting for worker flush. The loop in `pause_all()` acquires the lock only to snapshot the active keys, then releases it before calling `_pause_group()`. |
| R2 | Drain timeout force-cancels a stage that was about to complete | Medium | Medium | 10-minute drain timeout matches the existing swarm drain timeout. Stages that take >10 min to flush are rare (only large swarm fan-outs). The force-cancel is logged and the stage can be resumed. |
| R3 | S0 persistence file is corrupted on crash | Low | High | Write atomically (temp file + rename). On read failure, default to NORMAL (safe default — better to allow work than to block it). |
| R4 | Serve/build migration loses data for projects with custom config | Low | High | Migration only adds `serve`/`build` fields if they're missing. Existing fields are preserved. Migration is idempotent. |
| R5 | Resource toggle OFF doesn't actually block stages because the check is in the wrong place | Medium | High | Check in `ComputeSlot.acquire()` which is the single entry point for all stage starts. Add a test that verifies stages are blocked. |
| R6 | MCP server serves a project that should be build-only (serve=False) | Low | Low | MCP filter checks `serve` flag. Build-only projects are not served. This is the intended behavior. |
| R7 | Watcher triggers a rebuild during PAUSING_ALL before S0 check takes effect | Low | Low | S0 check is at the top of `_trigger_build()`, before any work is enqueued. The watcher's debounce timer may fire, but the trigger returns early. |
| R8 | S0 and per-group pause markers conflict on restart | Low | Medium | S0 restores as PAUSED_ALL. Per-group markers hydrate runs as PAUSED. Both agree: runs are paused. On `resume_all()`, S0 transitions to NORMAL and orchestrator resumes all PAUSED runs. |
| R9 | Global control bar overlaps with existing banners (R6 §4.4) | Medium | Low | Phase C replaces the three competing banners with the unified global control bar. The existing banners are removed. |
| R10 | Free tier users can't use serve-only because the slot limit counts serve projects | Medium | Medium | This is a policy decision. If the limit should count build projects instead, adjust `get_free_tier_slots()` in Phase B. Needs Eric's confirmation. |
| R11 | `pause_all()` is slow with many active runs (30s per run × N runs) | Medium | Medium | Sequential pause is correct but slow. For v1, accept the slowness — the 10-minute drain timeout bounds it. For v2, consider parallel pause with a thread pool. |
| R12 | LLM availability probe causes false DEGRADED transitions | Medium | Medium | Probe has a configurable threshold (N consecutive failures, default 3). A single transient failure doesn't trigger DEGRADED. Probe timeout is 3s (matching existing `/llm/slots/status`). |

---

## 10. TDD Plan

### 10.1 State machine tests (`test_global_state.py`)

```python
class TestGlobalStateMachine:
    def test_initial_state_is_normal(self): ...
    def test_pause_all_transitions_to_pausing_all(self): ...
    def test_pausing_all_transitions_to_paused_all_when_drain_complete(self): ...
    def test_pausing_all_transitions_to_paused_all_on_drain_timeout(self): ...
    def test_resume_all_from_paused_transitions_to_normal(self): ...
    def test_resume_all_from_paused_transitions_to_degraded_if_llm_unavailable(self): ...
    def test_degraded_transitions_to_normal_on_probe_success(self): ...
    def test_degraded_requires_n_consecutive_probe_successes(self): ...
    def test_emergency_requires_manual_reset(self): ...
    def test_persist_and_restore_roundtrip(self): ...
    def test_restore_defaults_to_normal_on_corrupt_file(self): ...
    def test_resource_toggles_block_correct_stages(self): ...
    def test_resource_toggle_off_does_not_cancel_in_flight(self): ...
    def test_pause_all_sets_all_resource_toggles_off(self): ...
    def test_resume_all_restores_pre_pause_toggle_values(self): ...
    def test_cannot_toggle_resources_in_emergency(self): ...
    def test_listeners_notified_on_state_change(self): ...
```

### 10.2 Scheduler integration tests (`test_global_resource_toggles.py`)

```python
class TestSchedulerResourceGate:
    def test_llm_disabled_blocks_llm_stage_acquire(self): ...
    def test_llm_disabled_does_not_block_embedding_stage(self): ...
    def test_llm_disabled_does_not_block_rust_stage(self): ...
    def test_embedding_disabled_blocks_embedding_stage(self): ...
    def test_rust_disabled_blocks_rust_stage(self): ...
    def test_in_flight_stage_not_cancelled_by_toggle(self): ...
    def test_queued_stage_starts_when_toggle_turned_on(self): ...
    def test_resource_gate_and_hold_are_independent(self): ...
```

### 10.3 Orchestrator integration tests (`test_pause_all.py`)

```python
class TestOrchestratorPauseAll:
    def test_pause_all_pauses_all_active_runs(self): ...
    def test_pause_all_does_not_touch_paused_runs(self): ...
    def test_pause_all_does_not_touch_terminal_runs(self): ...
    def test_resume_all_resumes_all_paused_runs(self): ...
    def test_resume_all_does_not_touch_running_runs(self): ...
    def test_pause_all_with_no_active_runs_returns_false(self): ...
    def test_pause_stages_by_queue_type_only_pauses_llm_stages(self): ...
```

### 10.4 Serve/Build split tests (`test_serve_build_split.py`)

```python
class TestServeBuildSplit:
    def test_migrate_active_true_to_serve_true_build_true(self): ...
    def test_migrate_active_false_to_serve_true_build_false(self): ...
    def test_migrate_archived_true_to_serve_false_build_false(self): ...
    def test_migrate_idempotent(self): ...
    def test_build_guard_blocks_start_when_build_false(self): ...
    def test_mcp_serves_project_when_serve_true_build_false(self): ...
    def test_mcp_excludes_project_when_serve_false(self): ...
    def test_watcher_disabled_when_build_false(self): ...
    def test_manual_rebuild_blocked_when_build_false(self): ...
```

### 10.5 Recovery tests (`test_global_state_recovery.py`)

```python
class TestGlobalStateRecovery:
    def test_restore_paused_all_does_not_auto_resume(self): ...
    def test_restore_normal_starts_normally(self): ...
    def test_restore_degraded_resumes_probe(self): ...
    def test_restore_emergency_requires_manual_reset(self): ...
    def test_paused_all_with_per_group_markers_hydrates_correctly(self): ...
    def test_resume_all_after_restart_resumes_paused_runs(self): ...
```

### 10.6 Smoke tests (Playwright)

```python
class TestGlobalControlBarSmoke:
    def test_global_control_bar_visible_in_normal(self): ...
    def test_pause_all_button_works(self): ...
    def test_resume_all_button_works(self): ...
    def test_resource_toggles_visible(self): ...
    def test_degraded_banner_shows_reason(self): ...
    def test_per_project_serve_build_toggles_visible(self): ...
    def test_serve_only_project_shows_frozen_indicator(self): ...
```

---

## 11. Open Questions for the Reviewer

1. **Is the 5-state model correct?** Should DEGRADED and EMERGENCY be collapsed into one state? Should there be a PARTIAL state (some resources available, others not)?

2. **Is the drain timeout (10 min) appropriate?** The swarm drain timeout is also 10 min. Should the global pause drain timeout be configurable? Should it be shorter (e.g., 5 min) since it's a user-initiated action?

3. **Should `pause_all()` be parallel?** The sequential implementation is simpler but could take minutes with many active runs. Is this acceptable for v1?

4. **Is the serve/build split the right abstraction?** Or should we keep the single `active` flag and add a separate "freeze index" concept?

5. **Should the Free tier limit count serve or build projects?** This is a product/policy decision.

6. **Should the LLM availability probe be reactive (scheduler sees failures) or proactive (periodic health check)?** The research recommends reactive for v1, proactive for v2. Is this the right call?

7. **Should S0 live as a new singleton or as a field on PipelineOrchestrator?** The research recommends a new singleton. Is this the right architectural choice?

8. **Should the resource toggles be persisted across daemon restarts?** The proposal says yes. Is this correct?

9. **What happens to the swarm window when `pause_all()` is called?** Should the swarm window be closed immediately, or should it drain like other stages?

10. **Should `resume_all()` check LLM availability before resuming?** The proposal says yes (transition to DEGRADED if LLM is unavailable). Is this the right behavior, or should `resume_all()` always transition to NORMAL and let stages fail individually?

---

## 12. What This Proposal Does NOT Do

- Does not implement automatic GPU polling or Halbert MCP integration (Phase D seed).
- Does not implement the cloud credit panel (blue-sky seed in research doc).
- Does not implement per-project LLM budgets (blue-sky seed).
- Does not implement the cost dashboard (blue-sky seed).
- Does not implement the freshness envelope indicator in the UI (blue-sky seed).
- Does not redesign the per-group state machine (S1) — that's Phase 145's scope.
- Does not remove the 9 state stores — that's Phase 145 T1's scope.
- Does not implement the Phase 150 dashboard layout redesign — this proposal provides inputs to it.
- Does not implement partial degradation (some LLM endpoints available, others not) — all LLM endpoints are treated as a single resource pool for v1.
