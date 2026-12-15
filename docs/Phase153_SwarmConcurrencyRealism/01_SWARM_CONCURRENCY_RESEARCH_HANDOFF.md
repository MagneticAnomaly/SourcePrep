# Phase 153 — Swarm Concurrency Realism & Architectural Scrutiny Handoff

**Created:** 2026-09-15
**Context:** Scrutiny of the historical "10-worker swarm limitation" in light of real-world multi-agent proof (Claude Code running 38 simultaneous Ollama agents)
**Status:** Reviewed; original universal-cap verdict superseded — see `02_FRONTIER_BYOK_IMPLEMENTATION_PLAN.md`

---

## Review correction — 2026-11-18

The original universal-cap conclusion was wrong. The registry's `10` is Ollama Cloud's published Max-plan limit, not a universal cap on direct BYOK providers. Frontier BYOK instead had broken Auto configuration, RPM-to-connection conversion, wrong-slot compatible-endpoint telemetry, and fixed three/five-worker concept stages.

The reference harness `/Volumes/Thunderbolt/AI/OSS/open-claude-code` retries rejected requests with Retry-After or bounded exponential backoff; it does not convert remaining-request budgets into simultaneous-request limits. The corrected provider-specific implementation and test evidence are in `02_FRONTIER_BYOK_IMPLEMENTATION_PLAN.md`.

Ollama Cloud/local scheduling remains unchanged. No paid live benchmark or automatic settings migration was performed.

---

## 1. Original Executive Summary & Core Verdict (historical; superseded)

The following research claims are retained for context, not as an implementation specification:

Our original hypothesis was that **"Prep/CoDRAG is capping our swarm to 10 for no reason"**:

1. **Ollama has no 10-concurrency cap:** The belief originated from conflating **Ollama Cloud's hosted SaaS pricing tiers** ($100/mo Max plan = 10 concurrent models) with the **Ollama server engine itself**.
2. **Defensive Trauma from Bug F-59:** During Phase 96 (April 2026), worker threads hung during swarm execution. Developers erroneously assumed Ollama choked under >10 requests. F-59 was later proven to be a payload streaming mismatch (`stream=True` in Ollama API payload vs `stream=False` in HTTP client) and socket keep-alive deadlocks—not an Ollama concurrency ceiling. The defensive 10-cap remained in the code.
3. **The Coordinator Does NOT Ingest the Whole Codebase:** Concerns that uncapping the swarm would force a coordinator to ingest the entire codebase up to 512 items into a single prompt are unfounded. The Coordinator only receives a compact 1-line outline summary per cluster/group (~20-30 tokens each). Full contexts and ASTs are only sent to individual workers during fan-out.
4. **Natural Swarm Sizing (e.g., 6 vs 19):** Swarms are naturally bounded by stage workload (e.g. 6 modified clusters, 19 modified groups, or 15 architectural segments). The current 10-cap forces a 19-worker swarm into two sequential waves (10 then 9). Uncapping allows all 19 to run in parallel.
5. **No Token Credits Required for Future Testing:** When ready to test, local models already installed in Ollama (`qwen3:1.7b`, `qwen3:4b`, `qwen3:8b`) can validate 20–40 worker swarms locally with zero API cost.

---

## 2. Where the "10" Cap Was Hardcoded

The 10-worker ceiling is enforced in five distinct layers across the repository:

