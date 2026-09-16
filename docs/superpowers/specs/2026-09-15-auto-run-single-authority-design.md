# Auto-run as the single automation authority

**Date:** 2026-09-15
**Status:** implemented and verified 2026-09-16 (local commits on main)
**Follows:** Phase 150 Amendment A1 (`50e4a85c`), the Serve-over-MCP gate (`6c070c68`)

## Problem

Amendment A1 split the old "Active" toggle into "Serve over MCP" and "Auto-run
incremental builds". The split reached the sidebar and nothing else.

- **Serve still drives the pipeline.** The pipeline panel's `inactive` flag is
  computed from the Serve state (`App.tsx:979`), so flipping Serve greys out
  every Run button and every Manual/Auto pill. On the backend, turning Serve
  off stops the watcher and cancels running pipelines
  (`crud.py:_deactivate_project`), the startup sweep skips any project that is
  not `active` (`server.py`), and several write endpoints refuse inactive
  projects through `require_project_writable`.
- **Auto-run drives nothing on the backend.** `config.auto_rebuild.enabled`
  only gates whether the dashboard starts a watcher
  (`useTraceSystem.ts:shouldAutoWatch`). The watcher's trigger, the deep
  chain, the finalize chain and the startup sweep each read the per-group
  pills in `config.auto_config` instead (`orchestrator.py:_is_fast_sync_auto`,
  `_is_deep_enrichment_auto`, `_is_finalize_auto`). Auto-run on with the pills
  on Manual is a running watcher that never fires; Auto-run off with a pill on
  Auto still fires on daemon restart.
- **The RAG scope does not rebuild itself.** Changing the Knowledge Base
  selection persists `included_paths` and triggers nothing. The RAG index
  (`CodeIndex`) is rebuilt only after deep enrichment completes or through the
  scoped build endpoint, which has no button in the redesigned dashboard. A
  changed selection serves stale search results until one of those happens.

There is no Free tier any more. Nothing in this design keys on `locked`,
`isPro` or slot limits. The residual tier code is a separate cleanup.

## The model

Three layers, each with exactly one owner.

| Layer | Owner | Meaning |
|---|---|---|
| Serve over MCP | `config.active` → `activity_status` | Whether MCP clients can read this project. Nothing else. |
| Auto-run | `config.auto_rebuild.enabled` | Whether the project builds itself: watcher, fast sync, deep, finalize, startup catch-up. |
| Run | one button, stages 1–15 | The manual path. Visible only when Auto-run is off. |

The Knowledge Base scope is not a fourth layer. A selection change is a user
action, so it runs its own scoped embed regardless of Auto-run.

## Behavior

### Serve over MCP

Toggling Serve changes MCP exposure and nothing else. Specifically it no
longer: stops or starts the watcher, cancels or starts pipelines, clears or
restores scheduler priority, gates the startup sweep, or makes any write
endpoint refuse. The MCP-side enforcement shipped in `6c070c68` is the whole
effect.

### Auto-run

`config.auto_rebuild.enabled` is read by every automation decision:

- the dashboard's watcher start (`shouldAutoWatch` becomes this flag alone);
- the watcher's file-change trigger and coverage-gap backstop
  (`_is_fast_sync_auto` returns this flag);
- the deep chain after fast sync (`_is_deep_enrichment_auto`);
- the finalize chain after deep (`_is_finalize_auto`);
- the daemon startup sweep (replaces the `auto_config.fastSync` /
  `deepEnrichment` reads and the `activity_status == "active"` filter).

Missing key means off. One-time migration at daemon start: a project with no
`auto_rebuild` key and `auto_config.fastSync == true` gets
`auto_rebuild.enabled = true`, so nobody's auto-running project goes quiet
after the upgrade. `auto_config` is not read anywhere after this change.

The existing after-deep RAG rebuild (`_trigger_code_index_build`) is
unchanged; it is part of what Auto-run means.

### Run

One button at the top of the pipeline panel, shown only when Auto-run is off.
It calls `POST /projects/{id}/pipeline/all` (`runPipelineAll`), which already
chains fast → deep → finalize by explicit flags, independent of any auto gate.
Disabled while any group is running, with the existing reason tooltip. The
per-stage reruns, provenance chips, scoped rebuilds, stop and reset controls
are unchanged; they are diagnostics and recovery, not modes.

### Knowledge Base scope

Any change to the RAG scope, meaning the global `included_paths` or a named
scope's paths (add, remove, create, delete), schedules a scoped RAG build
after a 2 s debounce from the last change. The build is the existing scoped
build (`POST /projects/{id}/build` with no body, so it derives membership from
the global selection plus every named scope). If a build is already running,
one follow-up build is queued and runs when it finishes; further changes
coalesce into that one. This happens whether Auto-run is on or off. The scope
panel shows the build's progress and result where the header currently shows
the included count; no Run button.

## Removals

Frontend, `packages/ui` and `src/prep/dashboard`:

- the three per-group Manual/Auto/Schedule pills and the group-level Run
  buttons in `GraphEnrichmentPipeline.tsx`;
- `enrichmentAutoConfig` and `handleEnrichmentAutoConfigChange` in
  `useTraceSystem.ts`, including its writes to the global `pipeline_config`
  and to localStorage (`prep_index_auto_rebuild`,
  `prep_enrichment_auto_config`), and `indexAutoRebuild`;
- the pill ↔ deep-schedule sync in `App.tsx`
  (`handleSyncedEnrichmentAutoConfigChange`, `handleSyncedDeepAnalysisScheduleChange`);
