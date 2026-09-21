# Phase 152 — Implementation Plan

Scope: [`README.md`](README.md) (simplified spec). Sequenced so every task
lands green on its own. ~5 tasks, no schema changes, no new endpoints.

## Verified baselines (state deltas, not absolutes)

| Gate | Command | Baseline |
|---|---|---|
| packages/ui tests | `cd packages/ui && npx vitest run` | 23 files, 311 tests, 0 failures |
| packages/ui types | `cd packages/ui && npx tsc --noEmit -p tsconfig.json` | clean |
| dashboard types | `cd src/prep/dashboard && npx tsc --noEmit -p tsconfig.json` | 6 known TS2322 errors in `useEnrichment.ts` (110, 111, 285, 286, 657, 658) — do not fix, do not add |
| Python lint | `ruff check src/` | clean expected |
| Python types | `mypy src/` | repo standard |

## Corrections applied (scrutiny rounds 1–2)

1. `prune_orphans()` at `server.py:896` deletes moved projects on boot —
   removing the call is Task 1, not optional.
2. `_resolve_project` doesn't read pointers — the CLI reads the pointer at
   the new path itself.
3. `_activate_project` fires `run_fast_sync` — never use it as a watcher
   bounce.
4. `start_project_watch(project_id)` must be called **with explicit args**
   — its signature defaults are `Query(...)` objects, not ints
   (`watch.py:73-77`). Bare call → `Query` instance into
   `AutoRebuildWatcher(debounce_ms=…)`.
5. In-flight guard = `_srv()._is_project_building(id)` +
   `_srv()._is_project_trace_building(id)` (`server.py:453-456`) +
   `pipeline_orchestrator.has_active_run(id)` (`orchestrator.py:1536`,
   covers paused runs the thread check misses).
6. `ProjectListItem` is `Pick<Project>` — `path_exists` goes on `Project`
   in `packages/ui/src/types.ts`, not on the Pick.
7. `_drop_stale_pointer` must unlink **only** `.sourceprep/project.json`,
   never the `.sourceprep` dir — for embedded projects that dir is the
   index.
8. `require_project_writable` 403s on locked/inactive — relink uses
   `_require_project` (repair op, always allowed); the watcher bounce
   swallows `start_project_watch`'s own writable check via try/except.

---

## Task 1 — Registry: `set_path` + serialization + startup fix

**Files:** `src/prep/core/project_registry.py`,
`src/prep/services/project_helpers.py`, `src/prep/server.py`

1. New exceptions next to `ProjectAlreadyExists` (`:16-25`):
   `ProjectPointerMismatch(ProjectRegistryError)` — carries `foreign_id`;
   `ProjectUnverified(ProjectRegistryError)` — carries `path`.
2. `get_project_by_path(path) -> Optional[Project]` — resolve to absolute,
   `SELECT … WHERE path = ?`, reuse `_row_to_project`.
3. `set_path(project_id, new_path, *, confirm=False, touch=True)` per
   README §3:
   - resolve both paths; `new.is_dir()` required; `new == old` → no-op
     return.
   - `get_project_by_path` collision → `ProjectAlreadyExists`.
   - `read_project_pointer(new)`: foreign id → `ProjectPointerMismatch`;
     matching id → verified; none → `ProjectUnverified` unless `confirm`.
   - `UPDATE projects SET path = ?, updated_at = ? WHERE id = ?`
     (`updated_at` respects `touch`, like `update_project`).
   - `_remap_config_paths(proj, old, new)` via `mutate_config`: for each
     `included_paths` entry where `Path(p).is_absolute()` and the resolved
     path is under `old`, rewrite the prefix to `new`. Leave everything
     else untouched.
   - `_drop_stale_pointer(old, proj.id)`: if `old` still exists and
     `read_project_pointer(old)["id"] == proj.id` → unlink **only** the
     `project.json` file (see correction 7).
   - `ensure_prep_pointer(updated)`; return updated.
4. `project_to_dict` (`project_helpers.py:74`): add
   `"path_exists": Path(proj.path).is_dir()`.
