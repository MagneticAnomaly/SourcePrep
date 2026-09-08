# Handoff: Reverse Engineering / Deep Codebase Archeology Pipeline

**Date:** 2026-09-08
**Author:** GLM-5.2 High session (continuation from compacted thread)
**For:** Next AI picking up the archeology pipeline work
**Source plan:** `.handoff/PLAN-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md`
**Task breakdown:** `.handoff/TASKS-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md`

---

## 0. TL;DR — read this first

The previous session implemented the **Sonnet-tier** slices of the
archeology plan plus the freeze-badge UI, then **accidentally reverted
the backend wiring** while cleaning up an over-aggressive `ruff --fix`
run. The backend changes (profile, keep-set, BuildType, cancel, status
endpoint) are currently **gone from the working tree**; the UI, the
archeology module skeleton, the provenance mapping, and the tests are
still present. Several tests now **fail** because they assert the
reverted backend code.

**Nothing has been committed. Nothing has been pushed.** The working
tree is dirty with both intended archeology changes and unrelated
pre-existing modifications that must not be swept into the commit.

The single most important next step is §3 below: re-apply the five
reverted backend files, then re-run the focused suite, then commit.

---

## 1. What the plan is

A separately-triggered "Deep Codebase Archeology" build path that sits
**alongside** the closed 15-stage pipeline (it is NOT stage 16). Given
a project in `pipeline_mode: "reverse_engineer"`, it:

1. Runs **structural Louvain clustering** (`build_clusters_structural`,
   seed=42, pure edge-weight, no LLM tags) to produce the unit-of-work.
2. For each cluster, calls a **frontier model** (`frontier_archeology`
   slot) to synthesize a subsystem blueprint: state machine, wire
   protocol, workaround rationales, claims.
3. Runs a **reflexion verifier** that re-derives the model's claims
   from source and scores convergence/divergence/absence.
4. Writes four durable artifacts that survive enrichment/finalize
   resets:
   - `trace_subsystem_blueprints.jsonl`
   - `trace_protocols.jsonl`
   - `reflexion_audit.json`
   - `trace_archeology_manifest.json`
5. Exposes results through MCP at multiple levels of detail, and
   through a dashboard freeze badge + (future) subsystem-blueprints
   panel + (future) preflight modal.

The full plan (576 lines) and its addenda (A–H) are the source of
truth for every architectural constraint. Read the plan before
editing.

---

## 2. Architectural constraints (from the plan addenda)

These are non-negotiable. The previous session's code follows them;
any re-implementation must too.

- **A3** — Do NOT extend the 15-stage `StageId` enum. Archeology is a
  separate build path with its own `BuildType.ARCHEOLOGY` slot.
- **A4** — `pipeline_mode` is project-level. In `reverse_engineer` mode,
  unscoped files default to the `reverse_engineer` profile (not `code`).
  Explicit scopes still override the project-level default.
- **A5 / C5** — Structural clustering is the unit of work.
  `build_clusters_structural()` is the canonical entry point.
  `build_clusters_leiden()` depends on enriched tags and must NOT be
  the input.
- **A7 / D5** — `max_cluster_abs` may be raised only when the assigned
  endpoint's context window permits. Default resolution is `0.8`.
- **B3 / C4** — The four archeology outputs survive BOTH `enrichment`
  and `finalize` reset scopes. They live in `ARCHEOLOGY_OUTPUTS` and
  are unioned into `build_keep_set()` for every scope.
- **B4** — Status is **file-derived**, never in-memory. The status
  endpoint reads the four files directly so a daemon restart loses
  nothing.
- **B5** — `inferred_edges` stays ON in the `reverse_engineer` matrix
  (reversal of an earlier draft).
- **B7** — Use `pipeline_mode` everywhere; never overload the
  existing `mode` key.
- **C2** — The archeology status block is a **top-level** key on the
  `/pipeline/status` response (not under `stages`).
- **C3** — Staleness: the archeology manifest records
  `trace_files_hash` (a sha256 of the trace manifest's `file_hashes`
  dict, sorted keys). The status endpoint recomputes it each poll; any
  changed/added/removed file marks the snapshot stale. Staleness
  never auto-repairs — re-run is explicit.
- **E3 / C5** — Cluster identity is exactly `Cluster.cluster_id`.
  Never derive a second id from the name. Blueprint jsonl, checkpoint,
  status payload, and panel all key by `cluster_id` verbatim.
