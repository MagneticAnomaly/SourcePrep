# Phase 152 — Project Relink

**Status:** spec, not yet implemented. Simplified after review: the goal is
an "unlinked" indicator plus an editable path field, with pointer
verification as the only sophistication.

## Problem

A project's filesystem path is write-once — `projects.path` in
`registry.db` (`core/project_registry.py:165`, `NOT NULL UNIQUE`) — and
nothing repairs it when the folder moves:

- `update_project()` writes only `name`/`config` (`project_registry.py:286`).
- `PUT /projects/{id}` accepts only `name`, `config`, `path_weights`
  (`models.py:94-98`). No `path` field.
- No CLI verb touches the path.
- **There is no "broken link" state today.** Nothing surfaces a missing
  path to the UI — `validate-pointers` detects `stale` projects but the
  dashboard never calls it.
- Worse: `prune_orphans()` (`project_registry.py:394`) **deletes** the
  registry row of any project whose path is missing, and it runs on every
  daemon startup (`server.py:896`). Move a folder → restart the daemon for
  any reason → the project row is gone, orphaning its index, concepts, and
  observations (they live under the id-keyed index dir but nothing
  references them).

## Design

Three pieces: stop deleting, show the state, edit the path.

### 1. Never auto-delete a missing path

Remove the `reg.prune_orphans()` call at `server.py:896`. The row persists;
the project stays in the list as "unlinked". The method itself can stay for
a future explicit manual prune — it just stops running on boot.

### 2. `path_exists` — the indicator, computed live

`project_to_dict()` (`services/project_helpers.py:73`) gains
`path_exists: Path(proj.path).is_dir()`. One syscall per project per list
call — trivially cheap, no stored state, no stamps, self-clearing the
moment the path exists again.

- `ProjectSummary` / `ProjectListItem` (`packages/ui/src/api/types.ts`)
  gains `path_exists?: boolean`.
- The project row gets an "unlinked" mark when `path_exists === false`
  (a `link-off`-style glyph in `ProjectRowIndicators` — solid fill,
  `error` tone per contract §5a; `aria-label`: "Project folder not found").
- `ProjectOperationsSections` shows a warning line when unlinked —
  "Folder not found: `/old/path`" — above the Location field.

### 3. `set_path()` — the edit, with pointer verification

```python
def set_path(self, project_id: str, new_path, *, confirm: bool = False) -> Project:
    proj = self.get_project(project_id)            # -> ProjectNotFound
    old = Path(proj.path).expanduser().resolve()
    new = Path(new_path).expanduser().resolve()
    if not new.is_dir():
        raise ProjectRegistryError(f"Path does not exist: {new}")
    if new == old:
        return proj                                # no-op
    owner = self.get_project_by_path(new)
    if owner is not None and owner.id != proj.id:
        raise ProjectAlreadyExists(str(new))

    # Verification: does the folder claim to be this project?
    pointer = read_project_pointer(new)
    if pointer and pointer["id"] != proj.id:
        raise ProjectPointerMismatch(pointer["id"]) # folder belongs to another project
    verified = pointer is not None and pointer["id"] == proj.id
    if not verified and not confirm:
        raise ProjectUnverified(str(new))           # needs "relink anyway"

    with self._connect() as conn:
        conn.execute("UPDATE projects SET path = ?, updated_at = ? WHERE id = ?",
                     (str(new), _now_iso(), str(project_id)))
    ensure_prep_pointer(self.get_project(project_id))
    return self.get_project(project_id)
```

Verification is the point: `add_project()` writes
`.sourceprep/project.json` at every project's root, so a moved folder
carries its identity with it. Three outcomes:

| Pointer at new path | Result |
|---|---|
| `id` matches this project | Verified relink — done silently |
| `id` belongs to another project | 409 `POINTER_MISMATCH`, names that project |
| No pointer | 409 `UNVERIFIED` → UI/CLI asks "no SourcePrep marker found — relink anyway?" → resubmit `confirm: true` |

Supporting bits:

- `get_project_by_path()` — `SELECT … WHERE path = ?`, ~8 LOC, so a 409 can
  name the owner.
- **Config remap:** absolute `included_paths` entries under the old root are
  rewritten to the new root inside `set_path` — otherwise
  `_validate_included_paths` (`rules_generator.py:93-122`) silently drops
  them at next save. Relative entries pass through.
- **Stale old pointer:** if the old root still exists (folder was copied,
  not moved) and its `.sourceprep/project.json` bears this id, remove
  **only that file** — for embedded projects `.sourceprep/` is the index
  dir and must survive. Two directories must not claim one project for
  MCP routing.
- **Watcher bounce:** if `_project_watchers[project_id]` held a live
  watcher, stop it and call
  `start_project_watch(project_id, debounce_ms=5000, min_gap_ms=2000)`
  (`watch.py:73`). Do **not** reuse `_activate_project` — it fires
  `run_fast_sync` (`crud.py:580-586`), which would trigger a build. And
  pass explicit ints — `start_project_watch`'s signature defaults are
  `Query(...)` objects, not ints, so a bare call feeds a `Query` instance
  into `AutoRebuildWatcher`. Wrap in try/except — its internal
  `require_project_writable` check must not fail the relink.
- **In-flight guard:** refuse with 409 while
  `_srv()._is_project_building(id)` or `_is_project_trace_building(id)`
  (`server.py:453-456`) or `pipeline_orchestrator.has_active_run(id)`
  (`orchestrator.py:1536` — covers *paused* runs, which the thread-dict
  check misses).