5. `server.py:893-901`: delete the `prune_orphans()` call and its log
   block. Keep `validate_and_heal_pointers` (its `stale` report is now the
   only consumer-visible signal until the UI lands).

**Tests — new `tests/test_project_relink.py`**
(follows `test_project_update_auto_config_merge.py` conventions):
`set_path` happy path · missing dir → error · collision →
`ProjectAlreadyExists` · pointer match → verified · foreign pointer →
`ProjectPointerMismatch` · no pointer → `ProjectUnverified`, then
`confirm=True` succeeds · no-op same path · stale old pointer removed ·
absolute `included_paths` remapped, relative untouched · `touch=False`
preserves `updated_at` · startup leaves missing-path rows (call
`validate_and_heal_pointers`-equivalent path, assert row survives).

---

## Task 2 — API: `path`/`confirm` on `PUT /projects/{id}`

**Files:** `src/prep/api/routers/projects/models.py`,
`src/prep/api/routers/projects/crud.py`

1. `UpdateProjectRequest`: `path: Optional[str] = None`,
   `confirm: bool = False`.
2. In `update_project` (`crud.py:298`), after `old_proj` is loaded and
   **before** the config merge:
   ```python
   relinked = None
   if req.path is not None:
       if _is_project_building(project_id) or _is_project_trace_building(project_id) \
               or pipeline_orchestrator.has_active_run(project_id):
           raise ApiException(409, "BUILD_IN_PROGRESS", ...)
       was_watching = project_id in _srv()._project_watchers
       try:
           updated = reg.set_path(project_id, req.path, confirm=req.confirm, touch=req.touch)
       except ProjectPointerMismatch as e:
           raise ApiException(409, "POINTER_MISMATCH", names foreign project via get_project_by_path... )
       except ProjectUnverified:
           raise ApiException(409, "UNVERIFIED", hint="Resubmit with confirm=true to relink anyway.")
       except ProjectAlreadyExists:
           raise ApiException(409, "PATH_IN_USE", names owner via get_project_by_path)
       except ProjectRegistryError as e:  # missing dir
           raise ApiException(400, "VALIDATION_ERROR", str(e))
       if was_watching:
           _srv()._project_watchers.pop(project_id, None)  # actually pop before set_path; see below
           watcher.stop()
           try:
               start_project_watch(project_id, debounce_ms=5000, min_gap_ms=2000)
           except Exception:
               logger.warning(...)
       relinked = {"old_path": old_proj.path, "new_path": updated.path}
   ```
   Ordering detail: pop+stop the watcher **before** `set_path` returns (a
   watcher on the old path must not fire mid-relink), restart **after**.
   `POINTER_MISMATCH` message names the foreign project via
   `reg.get_project(foreign_id)` when registered, else reports the raw id.
3. Continue the existing flow with `updated` (the config merge and
   activity-toggle logic already handle `updated` correctly).
4. `response_data["relinked"] = relinked` when set.

**Tests — `tests/test_project_relink.py` (same file):**
PUT verified relink 200 · unverified → 409 `UNVERIFIED` → resubmit
`confirm` → 200 · mismatch → 409 naming owner · in-flight → 409 ·
`relinked` payload present · config merge in same request still merges.

---

## Task 3 — CLI: `prep relink`

**File:** `src/prep/cli.py`

1. `_put_json(url, payload)` — copy of `_post_json` with `requests.put`
   (`:49-74`); keep the identical error-envelope handling.
2. `@app.command() def relink(path, project_id=None, yes=False, host, port)`:
   - Resolve id: `--project` → `read_project_pointer(path)["id"]` →
     `_resolve_project` (CWD match / single project).
   - `PUT /projects/{id}` `{path}`; on `UNVERIFIED` and not `yes`, print
     "no SourcePrep marker found" + `typer.confirm`, resubmit
     `confirm: true`.
   - Print `{name}: {old} → {new}` + `(pointer-verified)` or
     `(unverified — confirm flag used)`.

**Tests:** resolution order unit test (pointer-at-new-path wins over CWD
match); manual verification note — commands are thin HTTP wrappers.

