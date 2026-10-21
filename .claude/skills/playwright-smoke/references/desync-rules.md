# Desync Canonicalisation Rules

Both API state and DOM state are normalised before diffing. The DOM side
folds into a four-state canon (`pending`, `running`, `complete`,
`failed`); the API side adds `paused` for a paused group's current stage.
The harness only flags disagreements that survive canonicalisation, and
only scores the ones that persist (see "Scoring").

## DOM → canon

Source: `DOM_STATE_TO_CANON` in `tools/phase145_uat/constants.py`
(re-imported by `tools/playwright_smoke.py` and the invariants).

| `data-stage-state` | Canon |
|---|---|
| `running` | `running` |
| `rerunning` | `running` |
| `rebuilding` | `running` |
| `queued` | `pending` |
| `waiting` | `pending` |
| `idle` | `pending` |
| `not_built` | `pending` |
| `disabled` | `pending` |
| `paused` | `pending` |
| `complete` | `complete` |
| `stale` | `complete` |
| `warning` | `complete` |
| `error` | `failed` |
| (empty / unknown) | `pending` (defensive) |

Rationale: `paused` and `disabled` are intentional non-running states from
the user's perspective, so we treat them as "not actively progressing"
which is closest to `pending`. `stale`/`warning` mean a stage has output
but it may be out of date — still `complete` at the state-machine level.
`rebuilding` is the running variant under a rebuild barrier
(`resolveStageState`, `stageResolver.ts`). The paused rule below compares
the raw `paused` state, since canon folds it into `pending`.

## API → verdict

The harness does **not** read per-stage status directly. It computes a
verdict from the group phase + the group's `current_stage`, and only when
the phase is `running` or `paused` (`_VERDICT_ELIGIBLE_PHASES`: their
`current_stage` is stable; `pausing`/`cancelling`/`recovering` are not):

1. This stage is `current_stage` → `running` (with optional progress %),
   or `paused` when the group is `paused` (H2: REFERENCE §7.2 paints the
   paused stage's row `paused` whatever its resolved state).
2. This stage is **earlier** in `STAGE_ORDER` than `current_stage` →
   `complete` (already done in this run).
3. This stage is **later** than `current_stage` → `pending` (this run
   hasn't reached it).
4. Anything else → **no verdict** (None). The harness refuses to compare
   against ambiguous API state — this is by design and avoids the
   "panel may legitimately show last-known state between runs" false
   positives that plagued earlier versions.

Source: `api_stage_verdict()` in `tools/playwright_smoke.py`.

## Disagreement kinds

Source: `_stage_disagreement()` in `tools/playwright_smoke.py`.

| Kind | Trigger |
|---|---|
| `api_running_dom_not_running` | API verdict = `running`, DOM canon ≠ `running` (a `paused` row after Resume counts) |
| `api_paused_dom_not_paused` | API verdict = `paused`, DOM state ≠ `paused` (a spinner, or any other state, on the paused stage) |
| `api_complete_dom_still_running` | API verdict = `complete`, DOM canon ∈ {`running`, `failed`} |
| `progress_gap` | Both running, but `abs(api_pct - dom_pct) > 5` |
| `dom_claims_running_while_api_idle` | No group is running, but DOM canon = `running` for some stage |

## Scoring (H1, SCORECARD_uat_m1_2026-10-18)

A disagreement is sampled once per 2 s status poll. It scores — a
`desync` event, `desync_count`, iteration FAIL — only when the same stage
disagrees on **2 consecutive polls** (`INVARIANT_PERSISTENCE_TICKS`, the
gate the §8 invariants use), whatever the kind: the streak is the
stage's, so a stage that alternates kinds every poll (DOM idle, then a
progress gap) still scores (P1 review; it used to restart the streak on
every kind change and never score). The first poll of a streak takes the
`desync_seen_<stage>_<kind>` screenshot; the scoring poll takes
`desync_<stage>_<kind>`.

A streak that ends after one poll (the stage agrees again) is logged as a
non-failing `desync_transient` event (with `ticks` and the first
screenshot's name) and counted in `summary.json`
`desync_transient_count`. That absorbs sampling skew at stage handoffs:
the DOM and the API sample land up to a poll apart, so a row can lag a
handoff the API already reports (D2–D4, each on its own stage). A
disagreement that outlasts one poll is beyond it and still fails.

Since P2 (`f53ce0ee`, `56e0bc5d`, 2026-10-18) the status cache never
serves or joins a body from before a run's last transition (its
`status_version`), except through its 2 s timeout fallback, and the
dashboard drops a status body or SSE event older than the run it holds.
So the post-completion flicker (D1/D5: the completion refresh served a
pre-completion cached body) and an API sample from the cache older than
a transition are no longer expected mechanisms. On a post-P2 daemon,
triage a post-completion flicker transient (`api_complete_dom_still_running`
or `group_completed_but_stage_dom_running` right after a group completes)
as a possible P2 recurrence, not as the known flicker.

Once scored, a stage's streak is not re-emitted while it persists; a new
kind that itself holds for 2 polls is a new desync. When the stage
agrees again its dedup signature clears, so a recurrence scores again.

Streak boundaries:
- A poll where the stage's row is not rendered (collapsed group, empty
  DOM) neither continues nor ends a streak.
