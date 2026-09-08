# Phase 150 Finding — Knowledge Status shows zeros with no idle recovery

**Status:** Root-caused, not fixed. Read-only research brief (R2); no code change made.
**Found:** 2026-09-04, traced from evidence pack §3.2 against current `main`.
**Severity:** Medium — confusing contradictory UI, not a data-loss bug. The
"Stats stale" badge is the intended signal, but the adjacent panel shows
healthy data with no corresponding stale marker, so a user sees one panel
saying "everything is fine" next to one saying "no project / 0 total / stale."
**Source:** `src/prep/dashboard/src/hooks/useProjectManager.ts`,
`packages/ui/src/components/dashboard/IndexStatusCard.tsx`,
`src/prep/dashboard/src/hooks/useDashboardPanels.tsx`.

---

## 1. Symptom (evidence §3.2)

Captured simultaneously, adjacent in the same viewport, on a real loaded
project (2,191 files):

| Graph Scope (`graph-structure`) | Knowledge Status (`status`) |
|---|---|
| `2190/2201 files traced` · **99.5%** | **No project loaded** |
| `2190 traced & embedded` · `0 stale` | `Stats stale` |
| | `0 Code · 0 Docs · 31.9k Graph · 0 Total` |

Knowledge Status is also internally inconsistent: it reports `31.9k Graph`
and `0 Total` in the same row group.

## 2. Root cause — different sources of truth + no idle recovery poll

The two panels read **different endpoints** through **different hooks** with
**different failure/recovery behaviour**:

| | Knowledge Status | Graph Scope |
|---|---|---|
| Hook | `useProjectManager` | `useTraceSystem` |
| Endpoint | `GET /projects/{id}/status` | `GET /projects/{id}/trace/coverage` + `/trace/status` |
| Idle poll | **none** | none (8s poll only while `traceStatus.building`) |
| Hydration | once on project switch, retry 2s/4s, then stop | once on project switch |
| Stale signal | `projectStatusStale` after 3 consecutive failures → "Stats stale" badge | none |

`useProjectManager` (`useProjectManager.ts:184-240`) fetches `/status` once on
project change with a two-attempt retry (2s, 4s). Its only periodic poll
(`useProjectManager.ts:250-291`) starts **only when the backend reports
`building`** and clears itself when the build completes (`clearInterval(poll)`
at line 268). **There is no low-frequency idle re-poll.** If both hydration
attempts fail — and the code comments explicitly anticipate this ("the daemon
may be busy with pipeline work and time out on the first attempt") —
`projectStatus` stays `null` and `projectStatusStale` is armed. Nothing
re-fetches it until the next scope event (`App.tsx:872-879`) or the next
build.

`useTraceSystem` fetches `/trace/coverage` and `/trace/status` once on project
change (`useTraceSystem.ts:335`, `:239`). These succeeded, so Graph Scope
rendered real coverage numbers.

### Why "No project loaded" + "0 Total" + "31.9k Graph"

`useDashboardPanels.tsx:859-910` builds the `IndexStatusCard` stats:

```tsx
stats={p.projectStatus ? {
  loaded: p.projectStatus.index.exists,
  index_dir: p.selectedProject?.path,
  total_documents: p.projectStatus.index.total_chunks,
  ...
} : {
  loaded: false,
  total_documents: 0,          // → "0 Total"
  // index_dir not set         // → "No project loaded" (IndexStatusCard.tsx:145)
}}
```

When `projectStatus` is `null`, the else branch zeroes everything. But the
Graph cell reads a **different** prop — `traceChunks={p.traceStatus.counts?.nodes ?? 0}`
(`useDashboardPanels.tsx:890`) — which comes from `useTraceSystem`, which
**did** hydrate. So one row shows `31.9k Graph` (trace hook, healthy) next to
`0 Total` (status hook, null). The "No project loaded" string is
`stats.index_dir || 'No project loaded'` (`IndexStatusCard.tsx:145`); the else
branch omits `index_dir`, so it falls through even though `selectedProject` is
non-null.

### Classification

**Different-source-of-truth bug** (primary): two adjacent panels read
different endpoints whose failure modes are independent, with no
cross-reference or shared "is this project loaded" gate.

**Stale-state bug** (secondary): `/status` has no idle recovery poll, so a
transient hydration failure leaves Knowledge Status permanently zeroed until
an external trigger (scope event / build) re-fetches it. The "Stats stale"
badge is the intended mitigation, but it does not clear itself — there is no
successful poll to call `markPollSuccess` (`useProjectManager.ts:129-137`).

**Initialisation artifact** (the `0 Total` / `31.9k Graph` row): the else
branch zeroes `total_documents` while a different prop supplies the Graph
count from a healthy hook. Correct-but-confusingly-labelled only in the sense
that the badge *exists*; the zeroed row is a bug because it mixes a zeroed
default with a live value from another hook.

## 3. Fix direction (for a future phase, not this brief)

1. Add a low-frequency idle re-poll for `/status` (e.g. every 30s when not
   building) that calls `markPollSuccess` on success, so the stale flag
   self-clears and the panel recovers without a scope event.
2. When `projectStatus` is null but `selectedProject` is non-null, render
   "Loading…" / "Status unavailable" rather than "No project loaded" + zeros.
   "No project loaded" should be reserved for the actual no-project state.
3. Do not mix a zeroed `total_documents` with a live `traceChunks` in the same
   row group — either gate the whole row on `projectStatus` being non-null, or
   source all four cells from the same hook.

## 4. Reproduction

Daemon up, real project loaded. Block or delay `/projects/{id}/status` (e.g.
hold the daemon busy with a pipeline run during project switch) so both
hydration retries time out. Knowledge Status renders "No project loaded ·
Stats stale · 0 Code · 0 Docs · 31.9k Graph · 0 Total"; Graph Scope renders
real coverage. The state persists indefinitely on an idle dashboard.


---

## Reviewer note — 2026-09-08: premise retracted, mechanism demoted

This finding was traced from evidence §3.2, which called the two panels
contradictory. **That framing was wrong** (Eric, 2026-09-08; confirmed at
`IndexStatusCard.tsx:224-246`). `Knowledge Status`'s Code/Docs count the
manually-included scope; `Graph Scope` counts pipeline coverage. With
nothing manually included, `0 Code · 0 Docs` is the correct value, and
it is not in tension with `99.5% traced`.

What survives of this document: the *mechanism* — `useProjectManager`
has no idle re-poll, so a failed hydration leaves `projectStatus` null
until a scope event or build. That may still be worth hardening, and the
`"No project loaded"` string at `IndexStatusCard.tsx:145` is a fallback
that should never render for a loaded project. But the severity drops
from "confusing contradictory UI" to "optional robustness + a stray
fallback string", and the item is **deferred** in `TODO.md`. The
user-facing fix for what was observed is **labeling** — names and
captions that state which denominator each panel uses — which D1 owns.