### 4. API — `path` + `confirm` on `PUT /projects/{id}`

`UpdateProjectRequest` (`models.py:94`) gains `path: Optional[str]` and
`confirm: bool = False`. In `crud.py:update_project`, path handling runs
before the config merge:

- missing dir → 400 `VALIDATION_ERROR`
- path owned by another project → 409, names the owner
- pointer mismatch → 409 `POINTER_MISMATCH`, names that project
- unverified → 409 `UNVERIFIED`, `hint` invites `confirm: true`
- build in-flight → 409

Response adds `relinked: {old_path, new_path, verified}` when a path change
occurred. The TS `UpdateProjectRequest` (`packages/ui/src/api/types.ts:99`)
gains `path?: string; confirm?: boolean`.

### 5. CLI — `prep relink`

```bash
prep relink /new/path [--project <id>]
```

- Add `_put_json` (cli.py has post/get/delete helpers only; ~15 LOC).
- Resolution order: `--project` → read `<new-path>/.sourceprep/project.json`
  for `id` (the pointer travels with the folder, so the moved project
  identifies itself at its *new* location) → `_resolve_project` CWD match →
  single-project default. `_resolve_project` itself doesn't read pointers
  (cli.py:167-184), so the pointer read is this command's own step.
- On `UNVERIFIED`/`POINTER_MISMATCH`, print the reason; `--yes`/`--force`
  resubmits with `confirm: true`.
- Prints `old → new` and whether the relink was pointer-verified.

### 6. UI — Location section in the ops panel

`ProjectOperationsSections` gains a **"Location"** section between
"Reverse-engineering" and "Lifecycle":

- Shows `project.path` (middle-truncated, `title` = full path); when
  `path_exists === false`, prefixed with the "Folder not found" warning in
  `error` tone.
- "Edit path…" → text input + Save/Cancel. Save calls optional
  `onRelink?(path, confirm)` prop → `api.updateProject(id, { path })`.
- On `UNVERIFIED` 409: swap to "No SourcePrep marker found at this path.
  Relink anyway?" with a confirm button → resubmits with `confirm: true`.
- On `POINTER_MISMATCH`/`already-registered` 409: inline error, no retry.
- Non-destructive → no ConfirmDialog (contract §8 reserves it for
  archive/delete); the `confirm` flag is the verification gate, not a
  destructive gate.
- Section renders only when `onRelink` is supplied — same pattern as
  `onLaunchArcheologyPreflight`. `aria-describedby` on the input, `useId()`
  ids, `error` token only.
- Wired in `App.tsx` (`:1331-1342`) → `refreshProjects()` after save.

## Explicitly out of scope

- `prep add` auto-adoption (detecting a pointer at the added path and
  offering relink instead of a new registration).
- Merge-on-collision — relinking onto a registered path stays a hard 409.
- Auto-searching for moved folders.
- Custom-mode `index_path` remapping — if it sat inside the old root it
  breaks; flagged in docs, not fixed here.
- Manual `prep prune-projects` verb — `prune_orphans` survives as a method;
  wiring a user-facing command is a separate decision.
- `--local` offline relink — all CLI verbs require the daemon.

## Edge cases

| Case | Behaviour |
|---|---|
| New path doesn't exist / isn't a dir | 400 |
| New path registered to another project | 409 naming the owner |
| New path == current path | No-op |
| Pointer at new path has a different id | 409 `POINTER_MISMATCH` |
| No pointer at new path | 409 `UNVERIFIED` until `confirm: true` |
| Watcher running | Stop + restart on new path; no build triggered |
| Build in-flight | 409 |
| Old root still exists with this id's pointer (copy not move) | Stale pointer removed |
| Absolute `included_paths` under old root | Prefix-remapped to new root |
| Locked/archived project | Relink allowed — it's a repair op |

## Acceptance

1. A moved folder survives any number of daemon restarts — the row is never
   deleted; the project shows "unlinked".
2. `prep relink` inside (or pointed at) the moved folder relinks end-to-end;
   verified relinks need no confirmation, wrong-project paths are refused
   with a name, unmarked folders need an explicit override.
3. Post-relink: new path in `GET /projects/{id}`, pointer healed at the new
   root, index/concepts/observations intact, absolute `included_paths`
   remapped, no build triggered.
4. Storybook story for the Location section (Phase 150 S8).
5. Tests: `set_path` (verified, mismatch, unverified+confirm, collision,
   no-op, pointer-drop, config remap), startup keeps missing-path rows,
   API error mapping, CLI resolution order.

## Pointers

- Registry: `src/prep/core/project_registry.py`
- Startup prune to remove: `src/prep/server.py:893-901`
- Endpoint: `src/prep/api/routers/projects/crud.py:297`
- Request models: `src/prep/api/routers/projects/models.py:94` ·
  `packages/ui/src/api/types.ts:99`
- Serialization: `src/prep/services/project_helpers.py:73` (`project_to_dict`)
- Watcher: `src/prep/api/routers/projects/watch.py:73`
- CLI: `src/prep/cli.py` (add `_put_json` + `relink`)
- Panel: `packages/ui/src/components/navigation/ProjectOperationsPanel.sections.tsx`
- Row indicator: `packages/ui/src/components/navigation/ProjectRowIndicators.tsx`
- Wiring: `src/prep/dashboard/src/App.tsx:1326-1342`
- Contract: `docs/Phase150_Dashboard-IA-Redesign/D1a_CONTRACT_project-ops-panel.md` §5a, §8-§10