### Layer A: The Pricing Registry
* **File:** [`src/prep/data/concurrency_limits.json`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/data/concurrency_limits.json#L13)
* **Code:**
  ```json
  "ollama_cloud": {
    "tiers": [
      {"tier_key": "free", "tier_label": "Free", "concurrent": 1},
      {"tier_key": "pro", "tier_label": "Pro", "concurrent": 3},
      {"tier_key": "max", "tier_label": "Max", "concurrent": 10}
    ]
  }
  ```
* **Impact:** Treats 10 as the absolute highest tier for Ollama Cloud models.

### Layer B: Scheduler Dynamic Capacity Clamping
* **File:** [`src/prep/services/pipeline/scheduler.py:dynamic_capacity`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/services/pipeline/scheduler.py#L234-L244)
* **Code:**
  ```python
  if (
      is_cloud
      and self.max_concurrent > 0
      and self.supports_auto_detect is not True
  ):
      return max(1, self.max_concurrent)
  ```
* **Impact:** For Ollama Cloud (and any endpoint without auto-detect rate limit headers), `dynamic_capacity` immediately locks to `max_concurrent` (10). It never discovers higher capacity through AIMD.

### Layer C: Swarm Orchestrator Default & Worker Pool
* **File:** [`src/prep/core/swarm_orchestrator.py`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/core/swarm_orchestrator.py#L255)
* **Code:**
  ```python
  def __init__(self, llm: Optional[LLMClient] = None, concurrency: int = 10, ...):
      ...
      self.concurrency = max(1, concurrency)
  ```
  ```python
  max_workers = min(self.concurrency, total) if total > 0 else 1
  pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="swarm-fanout")
  ```
* **Impact:** Even if a stage has 50 items to process, the thread pool only dispatches 10 in flight at any moment.

### Layer D: Concept Generation Scopes (Strict Validation)
* **File:** [`src/prep/core/concept_generate_grounding.py`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/core/concept_generate_grounding.py#L60-L93)
* **Code:**
  ```python
  def build_worker_scopes(swarm_size: int) -> list[WorkerScope]:
      """Supported sizes: 1, 3, 10."""
      ...
      raise ValueError(f"swarm_size must be one of 1, 3, 10; got {swarm_size}")
  ```
* **Impact:** Hardcoded validation actively crashes with `ValueError` if any caller attempts to pass a `swarm_size` other than 1, 3, or 10.

### Layer E: Concept Validate Swarm Worker Default
* **File:** [`src/prep/core/concept_validate_swarm.py`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/core/concept_validate_swarm.py#L46)
* **Code:**
  ```python
  DEFAULT_MAX_PARALLEL_WORKERS = 5
  ```
* **Impact:** Restricts the validation critique pass to 5 parallel workers regardless of how many concepts were generated.

---

## 3. Scrutiny: What Actually Governs the "Max" Number?

Understanding what determines swarm sizing dispels the fear of unconstrained overload. There are four separate "max" numbers in the system:

```
┌─────────────────────────────────────────────────────────────────────────┐
│ 1. Workload Items: len(items)                                           │
│    - Bounded by Stage & Graph Topology (e.g. 6, 19, 38, or 160 items)    │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │
                                   ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 2. Client ThreadPool: max_workers = min(concurrency, len(items))        │
│    - Currently throttled to 10 by Prep; Claude Code runs at 38           │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │
                                   ▼ HTTP Requests Dispatched
┌─────────────────────────────────────────────────────────────────────────┐
│ 3. Ollama HTTP Request Queue: OLLAMA_MAX_QUEUE (Default 512)            │
│    - Holds incoming sockets; returns 503 only if queue overflows        │
└──────────────────────────────────┬──────────────────────────────────────┘
                                   │
                                   ▼ Active In-Flight Inference
┌─────────────────────────────────────────────────────────────────────────┐
│ 4. Ollama Inference Parallelism: OLLAMA_NUM_PARALLEL (Default 1-4)      │
│    - Actual VRAM context slots processing tokens simultaneously         │
└─────────────────────────────────────────────────────────────────────────┘
```

### 3.1 Workload Sizing Per Stage
Swarm workers are never arbitrarily created; they represent real units in the code graph:
* **Stage 7 (Group Reasoning):** 1 worker per connected component of files (`to_analyze`). In an incremental run, this is typically 5–20 groups. In a full rebuild of a 1,800-file project, it is ~150–166 groups.
* **Stage 5 (Clustering / Module Synthesis):** 1 worker per semantic cluster (`to_synthesize`). Typically 15–40 clusters.
* **Stage 11 (Atlas Generation):** 1 worker per architectural segment (`segments`). Typically 5–20 segments (e.g., `api`, `core`, `services`, `ui`).
* **Stage 13 (Concept Validate):** 1 worker per generated candidate concept. Typically 15–30 candidates.

**Takeaway:** We will never see a random swarm of 512 unless a repository has 512 distinct clusters/groups that changed simultaneously. We naturally see swarms of 6, 19, or 38 depending on project size and diff scope.

---

## 4. Scrutiny: Does the Coordinator Ingest the Entire Codebase?

**No.** The coordinator does not read files, ASTs, or full context.

### What the Coordinator Actually Receives
In [`group_reasoning.py:628-659`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/core/group_reasoning.py#L628-L659):
```python
# Summary: file paths (capped at 5) with architecture layers
paths = []
for nid in members[:5]:
    fp = nid.replace("file:", "", 1) if nid.startswith("file:") else nid
    entry = epistemic.get(nid)
    layer = entry.architecture_layer if entry else "unknown"
    paths.append(f"{fp} ({layer})")
if len(members) > 5:
    paths.append(f"... and {len(members) - 5} more")
summary = "; ".join(paths)
```
The coordinator prompt only receives a list of these summaries:
```
- group:1: src/auth.py (service); src/token.py (model)
- group:2: src/router.py (api); src/middleware.py (controller)
...
```
* For 20 groups: ~400 tokens.
* For 160 groups: ~3,200 tokens.
* Even for 500 groups: ~10,000 tokens (less than 10% of a modern 128k context window).

The **full source code, symbol graphs, and internal edges** are only loaded inside `worker_fn` and sent to individual fan-out workers for their specific assigned group.

### What About Synthesis?
What happens when 38 or 100 workers return results?
Phase 136 Part 09 already implemented **Chunked Synthesis** ([`swarm_orchestrator.py:845-920`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/core/swarm_orchestrator.py#L845-L920)):
* If the number of successful workers exceeds `synthesis_chunk_max_workers` (default 200), the orchestrator automatically slices them into batches of 200, runs intermediate synthesis per batch, and then runs a meta-synthesis pass over the chunk summaries.
* Large swarms are already architecturally protected against context window overflow during synthesis.

---

## 5. Technical Reality: Why Claude Code Runs 38 Agents Smoothly

When Claude Code launches 38 agents against Ollama:
1. **Client Concurrency:** Claude Code does not restrict itself with a 10-worker ThreadPool. It sends 38 HTTP requests.
2. **Queueing vs Refusal:** Ollama's HTTP server receives the 38 connections. Because `OLLAMA_MAX_QUEUE` is 512, Ollama queues all 38 requests into memory immediately.
3. **Continuous Batching:** Ollama processes requests using its loaded KV caches. If `OLLAMA_NUM_PARALLEL` is e.g. 4, Ollama keeps 4 active streams running and immediately promotes the 5th request as soon as the 1st finishes.
4. **No Connection Dropping:** Because the client has sensible timeouts (e.g. 180s–300s) and Ollama's queue avoids 503 drops, all 38 agents proceed and succeed.
5. **Prep's Self-Imposed Lag:** In Prep, forcing work into sequential batches of 10 causes idle gaps between waves (waiting for the slowest worker in wave 1 before starting any in wave 2). Uncapping to 38 keeps Ollama's pipeline continuously saturated.

---

## 6. Risk Analysis of Uncapping Swarm Concurrency

| Risk Factor | Assessment | Mitigation in Place / Needed |
| :--- | :--- | :--- |
| **Ollama Memory (VRAM)** | Controlled by `OLLAMA_NUM_PARALLEL`, not client thread count. | Requests beyond `NUM_PARALLEL` sit in RAM queue, not VRAM. |
| **Python Process Threads** | 38-50 threads in Python `ThreadPoolExecutor` consume ~30MB RAM. | Python handles I/O-bound socket threads easily; `wait=False` prevents zombie leaks. |
| **Worker Timeouts** | If 38 requests queue behind 4 parallel slots, the 38th request waits ~10 turns. | At 5–8s per turn, 38th request begins after ~50s. Per-worker timeout is 180s–300s, providing safe margin. |
| **Coordinator Overload** | Coordinator only receives compact 1-line item summaries. | Even 100 items produce a ~2k token prompt; well within safe limits. |
| **Synthesis Overload** | 50+ workers producing 50 outputs could blow synthesis context. | Protected by Phase 136 `_synthesize_chunked` (chunk size 200). |

---

## 7. Testing Strategy (Zero Credit / Inexpensive Models)

The user noted:
> *"i don't have the credits to run any powerful or meaningful models but I am willing to do tests with a very inexpensive model. I'm also currently running 38 agents so we can't do it now."*

When the 38 Claude Code agents complete, we can execute validation using zero-credit local models:

### Available Local Models (Installed in local Ollama)
Verified via `GET /api/tags`:
* `qwen3:1.7b` (Ultra-fast, ~1.3GB VRAM) — Ideal for testing 38-worker swarm mechanics, prompt assembly, and thread concurrency.
* `qwen3:4b-instruct` (Fast, ~2.5GB VRAM) — Excellent for checking JSON parsing and coordinator assignments.
* `qwen3:8b` (Standard, ~5.2GB VRAM) — Good balance of speed and structural reasoning.

### Synthetic Test Repo
* Use existing test fixtures or a small test repo (e.g. `tests/test_repos/sample_project` or a 20-30 file subset).
* Force fan-out across 20–38 mock items to observe concurrency, queue health, and wall-clock times.

---

## 8. Implementation Plan to Unlock High-Concurrency Swarms

When ready to implement, the following targeted changes will remove the 10-cap:

### Task 1: Relax `build_worker_scopes` in Concept Generation
* **File:** [`src/prep/core/concept_generate_grounding.py`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/core/concept_generate_grounding.py)
* **Change:** Replace the rigid `if swarm_size in (1, 3, 10): raise ValueError` with a dynamic partitioner that groups categories into $N$ scopes (up to the category count or item count).

### Task 2: Parameterize Validation Swarm Concurrency
* **File:** [`src/prep/core/concept_validate_swarm.py`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/core/concept_validate_swarm.py)
* **Change:** Make `max_workers` accept the scheduler's swarm budget instead of hardcoding `DEFAULT_MAX_PARALLEL_WORKERS = 5`.

### Task 3: Uncap Scheduler Swarm Budget & Registry Tiers
* **File:** [`src/prep/data/concurrency_limits.json`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/data/concurrency_limits.json)
* **Change:** Add higher local/custom tiers (e.g., 20, 38, 50, or "Match Workload").
* **File:** [`src/prep/services/pipeline/scheduler.py`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/services/pipeline/scheduler.py)
* **Change:** Allow `full_budget_for_swarm()` to grant up to the user's custom concurrency or local hardware ceiling rather than clamping at 10.

### Task 4: Dynamic Sizing in `SwarmOrchestrator`
* **File:** [`src/prep/core/swarm_orchestrator.py`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep/core/swarm_orchestrator.py)
* **Change:** Ensure `concurrency` can scale to `min(requested_concurrency, len(items))` without an internal 10 default acting as a ceiling.
