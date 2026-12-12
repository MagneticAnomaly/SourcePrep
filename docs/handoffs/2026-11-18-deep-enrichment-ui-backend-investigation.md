# Deep-enrichment UI/backend investigation — 2026-11-18

## Purpose

Record the user-reported months-long deep-enrichment UI mismatch and the current backend evidence without changing live project state. The product is **SourcePrep**; **Applifier** is one project in its registry, not the app name.

## Current backend evidence

The daemon reports Applifier's `deep_enrichment` group as:

```json
{
  "phase": "paused",
  "current_stage": "deepening",
  "current_stage_index": 3,
  "total_stages": 5,
  "stage_results": {
    "enrichment": "completed",
    "group_reasoning": "completed",
    "clustering": "completed"
  },
  "stage_errors": {},
  "journal_run_id": null,
  "is_active": false,
  "is_paused": true,
  "is_queued": false
}
```

`last_runs.deep_enrichment` is null. The queue contains the same project/group as paused. The other deep-enrichment payloads include real outputs: enrichment `8706`, group_reasoning `175 analyzed`, clustering `5611 modules`, and deep_knowledge `18148 chunks_embedded`. Deepening has zero scored items and is idle.

The current daemon's `/health` endpoint reports `code.stale: true` with 36 changed backend files. Do not treat this as a fresh-code verification of the repaired Phase145 rollback draft. No daemon restart, rebuild, or new pipeline run was started during this investigation.

## What this proves

The group is **paused at `deepening`**, not failed and not merely spinning forever. The first three deep-enrichment stages completed. A correct dashboard should show:

- completed rows for `enrichment`, `group_reasoning`, and `clustering`;
- a paused row at `deepening` with the paused affordance;
- no generic broken/failed group state.

This is the exact mismatch the user described: the backend can run and retain completed outputs while the frontend makes the group look broken. The state-machine work must preserve this distinction through hydration, snapshot/reducer handling, row resolution, and rendering.

## Current resolver and UI contract

`stageResolver.ts` treats `paused` as a positional phase. A live run's `current_stage` anchors downstream rows; completed verdicts in `stage_results` take precedence over cold state. `livePausedStage()` identifies the paused row.

`GraphEnrichmentPipeline.tsx` derives `deepLivePaused` from the group view and passes `isPaused` to the stage row. A paused stage uses the paused style and can show Resume. This means the current source has an explicit paused-state path; the backend evidence should not be reduced to a generic error state.

The existing UI tests cover completed-group rendering and the stage resolver's paused positional rule. The review did not establish that every running dashboard instance is serving that exact source or that a real browser render matches it.

## Historical finding

`docs/Phase145_Pipeline-UI-Reliability/FINDING_dashboard-stale-deep-enrichment-after-completion.md` records the older SourcePrep self-index case where the API said every deep-enrichment stage completed while the UI showed spinning or not-done rows. The finding separates stale-running, completed-but-not-done, literal "Not run", and coverage-over-100% classes. The current Applifier case is different in shape: it is paused at `deepening`, not completed, so it must not be mislabeled as a completed-but-broken group.

## Naming check

The registered project name `Applifier` is legitimate project data. It must not replace **SourcePrep** in product UI, handoff prose, or descriptions of the app. The repository checkout path contains the historical directory name `CoDRAG`; that path is not a product label. Historical docs and test comments can retain their original project/case names.

A source scan of the current dashboard and UI packages found `Applifier` in a test comment referring to the historical project case, not as a product label. SourcePrep is used by the dashboard and daemon UI title. No product rename was performed.

## Limits of this investigation

- No new pipeline run, rebuild, or live mutation was started.
- The daemon is stale, so this is not a clean verification of the repaired Phase145 code.
- The available preview server was already running; starting another on the same port failed because port 5276 was occupied. The existing server was not stopped.
- The exact browser-rendered DOM was not captured in this pass. The evidence above is from the backend and current source, not a new screenshot.
- The current worktree also contains unrelated Phase153/Phase154 and console/LLM changes. Those are outside this investigation and were preserved.

## Recommended next diagnostic step

When the queue and approval gates permit, load the current repaired backend and dashboard source, then capture the same project's `/pipeline/status` and DOM at the same instant. Assert:

1. `deep_enrichment.phase === 'paused'` and `current_stage === 'deepening'`.
2. The first three stage rows resolve to completed states with their real stats.
3. `pipeline-stage-row-deepening` has `data-stage-state="paused"` and the paused affordance.
4. The group does not render a generic failed/broken state merely because the group is paused.
5. A project switch cannot leave the old project's paused rows or errors in the new project's panel.

If the current backend and source disagree with the DOM, inspect hydration and reducer snapshots before changing the resolver. If the DOM matches the contract, investigate the running frontend instance/build and its actual API base URL before treating this as another backend state-machine failure.

## Related handoffs

- [Phase145 session recovery](2026-11-16-phase145-session-recovery.md)
- [Phase145 review and repair plan](2026-11-16-phase145-review-and-repair-plan.md)
- [Historical deep-enrichment stale-running finding](../Phase145_Pipeline-UI-Reliability/FINDING_dashboard-stale-deep-enrichment-after-completion.md)