- **E2 / B2 / D1** — Archeology tasks `archeology.subsystem` and
  `archeology.protocol` resolve to the `frontier_archeology` slot via
  `TASK_TO_SLOT`. Do not hardcode vendor model names or prices in any
  product surface; resolve through the stage → slot → LLM config →
  endpoint/provider chain.
- **Do not** create a new panel category; `subsystem-blueprints`
  belongs under the existing `context` category.
- **Extend** the existing module-synthesis JSON contract (add
  `state_machine`, `protocols`, `workarounds`, `claims` keys); do not
  replace it.
- **Add** archeology search attachments at the MCP retrieval layer
  (after retrieval), not by changing `core/index.py` search signatures.

---

## 3. Current working-tree state (as of this handoff)

### 3.1 What is PRESENT and intended for commit

#### New files (untracked)

- `src/prep/core/archeology/__init__.py` — module constants:
  `BLUEPRINTS_FILE`, `PROTOCOLS_FILE`, `REFLEXION_FILE`,
  `MANIFEST_FILE`, `DEFAULT_RESOLUTION = 0.8`,
  `TASK_SUBSYSTEM = "archeology.subsystem"`,
  `TASK_PROTOCOL = "archeology.protocol"`. Plus a long docstring
  encoding the addenda.
- `src/prep/core/archeology/clustering.py` — the archeology
  clustering wrapper. Exports `compute_trace_files_hash`,
  `load_file_paths`, `load_edges`, `cluster_for_archeology`,
  `cluster_map`. All use `list[...]` / `dict[...]` / `X | None`
  modern typing (Ruff-clean).
- `packages/ui/src/components/archeology/ArcheologyFreezeBadge.tsx` —
  the header badge. Shows Frozen / Stale / Building states; dropdown
  with View Blueprints, Copy MCP Snippet, Re-Run. `onRerun` is
  intentionally `undefined` (preflight modal not built).
- `packages/ui/src/components/archeology/index.ts` — barrel.
- `tests/test_archeology_clustering.py` — pins the clustering
  contract: output constants match `ARCHEOLOGY_OUTPUTS`,
  `load_file_paths`/`load_edges` round-trips, `cluster_id` uniqueness,
  `compute_trace_files_hash` determinism + sensitivity.
- `tests/test_archeology_provenance.py` — pins the provenance
  registry wiring (`_STAGE_MANIFEST_FILE["archeology"]`,
  `_STAGE_TO_REBUILD_SCOPE["archeology"] is None`) and a
  `compute_stage_provenance("archeology")` smoke test.
- `.handoff/TASKS-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md` — the
  19-task breakdown with model/effort assignments.

#### Modified files (tracked, in diff)

- `src/prep/services/pipeline_provenance.py` — adds
  `"archeology": "trace_archeology_manifest.json"` to
  `_STAGE_MANIFEST_FILE` and `"archeology": None` to
  `_STAGE_TO_REBUILD_SCOPE`. **5 lines, clean.**
- `packages/ui/src/index.ts` — re-exports `ArcheologyStatus`,
  `ArcheologyClusterStatus` types and `ArcheologyFreezeBadge` +
  props. **6 lines.**
- `packages/ui/src/types.ts` — adds `ArcheologyClusterStatus` and
  `ArcheologyStatus` interfaces and an optional `archeology?` field on
  `PipelineStatus`. **35 lines.**
- `src/prep/dashboard/src/App.tsx` — imports
  `ArcheologyFreezeBadge`, reads `archeologyStatus` from enrichment
  state, renders the badge in the dashboard header with
  `onViewBlueprints` (guarded by panel existence),
  `onCopyMcpSnippet` (generic MCP commands, no vendor names), and
  `onRerun={undefined}`. **24 lines.**
- `src/prep/dashboard/src/hooks/useEnrichment.ts` — dispatches
  `ARCHEOLOGY_STATUS` when `ps.archeology` is present. **5 lines.**
- `src/prep/dashboard/src/state/enrichmentReducer.ts` — adds
  `archeologyStatus?: ArcheologyStatus` to state, the
  `ARCHEOLOGY_STATUS` action, and the reducer case. **10 lines.**
- `tests/test_pipeline_profiles.py` — adds
  `test_reverse_engineer_matrix`,
  `test_pipeline_mode_reverse_engineer_overrides_layer3_default`,
  `test_pipeline_mode_reverse_engineer_scope_still_wins`,
  `test_no_pipeline_mode_defaults_to_code`. **62 lines.** (Also a
  stray blank-line removal at line 30 and an EOF newline — see §6.)
