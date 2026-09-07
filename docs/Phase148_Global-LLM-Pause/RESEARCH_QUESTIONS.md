# Research Questions: Global LLM Pause

This document contains open questions and research directives for the AI agent assigned to implement the Global LLM Pause feature.

**Status update (2026-09-07):** Questions 1-4 have been investigated. Answers are summarized below with pointers to the full research in [`RESEARCH_global-orchestration-and-state-machine.md`](RESEARCH_global-orchestration-and-state-machine.md). New questions (Q5-Q8) are open for the next researcher.

## 1. State Machine Integration
- **Current Behavior:** How does the existing "pause" feature work at the pipeline orchestrator level?
  - **Answered:** Pause is per-group. `PipelineOrchestrator` has `pause_fast_sync(project_id)`, `pause_deep_enrichment(project_id)`, `pause_finalize(project_id)`. Each calls `_pause_group()` which fires `Event.PAUSE` on the per-group `PipelineGroupStateMachine` (S1), transitioning RUNNING -> PAUSING -> PAUSED. There is no "pause all" method. See `orchestrator.py:1659-1668` and `state_machine.py:157-158`.
- **Impact of Halting:** If we halt all LLM compute mid-pipeline, what happens to the `.reset_barrier` and in-flight jobs?
  - **Partially answered:** The existing per-group pause uses the PAUSING -> PAUSED transition, which flushes the current stage before pausing. A global pause would fire PAUSE on all active S1 instances simultaneously. The `.reset_barrier` is independent of pause state (it's a scoped-reset disk flag). In-flight jobs would drain via the existing PAUSING mechanism. The drain timeout pattern from the swarm manager (10-minute force-cancel) should be reused. **Open: what happens if a stage is in the middle of a swarm fan-out when global pause fires?**
- **Resumption:** When the user unpauses, what is the exact transition path for jobs that were suspended?
  - **Answered:** S1's existing PAUSED -> RESUME -> RUNNING transition handles this. Stage count continues from checkpoint (not from 0). LLM config is re-read on resume (model can be swapped between pause and resume). A global unpause would fire RESUME on all PAUSED S1 instances. See `state_machine.py:161` and `orchestrator.py:1672`.

## 2. Component Isolation
- **Scheduler vs. Worker:** Should the pause be implemented at the scheduler level or at the LLM client level?
  - **Answered (direction):** Both, in layers. The scheduler level blocks *new* work from starting (S0 sets a global hold — the scheduler already has the hold primitive from Phase 127). The LLM client level blocks *in-flight* calls from continuing — workers already poll `is_held()` before each LLM dispatch. This prevents stages from registering as "failed" because they never start new LLM calls; they flush at the current call boundary and transition to PAUSED. **This is the same pattern Temporal uses for workflow pause: no new tasks dispatched, in-flight activities continue to completion.**
- **Queue Behavior:** Should the file watcher still detect changes and enqueue jobs during global pause?
  - **Answered (direction):** The watcher should be disabled during PAUSING_ALL/PAUSED_ALL. It already has `_state in {disabled, idle, pending}` — S0 would set it to `disabled`. File changes are not lost (they're on disk); the watcher re-enables on unpause and detects changes via its existing debounce mechanism. **Open: should changes that occurred during pause trigger an immediate rebuild on unpause, or wait for the next debounce window?**

## 3. Daemon and MCP Continuity
- **MCP Availability:** Ensure that read-only MCP queries do not route through the LLM execution pathways.
  - **Answered:** `prep`, `prep_search`, `prep_audit`, `prep_impact`, `prep_concepts`, `prep_observe` all read from the existing index — they do not make LLM calls. They will continue working during PAUSED_ALL. No changes needed to the MCP server for read-only tools.
- **Heartbeat:** Does the daemon require periodic LLM health checks that would fail during global pause?
  - **Answered:** No. The daemon does not have periodic LLM health checks today. `GET /llm/slots/status` is on-demand (called by the dashboard), not periodic. The LLM availability probe proposed in the research document would be a *new* periodic check, and it should be disabled during PAUSED_ALL to avoid false DEGRADED transitions.

## 4. UI/UX
- **User Feedback:** Where should the "Global Pause" indicator live on the dashboard?
  - **Answered (direction):** A persistent global status banner at the top of the dashboard, above all project content. Shows current system mode (NORMAL / PAUSING / PAUSED / DEGRADED / EMERGENCY) + reason string + pause/resume button. This is additive to the existing per-project pipeline panel — the per-project rows continue to show S1 state.
- **Actionability:** How do we communicate *why* the pipeline is paused?
  - **Answered (direction):** The S0 state machine carries a `reason` field on each transition. "User initiated pause" vs "LLM credits exhausted (Ollama Cloud)" vs "GPU OOM — model cannot load" vs "Endpoint unreachable." The banner displays this reason. The DEGRADED state specifically surfaces which LLM endpoints are down and whether auto-recovery is active.

## 5. Open Questions for the Next Researcher (new)

- **Q5: Where does S0 live?** New singleton class (`GlobalOrchestratorStateMachine`)? Field on `PipelineOrchestrator`? Extension of `PipelineScheduler`? Research recommends a new singleton — but this needs scrutiny.
- **Q6: How does S0 persist across daemon restarts?** If the daemon crashes during PAUSED_ALL, should it come back as PAUSED_ALL or NORMAL? The existing per-group pause persists via `.pipeline_user_pause_{group}.json` — S0 should follow the same pattern.
- **Q7: How does S0 interact with crash recovery?** `startup_recovery()` currently hydrates paused runs from disk. If S0 is PAUSED_ALL, should recovery still hydrate paused runs (so they're ready to resume on unpause) or skip hydration until unpause?
- **Q8: What is the LLM availability probe strategy?** Reactive (scheduler sees 503/429/402 errors) vs polling (periodic health check) vs Halbert MCP integration vs cloud credit panel. Research recommends starting with reactive and adding polling as phase 2. The Halbert MCP and cloud credit panel are longer-term seeds.
- **Q9: Should S0 have a "PARTIAL" state?** If only one of multiple LLM endpoints is available, should S0 allow non-LLM stages + stages using the available endpoint to continue, while blocking others? Or is this too complex for v1?
- **Q10: How does S0 interact with the swarm window?** If a swarm window is open when global pause fires, should the swarm stage drain (like other stages) or be force-cancelled immediately (since swarm holds exclusive resources)?