- the `inactive` derivation from Serve in `App.tsx:979` and the `inactive`
  prop's effect on pipeline controls.

Backend, `src/prep`:

- `_deactivate_project` and `_activate_project` in `crud.py` stop touching
  the watcher, pipelines and scheduler priority (they become no-ops apart
  from persisting the flag);
- the three `_is_*_auto` gates read `auto_rebuild.enabled`;
- the startup sweep reads `auto_rebuild.enabled` and drops the activity filter;
- `require_project_writable` stops rejecting `inactive`;
- the dead `fast_sync_auto` reader in `_activate_project`;
- `settings.py` no longer accepts `fast_sync_auto` / `deep_enrichment_mode`.

Left in place, explicitly out of scope: the Settings → deep analysis schedule
page and `deep_analysis_schedule` config. It is no longer wired to anything in
the panel. Keeping or removing it is a follow-up decision.

## Error handling

- Scoped RAG build returns 409 while a build runs: the debounce layer treats
  it as "queue one follow-up", never as an error.
- Scoped RAG build fails: toast plus a failed state in the scope panel header;
  the next selection change retries.
- Run pressed while a group runs: the button is disabled, so the case does
  not arise; the endpoint's 409 is still surfaced as a toast if it does.
- Auto-run toggled on while a manual run is in flight: nothing starts twice;
  the watcher starts after the current run completes, as it does today.

## Testing

Backend (pytest):

- flipping only `auto_rebuild.enabled` makes `_is_fast_sync_auto`,
  `_is_deep_enrichment_auto` and `_is_finalize_auto` follow it; `auto_config`
  values are ignored;
- the startup sweep includes an inactive project with Auto-run on and skips an
  active project with Auto-run off;
- PUT `config.active=false` cancels no pipeline and stops no watcher;
- `require_project_writable` accepts an inactive project;
- the migration sets `auto_rebuild.enabled` from a legacy
  `auto_config.fastSync` exactly once and never overwrites an explicit value.

Frontend (vitest):

- the pipeline panel renders no pills and one Run button, only when Auto-run
  is off, disabled while running;
- Serve off does not disable pipeline controls;
- a scope toggle schedules one scoped build after the debounce, and two
  toggles inside the window schedule one;
- a 409 during a running build queues one follow-up.

Live, after a daemon restart: toggle Serve with a pipeline running and confirm
it keeps running; turn Auto-run off, touch a file, confirm nothing starts;
press Run and confirm 1–15 chain; change the scope and confirm a scoped build
starts and `prep_search` reflects the new selection.

## Amendment during implementation (2026-09-16)

The first live check on an unserved project showed the pipeline still
refusing to start: `_check_project_active` in the orchestrator, the
`ActiveProjectGuard` START guard, the after-deep CodeIndex trigger, the
watcher's `trigger_build`, the scheduled-deep evaluator and the three
recovery sweeps (startup self-heal, paused-run hydration, auto-recovery)
all gated on `activity_status == "active"`. They now gate as the model
says: only an archived (locked) project has its builds disabled, and the
background sweeps additionally require auto-run (`automation_allowed`).
Serve over MCP reaches none of them.

Also decided at rollout: Auto-run was on by creation default on 12
projects that had never been served, and the old sweep never acted on
that flag for them. Before the first restart on the new code those 12
were switched off through the API so nothing auto-runs that did not
before; the sidebar toggle now re-enables any of them for real.

## Verification (2026-09-16, live against the restarted daemon)

All checks ran through the daemon API on the `smoke-test` project (unserved,
29 nodes) after a restart onto commit `808a3908`.

| Check | Result |
|---|---|
| Serve toggled on and off while a forced fast sync ran | Run kept going and completed in 36 s; no cancellation logged; deep and finalize did not chain because Auto-run was off. |
| Auto-run off, watcher running, in-scope file changed | Watcher fired and was refused; nothing started in 30 s. |
| Run (stages 1–15) with Auto-run off on the unserved project | Fast sync, deep enrichment and finalize all completed in 115 s. |
| Auto-run on, new traced source file added | Watcher started a fast sync after 8 s; deep and finalize chained; whole chain done in 21 s. |
| Scope change on the unserved project | Orchestrator went debouncing → building → idle; `prep_search` then returned `src/main.rs`. |

Startup after the restart: "0 auto-run trace-enabled project(s) out of 23"
(the 12 default-on projects had been switched off first); no migration
was needed because every project already had an explicit `auto_rebuild` key.

Observed while verifying, outside this change:

- **Modified files are not seen as stale after a completed run.** With
  Auto-run on, appending to a traced Rust file made the watcher fire, but
  `run_fast_sync` answered "no stale/untraced files": `compute_trace_coverage`
  takes its stale set from the last run's changeset, which only refreshes on
  the next structural pass. New files (untraced) are detected live and do
  trigger. This is the existing change-detection design, not the switch;
  it is the same "changeset detection" class already tracked for the
  pipeline.
- **A running watcher with Auto-run off warns on every refused retry** with
  exponential backoff. The dashboard no longer starts a watcher in that
  state, so it is only reachable through the API.

## Follow-ups (not in this change)

- Remove the residual Free-tier code (`Tier.FREE`, `get_free_tier_slots`,
  `isPro` gates).
- Decide the fate of the deep analysis schedule page.
- Bounded graceful shutdown for the daemon while SSE clients are attached
  (recorded as a dogfood observation on `mcp_sse.py`).