- `tests/test_scoped_full_reset.py` — seeds the four archeology files
  in `_seed_full_project` and asserts they survive both
  `finalize` and `enrichment` full resets. **19 lines.**

### 3.2 What was REVERTED and must be re-applied

These five files were implemented during the session, then **I**
reverted them with `git checkout` to undo `ruff --fix` pollution, and
never re-applied. They are currently at HEAD (no archeology code).

1. **`src/prep/core/pipeline_profiles.py`** — needs:
   - `"reverse_engineer"` entry in `PIPELINE_PROFILES` with matrix:
     `inferred_edges`, `catalogue`, `enrichment`, `group_reasoning`,
     `clustering`, `atlas`, `concepts` = ON; `deepening`, `audit`,
     `antibodies`, `rules` = OFF.
   - Mode-aware layer-3 default: when `pipeline_mode ==
     "reverse_engineer"`, unscoped files get `reverse_engineer`
     instead of `code`. Explicit scopes still win.

2. **`src/prep/services/pipeline/stages.py`** — needs:
   - `ARCHEOLOGY_OUTPUTS` constant (a set/frozenset of the four
     filenames) matching `core/archeology/__init__.py`.
   - The four files unioned into `build_keep_set()` for BOTH
     `enrichment` and `finalize` reset scopes.

3. **`src/prep/services/build_orchestrator.py`** — needs:
   - `ARCHEOLOGY = "archeology"` added to the `BuildType` enum.

4. **`src/prep/services/pipeline/orchestrator.py`** — needs:
   - `cancel_archeology(project_id)` method that calls
     `self._orchestrator.cancel(project_id, BuildType.ARCHEOLOGY)`.

5. **`src/prep/api/routers/pipeline.py`** — needs:
   - The top-level `archeology` status block in the
     `/projects/{project_id}/pipeline/status` response. Reads the
     four files, returns `enabled`, `snapshot_complete`,
     `cluster_count`, `clusters` (per-cluster `cluster_id`, `name`,
     `state`, `tokens_in`, `tokens_out`, `transitions_found`,
     `workarounds_found`), `protocol_count`, `reflexion`,
     `manifest`, `stale`. Uses
     `compute_trace_files_hash` for staleness.
   - The `archeology` branch in the cancel endpoint calling
     `pipeline_orchestrator.cancel_archeology(project_id)`.

The previous session's full text for these blocks is preserved in
the compacted conversation summary at
`/Users/ericbintner/.local/share/devin/cli/summaries/history_5b897084b0c24b3b.md`
(see §6 "Completed implementation"). Re-apply by hand — do NOT
re-run `ruff --fix` on the surrounding files; it modernizes
pre-existing annotations and pollutes the diff.

### 3.3 What was NEVER implemented (future work)

These plan tasks remain entirely unimplemented:

- **T1.2** — `frontier_archeology` slot registration (the 4
  touch-points: slot enum, `TASK_TO_SLOT` mapping for
  `archeology.subsystem`/`archeology.protocol`, LLM config, endpoint
  resolution).
- **T2.1** — Archeology prompt templates.
- **T2.2** — Subsystem worker (frontier call per cluster).
- **T2.3** — Protocol worker.
- **T3.1** — Reflexion verifier.
- **T3.2** — Atlas / master blueprint + manifest writer (the
  `trace_archeology_manifest.json` writer that records
  `trace_files_hash`, `finished`, provider/model/endpoint, tokens,
  consent).
- **T3.3** — MCP multi-tier LOD retrieval attachments +
  `/prep-archeology` prompt.
- **T4.1** — Preflight modal (cost estimate, consent, trigger).
- **T4.2** — Three-wave pipeline view.
- **T4.3** — Subsystem blueprints panel (the badge checks for its
  existence via `allPanelDefs.some(p => p.id === 'subsystem-blueprints')`
  and disables View if absent).
- **T5.3** — Consent / licence gating.
- **T5.4** — Full archeology test suite (only the wiring tests exist).
- **T5.5** — Real-repository benchmarks.

The archeology build path itself (the thing that actually produces
the four output files) does not exist yet. The current code is the
**plumbing**: profile, keep-set, cancellation, status, provenance,
clustering helper, and the UI badge. The status endpoint will
happily report `enabled: false` until a manifest appears on disk.

---

## 4. Test state

### 4.1 Currently failing (because of the reverts)

Run with `.venv/bin/python -m pytest` (Python **3.11+** required;
3.9 fails on `X | None` annotations):