---

## Task 4 — UI types + row indicator

**Files:** `packages/ui/src/types.ts`, `packages/ui/src/api/types.ts`,
`src/prep/dashboard/src/hooks/useProjectManager.ts`,
`packages/ui/src/components/navigation/ProjectRowIndicators.tsx`

1. `Project` interface: `path_exists?: boolean` (optional — older daemons
   won't emit it).
2. `UpdateProjectRequest` (`api/types.ts:99`): `path?: string`,
   `confirm?: boolean`. `UpdateProjectResponse`: `relinked?: {...}`.
3. `ProjectSummary`: `path_exists?: boolean`; `toProjectSummary`
   (`useProjectManager.ts:34`): `path_exists: p.path_exists`.
4. `ProjectRowIndicators`: when `path_exists === false`, render an
   unlinked glyph (lucide `Link2Off`-equivalent already in the icon set —
   check `ProjectRowIndicators`' existing imports first). Per contract §5a:
   solid fill, `error` tone, **computed** contrast ratio in commit notes,
   `aria-label="Project folder not found"`, `w-2.5 h-2.5` + `ring-1
   ring-surface` to match the strip.
5. Vitest: +1 test in `ProjectRowIndicators.test.tsx` — glyph renders iff
   `path_exists === false`.

---

## Task 5 — Ops panel Location section + App wiring

**Files:** `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx`,
`src/prep/dashboard/src/App.tsx`,
`packages/ui/src/stories/navigation/ProjectOperationsPanel.stories.tsx`

1. `ProjectOperationsSectionsProps`: `onRelink?(path: string, confirm?: boolean): void | Promise<void>`.
2. "Location" `<Section>` between Reverse-engineering and Lifecycle:
   - `project.path` middle-truncated, `title` = full path.
   - `path_exists === false` → warning line in `text-error`: "Folder not
     found — relink to the moved directory."
   - "Edit path…" → input + Save/Cancel; `aria-describedby` on the input;
     `useId()` ids; `error` token only (contract §10 palette).
   - Save → `onRelink(value)`; parent throws/returns the API error body;
     section renders `UNVERIFIED` as "No SourcePrep marker found — relink
     anyway?" + a confirm button that calls `onRelink(value, true)`;
     `POINTER_MISMATCH`/`PATH_IN_USE`/400 render inline, no retry affordance.
   - Keep the error-code → UI mapping in the **section**, contract-clean:
     `onRelink` rejects with the structured `ApiError`, section switches on
     `error.code`.
   - Renders only when `onRelink` supplied (same guard as
     `onLaunchArcheologyPreflight`).
3. `App.tsx:1331-1342`: `handleRelink = async (path, confirm) => {
   await api.updateProject(opsProjectId, { path, confirm }); await
   refreshProjects(); }` — throws through so the section can map codes;
   on success `refreshProjects()` picks up the new path + `path_exists`.
4. Storybook (S8): story variants — normal · `path_exists: false` ·
   unverified-confirm flow · mismatch error.
5. Vitest: section test — field renders, save calls `onRelink`, UNVERIFIED
   shows confirm path, mismatch shows error.

---

## Order & dependencies

```
T1 (registry+serialization) ──► T2 (API) ──┬─► T3 (CLI)
                                           └─► T4 (types) ──► T5 (panel)
```

T1 is a hard prerequisite of T2. T3 needs only T2. T4 is mechanical and
unblocks T5. Each task lands green independently — T1 ships the `stale`
row + `path_exists` field with no UI yet, which is already an improvement
(nothing auto-deletes).

## Acceptance (from README §Acceptance)

1. Moved folder survives daemon restarts — row never deleted.
2. `prep relink` and the panel field both relink end-to-end; verified
   relinks need no confirmation; wrong-project paths named in the 409;
   unmarked folders need explicit override.
3. Post-relink: new path served, pointer healed, index/concepts/
   observations intact, absolute `included_paths` remapped, no build
   triggered.
4. Storybook story + vitest coverage for the new UI.
5. `tests/test_project_relink.py` covers the registry and API matrix.