- A scheduled refresh (Op-3), pause or resume (Op-5) ends every desync
  and anomaly streak (a pause twice: when its POST is sent and when it
  returns, since it runs in the background while polling goes on): the expected state changes across it, so a lag just
  before it and one just after it are logged as two transients, not
  scored as one 2-poll desync. (Found live: a one-poll unpainted pause
  and a stale `paused` API sample after Resume chained into a scored
  `api_paused_dom_not_paused`.)
- When the run settles with a streak still at one poll, the watch polls
  once more so the streak can score or clear; any streak still below the
  threshold when the watch returns (settle, timeout, no activity) is
  logged as a transient rather than dropped.

Each desync / transient payload carries the stage's context from the
same poll (H5): `group`, `group_phase`, `group_finished_at`,
`journal_run_id`, `stage_result` (the group's `stage_results` entry).

## Op-5 pause errors (failing)

| Detail | Trigger |
|---|---|
| `pause_settled_rebuild_not_parked` | The scheduled pause settled `fast_sync` or `deep_enrichment` (the pause route's `paused: false`, or, from an older daemon, the next poll) with no group parked PAUSED while a `reason=rebuild`, `scope=all` barrier is up: a REFERENCE §6.1 violation (the exact P1 regression), so the iteration FAILs instead of reading as a missed pause sample. A finalize settle, or one outside a Rebuild All, chains nothing by design and is only the `scheduled_pause_settled` note |

## Anomalies (non-failing)

Anomalies never fail an iteration; they score through the same 2-poll
gate (`anomaly`, `anomaly_count`) and log one-poll hits as
`anomaly_transient` (`anomaly_transient_count`).

| Subtype | Trigger |
|---|---|
| `group_completed_but_stage_dom_running` | Group phase is terminal (completed/failed/cancelled) and a row in it renders running |
| `api_complete_disk_missing_manifest` | A running/paused group reports a stage completed/skipped but its manifest is missing on disk (not gated: disk, not DOM) |
| `rebuild_barrier_after_failed_run` | Barrier `reason=rebuild`, no group running, paused or in between, and a group `failed` or `cancelled`: STAGE_FAILED leaves the reset barrier up by design (REFERENCE §6.2, Thread B / M3, FINDING_reset-barrier-stuck-on-failed-finalize), and a barrier an earlier iteration's failed run left scores here on later ops too. Known product behavior, not a pause regression. Checked before the row |
| `rebuild_barrier_without_active_run` | Barrier `reason=rebuild` and no group running, paused or in between, none failed or cancelled (every phase idle or completed): the orphan a Pause that settled a Rebuild All between groups without parking the next one leaves (P1 review). On Op-5 that settle is also the error `pause_settled_rebuild_not_parked` below. Checked before the row |
| `rebuild_barrier_but_rebuilding_row_absent` | Barrier `reason=rebuild`, a group active or paused, but no `[data-testid="rebuilding-row"]` |
| `barrier_banner_shown_while_group_running` | Any other barrier reason, a group phase is `running`, and `[data-testid="pipeline-barrier-indicator"]` shows |
| `barrier_active_but_indicator_absent` | Any other barrier reason, no group active, and the banner is absent |

The barrier checks (H3) follow the panel's design: under a rebuild
barrier the RebuildingRow replaces the banner; under any other barrier
the banner hides while a group runs. Known edge: the panel hides the
banner on its per-stage running flags, and `structural` has none, so a
non-rebuild barrier while fast_sync is at structural shows the banner and
logs `barrier_banner_shown_while_group_running`; Op-1..Op-5 run no
non-rebuild barrier. Nothing is expected until the
barrier has been seen for `BARRIER_UI_GRACE_SECONDS` (15 s): the
dashboard learns the barrier from its 10 s `/pipeline/health` poll. A
scheduled refresh restarts that window.

## Invariants (§8)

The I1–I16 invariants use the same gate, with one difference: their
evidence lists failing rows or groups, and a streak continues across a
changed signature when the failing rows/groups overlap (H4), so a lag
that rolls across rows still scores. Identity is the stage (I2, I14, I15,
I16), or the group and its phase (I1, I13; I3 adds the downstream stage),
plus I13's mode (indicator missing vs duplicated): a phase change or a
different failure mode starts a new streak. A streak emits once when it
reaches 2 polls; later in the same streak it emits again only for a new
signature that has itself held for 2 polls, so a value that changes
every poll does not emit every poll. An unrelated failure ends the
streak, and a later recurrence is a new incident. Each invariant's per-poll
`evaluated` / `vacuous` / `transient` / `emitted` counts land in
`summary.json` `invariant_counters`; a one-poll failure is an
`invariant_transient` event.