- `tests/test_pipeline_profiles.py::test_reverse_engineer_matrix`
  — `assert 'reverse_engineer' in PIPELINE_PROFILES` fails because
  `pipeline_profiles.py` was reverted.
- `tests/test_scoped_full_reset.py` — the archeology-survival
  assertions will fail because `ARCHEOLOGY_OUTPUTS` is absent from
  `stages.py`.
- `tests/test_archeology_clustering.py::test_output_constants_match_keep_set`
  — imports `ARCHEOLOGY_OUTPUTS` from `stages.py`; will `ImportError`
  because it was reverted.

### 4.2 Currently passing

- `tests/test_archeology_provenance.py` — passes (provenance file
  was NOT reverted).
- All pre-existing `test_pipeline_profiles.py` tests upstream of
  the new ones (29 passed before the first failure).

### 4.3 Expected after re-applying the backend

The previous session saw the focused suite at **66 passed** before
the revert. Re-applying the five files should restore that. The
broader affected suite was at **38 passed**.

### 4.4 Lint

- New archeology files (`src/prep/core/archeology/`): Ruff-clean
  after `--fix` (12 auto-fixed, 0 remaining).
- Broad repository: ~23 pre-existing Ruff violations remain
  elsewhere. **Do not** run `ruff --fix` broadly — it rewrites
  pre-existing style across whole files and pollutes the diff.
  Lint only the new files if needed.

---

## 5. Scope hygiene — DO NOT commit these

The working tree has unrelated modifications that predate this
session. They must NOT be staged into the archeology commit:

- `docs/Phase151_Halbert-Feedback/DESIGN.md` (1-line tweak)
- `packages/ui/src/components/site/index.ts` (1-line addition)
- Untracked `.agents/skills/`, `.codex/`, and the other
  `.handoff/HANDOFF-*.md` / `HALBERT-*.md` files (unrelated
  sessions).

Stage explicitly with `git add <path>` for each intended file; do
not use `git add -A` or `git add .`.

### Intended staging list

```
src/prep/core/archeology/__init__.py
src/prep/core/archeology/clustering.py
src/prep/core/pipeline_profiles.py            # after re-apply
src/prep/services/build_orchestrator.py       # after re-apply
src/prep/services/pipeline/orchestrator.py    # after re-apply
src/prep/services/pipeline/stages.py          # after re-apply
src/prep/services/pipeline_provenance.py
src/prep/api/routers/pipeline.py              # after re-apply
packages/ui/src/components/archeology/ArcheologyFreezeBadge.tsx
packages/ui/src/components/archeology/index.ts
packages/ui/src/index.ts
packages/ui/src/types.ts
src/prep/dashboard/src/App.tsx
src/prep/dashboard/src/hooks/useEnrichment.ts
src/prep/dashboard/src/state/enrichmentReducer.ts
tests/test_archeology_clustering.py
tests/test_archeology_provenance.py
tests/test_pipeline_profiles.py
tests/test_scoped_full_reset.py
.handoff/TASKS-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md
.handoff/HANDOFF-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md   # this file
```

---

## 6. Known small diff noise to be aware of (not necessarily fix)

- `tests/test_pipeline_profiles.py` line 30: a blank line was
  removed between the `scope_store` import and the matrix comment.
  Harmless but not intentional — feel free to restore it.
- `tests/test_pipeline_profiles.py` EOF: a trailing newline was
  added (the file previously had none). Keep it; it's an improvement.
- `src/prep/core/archeology/clustering.py` uses modern typing
  (`list[str]`, `dict[str, Any]`, `X | None`) throughout. This is
  consistent with the repo's Python 3.11+ requirement and is
  Ruff-clean. Do not "fix" it back to `typing.List`.

---

## 7. Dashboard typecheck caveats (pre-existing)

The dashboard app (`src/prep/dashboard/`) has **pre-existing** issues
unrelated to the archeology work:

- `tsconfig.json` line 18: `baseUrl` is deprecated in TypeScript 7.0
  (severity: error). Affects the whole dashboard workspace. Fix by
  adding `"ignoreDeprecations": "6.0"` to `compilerOptions` or
  migrating away from `baseUrl`. Do NOT touch as part of the
  archeology commit.
- Nullability errors in `useEnrichment.ts`:
`Type 'string | null | undefined' is not assignable to type 'string | undefined'`
on `fastCurrentStage`, `deepCurrentStage`, and related fields. These
existed before the archeology work (verified via stash comparison in
the previous session). The dashboard has no standalone `typecheck`
script — only `dev`, `build`, `preview`. The `@prep/ui` package
typecheck **passes**. Do not attempt to fix these pre-existing
errors as part of the archeology commit.

---

## 8. Exact next steps for the next AI

1. **Re-apply the five reverted backend files** (§3.2). Use the
   compacted summary
   (`/Users/ericbintner/.local/share/devin/cli/summaries/history_5b897084b0c24b3b.md`,
   §6 "Completed implementation") as the source of the exact code.
   Do NOT run `ruff --fix` on these files.
2. **Run the focused suite:**
   `.venv/bin/python -m pytest tests/test_pipeline_profiles.py tests/test_scoped_full_reset.py tests/test_archeology_clustering.py tests/test_archeology_provenance.py -q`
   Expect 66 passed.
3. **Run a broader sanity suite** covering disabled-stages and
   provenance tests. Expect 38 passed.
4. **Lint only the new files:**
   `ruff check src/prep/core/archeology/` — expect clean.
5. **Verify the dashboard UI package typechecks:**
   `pnpm --filter @prep/ui typecheck` (or equivalent) — expect pass.
6. **Stage explicitly** per §5. Do NOT `git add -A`.
7. **Commit** with a clean message. Per the user's global rules:
   - NO `Co-Authored-By` trailer.
   - NO "Generated with Devin" or similar attribution.
   - Subject + descriptive body only.
8. **Push** only if the user asks.
9. **Confirm** the commit hash and push result with a command — do
   not claim success without verification.

---

## 9. Task-tier assignments (from TASKS-*.md, for reference)

| Task | Tier | Effort | Status |
|------|------|--------|--------|
| T1.1 pipeline_mode + profile | fable | max | **REVERTED — re-apply** |
| T1.2 frontier slot | opus | xhigh | Not started |
| T1.3 structural clustering | sonnet | high | **Done** (`core/archeology/clustering.py`) |
| T2.1 archeology prompts | opus | max | Not started |
| T2.2 subsystem worker | fable | ultracode | Not started |
| T2.3 protocol worker | opus | xhigh | Not started |
| T3.1 reflexion verifier | fable | ultracode | Not started |
| T3.2 atlas/manifest | opus | max | Not started (writer missing) |
| T3.3 MCP LOD | opus | max | Not started |
| T3.4 keep-set/reset scope | sonnet | high | **REVERTED — re-apply** |
| T4.1 preflight modal | opus | max | Not started |
| T4.2 three-wave view | opus | max | Not started |
| T4.3 blueprints panel | fable | ultracode | Not started |
| T4.4 freeze badge | sonnet | high | **Done** (UI only; re-run action stub) |
| T5.1 cancel endpoint | sonnet | med | **REVERTED — re-apply** |
| T5.2 status endpoint | sonnet | high | **REVERTED — re-apply** |
| T5.3 consent/provenance | opus | xhigh | Provenance mapping done; consent not started |
| T5.4 tests | opus | xhigh | Wiring tests done; full suite not started |
| T5.5 benchmarks | fable | max | Not started |

The three hardest tasks (per the previous session's analysis):
**T2.2** (subsystem worker), **T3.1** (reflexion verifier), **T4.3**
(blueprints panel).

---

## 10. Key file locations for navigation

- Plan: `.handoff/PLAN-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md`
- Tasks: `.handoff/TASKS-REVERSE-ENGINEERING-PIPELINE-2026-09-08.md`
- Archeology module: `src/prep/core/archeology/`
- Existing clustering: `src/prep/core/cluster.py`
  (`build_clusters_structural`, `Cluster.cluster_id`)
- Profile matrix: `src/prep/core/pipeline_profiles.py`
  (`PIPELINE_PROFILES`, `profile_allows_stage`, `ProfileGate`)
- Reset keep-set: `src/prep/services/pipeline/stages.py`
  (`build_keep_set`, `StageId`)
- Build slots: `src/prep/services/build_orchestrator.py` (`BuildType`)
- Pipeline cancel: `src/prep/services/pipeline/orchestrator.py`
- Status/cancel endpoints: `src/prep/api/routers/pipeline.py`
- Provenance: `src/prep/services/pipeline_provenance.py`
- Dashboard: `src/prep/dashboard/src/App.tsx`,
  `src/prep/dashboard/src/hooks/useEnrichment.ts`,
  `src/prep/dashboard/src/state/enrichmentReducer.ts`
- UI package: `packages/ui/src/` (types, components, barrel)
- Compacted session summary:
  `/Users/ericbintner/.local/share/devin/cli/summaries/history_5b897084b0c24b3b.md`
