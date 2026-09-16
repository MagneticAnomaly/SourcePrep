# Auto-run as the Single Automation Authority — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `config.auto_rebuild.enabled` the only automation switch, make "Serve over MCP" exposure-only, replace the per-group Manual/Auto/Schedule pills with one Run button (stages 1–15) that appears when auto-run is off, and make a Knowledge Base scope change rebuild its own RAG index.

**Architecture:** Backend gates (`_is_fast_sync_auto`, `_is_deep_enrichment_auto`, `_is_finalize_auto`), the daemon startup sweep and the dashboard watcher start all read one predicate, `is_auto_run_enabled`, backed by `config.auto_rebuild.enabled`. Activation hooks, the writable guard and the scope orchestrator stop consulting `activity_status`. The dashboard drops the `auto_config` state entirely and wires the existing run-everything endpoint to a single Run button.

**Tech Stack:** Python 3.11 / FastAPI / pytest (`.venv/bin/pytest`), React + TypeScript / vitest + happy-dom + RTL (`packages/ui`, `src/prep/dashboard`), Node 20 (`.nvmrc`).

**Spec:** `docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md`

**Conventions used below**
- Run backend tests with `.venv/bin/pytest <file> -v -p no:cacheprovider`.
- Run UI tests from `packages/ui` with `npx vitest run <path>`; from `src/prep/dashboard` the same.
- Typecheck with `npm run typecheck` at the repo root (turbo runs every workspace).
- Commit after every task. Never add `Co-Authored-By` trailers. Do not push.
- The daemon does not hot-reload. Backend changes are live only after Task 8's restart.

---

## File map

| File | Change |
|---|---|
| `src/prep/services/auto_run.py` | **Create.** `auto_run_flag`, `is_auto_run_enabled`, `select_startup_auto_run_projects`, `migrate_auto_rebuild_from_auto_config`. |
| `src/prep/services/pipeline/orchestrator.py` | The three `_is_*_auto` gates delegate to `is_auto_run_enabled`. |
| `src/prep/server.py` | Startup sweep uses `select_startup_auto_run_projects`; migration runs before the sweep. |
| `src/prep/api/routers/projects/crud.py` | Activation hooks become no-ops; toggle reaction only writes the MCP signal; `_persist_included_paths` notifies the scope orchestrator. |
| `src/prep/services/project_helpers.py` | `require_project_writable` no longer rejects `inactive`. |
| `src/prep/services/scope_orchestrator.py` | No activity gate in `_start_build`; default debounce 2000 ms. |
| `packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx` | Pills, group Run buttons, `autoConfig`, `inactive` removed; `autoRunEnabled` + `onRunAll` added; hero runs all. |
| `packages/ui/src/components/trace/index.ts` | Drop the two removed type exports. |
| `packages/ui/src/stories/trace/GraphEnrichmentPipeline.stories.tsx` | Stories use `autoRunEnabled` / `onRunAll`. |
| `packages/ui/src/components/project/FolderTreePanel.tsx` | Render scope embed status. |
| `src/prep/dashboard/src/hooks/useTraceSystem.ts` | Remove `auto_config` state/handlers; `shouldAutoWatch` reads `auto_rebuild.enabled`; `handleRunAutoPilot` → `handleRunAll`. |
| `src/prep/dashboard/src/hooks/useDashboardPanels.tsx` | Wire `autoRunEnabled`/`onRunAll`; index card toggle writes `auto_rebuild.enabled`. |
| `src/prep/dashboard/src/hooks/useProjectManager.ts` | Drop the `indexAutoRebuild` dep. |
| `src/prep/dashboard/src/App.tsx` | Drop the synced handlers and the Serve-derived `inactive`. |
| Tests | `tests/test_auto_run_single_authority.py` (new), `tests/test_scope_orchestrator.py` (add), `packages/ui/src/components/trace/__tests__/GraphEnrichmentPipeline.autorun.test.tsx` (new), `packages/ui/src/components/project/__tests__/FolderTreePanel.scopeStatus.test.tsx` (new). |

---

### Task 1: One predicate, three gates

**Files:**
- Create: `src/prep/services/auto_run.py`
- Modify: `src/prep/services/pipeline/orchestrator.py` (the three `@staticmethod` gates near lines 2063–2160)
- Test: `tests/test_auto_run_single_authority.py`

- [ ] **Step 1: Write the failing tests**

```python
"""Auto-run (config.auto_rebuild.enabled) is the single automation authority.

Spec: docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md
"""
from types import SimpleNamespace

import pytest

from prep.services.pipeline.orchestrator import PipelineOrchestrator


def _set_config(project, config: dict) -> None:
    # Project is a frozen dataclass; tests bypass the guard the same way
    # tests/conftest.py's _FakeRegistry does.
    object.__setattr__(project, "config", config)


def test_gates_follow_auto_rebuild_enabled_and_ignore_auto_config(dummy_project):
    _set_config(dummy_project, {
        "auto_rebuild": {"enabled": True},
        "auto_config": {"fastSync": False, "deepEnrichment": "manual", "finalize": "manual"},
    })
    assert PipelineOrchestrator._is_fast_sync_auto("proj-test") is True
    assert PipelineOrchestrator._is_deep_enrichment_auto("proj-test") is True
    assert PipelineOrchestrator._is_finalize_auto("proj-test") is True

    _set_config(dummy_project, {
        "auto_rebuild": {"enabled": False},
        "auto_config": {"fastSync": True, "deepEnrichment": "auto", "finalize": "auto"},
    })
    assert PipelineOrchestrator._is_fast_sync_auto("proj-test") is False
    assert PipelineOrchestrator._is_deep_enrichment_auto("proj-test") is False
    assert PipelineOrchestrator._is_finalize_auto("proj-test") is False


def test_missing_auto_rebuild_key_means_off(dummy_project):
    _set_config(dummy_project, {"auto_config": {"fastSync": True}})
    assert PipelineOrchestrator._is_fast_sync_auto("proj-test") is False


def test_is_auto_run_enabled_unknown_project_is_off(monkeypatch):
    from prep.services import project_helpers as ph
    from prep.services.auto_run import is_auto_run_enabled

    def _missing(pid):
        raise RuntimeError("not found")

    monkeypatch.setattr(ph, "require_project", _missing)
    assert is_auto_run_enabled("nope") is False
```

- [ ] **Step 2: Run to verify RED**

Run: `.venv/bin/pytest tests/test_auto_run_single_authority.py -v -p no:cacheprovider`
Expected: the first two tests FAIL on `assert ... is True` / `is False` (gates still read `auto_config`); the third ERRORS with `ModuleNotFoundError: prep.services.auto_run`.

- [ ] **Step 3: Create the module**

```python
"""Auto-run: the single automation authority.

``config.auto_rebuild.enabled`` (the sidebar "Auto-run incremental builds"
toggle) decides whether a project builds itself: the file watcher, the
fast-sync trigger, the deep and finalize chains, and the daemon startup
catch-up all read it through here. Nothing reads ``auto_config`` any more.

Spec: docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md
"""
from __future__ import annotations

import logging
from typing import Any, Iterable, List

logger = logging.getLogger(__name__)


def auto_run_flag(config: Any) -> bool:
    """Pure read of ``auto_rebuild.enabled`` from a project config. Missing means off."""
    cfg = config if isinstance(config, dict) else {}
    auto_rebuild = cfg.get("auto_rebuild")
    if not isinstance(auto_rebuild, dict):
        return False
    return bool(auto_rebuild.get("enabled", False))


def is_auto_run_enabled(project_id: str) -> bool:
    """Whether the project builds itself. Unknown project or lookup error means off."""
    try:
        from prep.services.project_helpers import require_project

        proj = require_project(project_id)
    except Exception:
        return False
    return auto_run_flag(getattr(proj, "config", None))


def select_startup_auto_run_projects(projects: Iterable[Any]) -> List[Any]:
    """Projects the daemon catches up at startup: trace enabled and auto-run on.

    Serve over MCP is deliberately not consulted — it is exposure only.
    """
    selected: List[Any] = []
    for p in projects:
        cfg = p.config if isinstance(p.config, dict) else {}
        trace_cfg = cfg.get("trace") if isinstance(cfg.get("trace"), dict) else {}
        if not trace_cfg.get("enabled"):
            continue
        if not auto_run_flag(cfg):
            continue
        selected.append(p)
    return selected


def migrate_auto_rebuild_from_auto_config(registry: Any) -> int:
    """One-time upgrade: a project with no ``auto_rebuild.enabled`` but a legacy
    ``auto_config.fastSync == true`` was auto-running before this change and
    must keep doing so. Never overwrites an explicit value. Returns the count
    migrated.
    """
    migrated = 0
    for proj in registry.list_projects():
        cfg = proj.config if isinstance(proj.config, dict) else {}
        auto_rebuild = cfg.get("auto_rebuild")
        if isinstance(auto_rebuild, dict) and "enabled" in auto_rebuild:
            continue
        legacy = cfg.get("auto_config")
        if not isinstance(legacy, dict):
            continue
        if not bool(legacy.get("fastSync", legacy.get("fast_sync", False))):
            continue

        def _enable(c: dict, _ar: Any = auto_rebuild) -> dict:
            base = dict(_ar) if isinstance(_ar, dict) else {}
            base["enabled"] = True
            return {**c, "auto_rebuild": base}

        registry.mutate_config(proj.id, _enable)
        migrated += 1
        logger.info("auto-run migration: %s enabled from legacy auto_config.fastSync", proj.id)
    return migrated
```

- [ ] **Step 4: Point the three gates at it**

In `src/prep/services/pipeline/orchestrator.py`, replace the whole body of each of `_is_fast_sync_auto`, `_is_deep_enrichment_auto`, `_is_finalize_auto` (keep the `@staticmethod` decorator and signature; delete their `try:` blocks entirely) so each reads:

```python
    @staticmethod
    def _is_fast_sync_auto(project_id: str) -> bool:
        """Whether file changes auto-trigger fast sync.

        Auto-run (config.auto_rebuild.enabled) is the single authority;
        see prep.services.auto_run. Read by the watcher's debounce-fire
        trigger and coverage-check backstop.
        """
        from prep.services.auto_run import is_auto_run_enabled

        return is_auto_run_enabled(project_id)

    @staticmethod
    def _is_deep_enrichment_auto(project_id: str) -> bool:
        """Whether deep enrichment auto-chains after fast sync (auto-run)."""
        from prep.services.auto_run import is_auto_run_enabled

        return is_auto_run_enabled(project_id)
```

and, leaving `_finalize_has_incremental_work` untouched between them:

```python
    @staticmethod
    def _is_finalize_auto(project_id: str) -> bool:
        """Whether finalize auto-chains after deep enrichment (auto-run)."""
        from prep.services.auto_run import is_auto_run_enabled

        return is_auto_run_enabled(project_id)
```

- [ ] **Step 5: Run to verify GREEN**

Run: `.venv/bin/pytest tests/test_auto_run_single_authority.py tests/test_phase145_auto_incremental_gates.py tests/test_pipeline_orchestrator.py -v -p no:cacheprovider`
Expected: all PASS. If a Phase 145 or orchestrator test set `auto_config` to drive a gate, change that test's setup to `{"auto_rebuild": {"enabled": True}}` — the behavior under test is unchanged, only the switch moved.

- [ ] **Step 6: Commit**

```bash
git add src/prep/services/auto_run.py src/prep/services/pipeline/orchestrator.py tests/test_auto_run_single_authority.py tests/test_phase145_auto_incremental_gates.py tests/test_pipeline_orchestrator.py
git commit -m "feat(pipeline): auto_rebuild.enabled is the single automation authority for all three gates"
```

---

### Task 2: Startup sweep and migration

**Files:**
- Modify: `src/prep/server.py` (`_startup_auto_run`, lines ~1125–1160 and the thread start at ~1264)
- Test: `tests/test_auto_run_single_authority.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_auto_run_single_authority.py`:

```python
def _proj(pid: str, config: dict) -> SimpleNamespace:
    return SimpleNamespace(id=pid, name=pid, path=f"/repos/{pid}", config=config)


def test_startup_selection_ignores_serve_and_follows_auto_run():
    from prep.services.auto_run import select_startup_auto_run_projects

    off_but_served = _proj("served-off", {"trace": {"enabled": True}, "active": True,
                                         "auto_rebuild": {"enabled": False}})
    on_but_unserved = _proj("unserved-on", {"trace": {"enabled": True}, "active": False,
                                           "auto_rebuild": {"enabled": True}})
    no_trace = _proj("no-trace", {"trace": {"enabled": False}, "auto_rebuild": {"enabled": True}})

    picked = select_startup_auto_run_projects([off_but_served, on_but_unserved, no_trace])
    assert [p.id for p in picked] == ["unserved-on"]


class _Registry:
    def __init__(self, projects):
        self.projects = {p.id: p for p in projects}

    def list_projects(self):
        return list(self.projects.values())

    def mutate_config(self, project_id, mutator, *, touch=True):
        p = self.projects[project_id]
        p.config = mutator(p.config or {}) or {}
        return p


def test_migration_enables_auto_run_from_legacy_fast_sync_once():
    from prep.services.auto_run import migrate_auto_rebuild_from_auto_config

    legacy_on = _proj("legacy-on", {"auto_config": {"fastSync": True}})
    legacy_off = _proj("legacy-off", {"auto_config": {"fastSync": False}})
    explicit_off = _proj("explicit-off", {"auto_rebuild": {"enabled": False}, "auto_config": {"fastSync": True}})
    untouched = _proj("untouched", {})
    reg = _Registry([legacy_on, legacy_off, explicit_off, untouched])

    assert migrate_auto_rebuild_from_auto_config(reg) == 1
    assert legacy_on.config["auto_rebuild"]["enabled"] is True
    assert "auto_rebuild" not in legacy_off.config
    assert explicit_off.config["auto_rebuild"]["enabled"] is False
    assert "auto_rebuild" not in untouched.config
    # Second run is a no-op.
    assert migrate_auto_rebuild_from_auto_config(reg) == 0
```

- [ ] **Step 2: Run to verify RED**

Run: `.venv/bin/pytest tests/test_auto_run_single_authority.py -v -p no:cacheprovider`
Expected: the two new tests PASS already if Task 1 was completed (the module ships both helpers). That is expected: these tests pin the helpers before the daemon is wired to them. Proceed.

- [ ] **Step 3: Wire the sweep**

In `src/prep/server.py`, inside `_startup_auto_run`, replace this block:

```python
            all_projects = get_registry().list_projects()
            projects = []
            for p in all_projects:
                pcfg = p.config if isinstance(p.config, dict) else {}
                trace_cfg = pcfg.get("trace") if isinstance(pcfg.get("trace"), dict) else {}
                if not trace_cfg.get("enabled"):
                    logger.debug("Startup auto-run: skipping %s (trace not enabled)", p.name)
                    continue
                # Skip inactive (Pro toggle) and frozen/locked (Free tier)
                status = get_project_activity_status(p.id)
                if status not in ("active",):
                    logger.info("Startup auto-run: skipping %s (status=%s, not active)", p.name, status)
                    continue
                projects.append(p)

            logger.info(
                "Startup auto-run: %d active trace-enabled project(s) out of %d total",
                len(projects), len(all_projects),
            )
```

with:

```python
            from prep.services.auto_run import select_startup_auto_run_projects

            all_projects = get_registry().list_projects()
            # Serve over MCP is exposure only; auto-run is the only switch.
            projects = select_startup_auto_run_projects(all_projects)

            logger.info(
                "Startup auto-run: %d auto-run trace-enabled project(s) out of %d total",
                len(projects), len(all_projects),
            )
```

Then replace the per-project derivation:

```python
                pcfg = proj.config if isinstance(proj.config, dict) else {}
                proj_auto = pcfg.get("auto_config") or {}
                fast_auto = bool(proj_auto.get("fastSync", proj_auto.get("fast_sync", False)))
                deep_mode = proj_auto.get("deepEnrichment", proj_auto.get("deep_enrichment", "manual"))
```

with:

```python
                # Every project in this list has auto-run on: fast sync
                # catches up, and deep/finalize chain via the gates.
                fast_auto = True
                deep_mode = "auto"
```

Remove `get_project_activity_status,` from the `from prep.services.project_helpers import (...)` inside `_startup_auto_run` (it is now unused there; leave `get_registry`).

- [ ] **Step 4: Run the migration before the sweep**

In `src/prep/server.py`, replace:

```python
    threading.Thread(target=_startup_auto_run, daemon=True).start()
```

with:

```python
    # One-time upgrade: legacy auto_config.fastSync → auto_rebuild.enabled.
    try:
        from prep.services.auto_run import migrate_auto_rebuild_from_auto_config
        from prep.services.project_helpers import get_registry as _get_registry

        _n = migrate_auto_rebuild_from_auto_config(_get_registry())
        if _n:
            logger.info("auto-run migration: %d project(s) switched on from legacy auto_config", _n)
    except Exception:
        logger.warning("auto-run migration failed (non-fatal)", exc_info=True)

    threading.Thread(target=_startup_auto_run, daemon=True).start()
```

- [ ] **Step 5: Verify**

Run: `.venv/bin/pytest tests/test_auto_run_single_authority.py -v -p no:cacheprovider && .venv/bin/python -c "import prep.server"`
Expected: PASS, and the import prints nothing.

- [ ] **Step 6: Commit**

```bash
git add src/prep/server.py tests/test_auto_run_single_authority.py
git commit -m "feat(daemon): startup sweep follows auto-run, ignores Serve; migrate legacy auto_config.fastSync"
```

---

### Task 3: Serve over MCP stops touching the pipeline

**Files:**
- Modify: `src/prep/api/routers/projects/crud.py` (`_deactivate_project`, `_activate_project`, the "React to activity toggle" block in `update_project`)
- Modify: `src/prep/services/project_helpers.py` (`require_project_writable`)
- Test: `tests/test_auto_run_single_authority.py` (append)

- [ ] **Step 1: Write the failing tests**

```python
from unittest.mock import MagicMock, patch


def test_writable_guard_accepts_inactive_project(dummy_project_in_registry, monkeypatch):
    from prep.services import project_helpers as ph

    monkeypatch.setattr(ph, "get_project_activity_status", lambda pid: "inactive")
    assert ph.require_project_writable("proj-test").id == "proj-test"


def test_turning_serve_off_cancels_nothing_and_stops_no_watcher():
    from prep.api.routers.projects import crud

    fake_srv = MagicMock()
    fake_srv._project_watchers = {"p1": MagicMock()}
    fake_po = MagicMock()
    with patch.object(crud, "_srv", return_value=fake_srv), \
         patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", fake_po):
        crud._deactivate_project("p1")

    fake_po.cancel_fast_sync.assert_not_called()
    fake_po.cancel_deep_enrichment.assert_not_called()
    fake_srv._project_watchers["p1"].stop.assert_not_called()


def test_turning_serve_on_starts_nothing():
    from prep.api.routers.projects import crud

    proj = SimpleNamespace(id="p1", config={"trace": {"enabled": True}, "fast_sync_auto": True})
    fake_po = MagicMock()
    with patch("prep.api.routers.projects.crud.start_project_watch", create=True) as start_watch, \
         patch("prep.services.pipeline_orchestrator.pipeline_orchestrator", fake_po):
        crud._activate_project(proj)

    start_watch.assert_not_called()
    fake_po.run_fast_sync.assert_not_called()
```

- [ ] **Step 2: Run to verify RED**

Run: `.venv/bin/pytest tests/test_auto_run_single_authority.py -v -p no:cacheprovider -k "writable or serve"`
Expected: `test_writable_guard_accepts_inactive_project` FAILS with `ApiException ... PROJECT_INACTIVE`; the two Serve tests FAIL on `assert_not_called` (cancel / run_fast_sync were called).

- [ ] **Step 3: Make the hooks no-ops**

In `src/prep/api/routers/projects/crud.py`, replace the entire bodies of both functions:

```python
def _deactivate_project(project_id: str) -> None:
    """Serve over MCP is exposure only.

    Turning a project off no longer stops its watcher, cancels its
    pipelines or clears its scheduler priority — automation is owned by
    ``config.auto_rebuild.enabled`` (prep.services.auto_run). Kept as the
    archive endpoint's hook.
    """
    logger.info("Project %s: Serve over MCP off (automation unchanged)", project_id)


def _activate_project(proj: Project) -> None:
    """Counterpart of ``_deactivate_project``; starts nothing."""
    logger.info("Project %s: Serve over MCP on (automation unchanged)", proj.id)
```

Then, in `update_project`, replace:

```python
    # ── React to activity toggle ──────────────────────────────────
    if old_active and not new_active:
        # DEACTIVATED: stop watcher + cancel pipelines
        _deactivate_project(project_id)
    elif not old_active and new_active:
        # ACTIVATED: start watcher if auto mode is configured
        _activate_project(updated)

        # Write the active project signal so MCP instances re-route here
        try:
            from prep.core.project_registry import write_active_project_signal
            write_active_project_signal(project_id)
            logger.info(f"Wrote active project signal for {project_id}")
        except Exception as e:
            logger.warning(f"Failed to write active project signal: {e}")
```

with:

```python
    # ── Serve over MCP is exposure only ───────────────────────────
    # The toggle no longer starts or stops the watcher, pipelines or
    # scheduler priority; automation is owned by auto_rebuild.enabled.
    if not old_active and new_active:
        try:
            from prep.core.project_registry import write_active_project_signal
            write_active_project_signal(project_id)
        except Exception as e:
            logger.warning(f"Failed to write active project signal: {e}")
```

Run `ruff check src/prep/api/routers/projects/crud.py` and delete any import that became unused (`start_project_watch` if it was imported at module level).

- [ ] **Step 4: Drop the inactive rejection**

In `src/prep/services/project_helpers.py`, in `require_project_writable`, delete this block and update the docstring line "or inactive projects when the operation requires active status" to "Serve over MCP does not gate writes.":

```python
    if status == "inactive":
        raise ApiException(
            status_code=403,
            code="PROJECT_INACTIVE",
            message=f"Project '{proj.name}' is marked as inactive.",
            hint="Activate this project to resume builds and syncing.",
        )
```

- [ ] **Step 5: Run to verify GREEN**

Run: `.venv/bin/pytest tests/test_auto_run_single_authority.py -v -p no:cacheprovider`
Expected: all PASS.

Then run the neighbours: `.venv/bin/pytest tests/ -q -p no:cacheprovider -k "crud or writable or activity or archive or project_helpers" 2>&1 | tail -5`. Any test asserting `PROJECT_INACTIVE` on a write must be updated to expect success — the spec removed that behavior.

- [ ] **Step 6: Commit**

```bash
git add src/prep/api/routers/projects/crud.py src/prep/services/project_helpers.py tests/test_auto_run_single_authority.py
git commit -m "feat(projects): Serve over MCP is exposure only — no pipeline, watcher, priority or write-guard side effects"
```

---

### Task 4: The Knowledge Base scope rebuilds itself

**Files:**
- Modify: `src/prep/services/scope_orchestrator.py` (`__init__` default, `_start_build`)
- Modify: `src/prep/api/routers/projects/crud.py` (`_persist_included_paths`, new `_notify_scope_orchestrator`)
- Test: `tests/test_scope_orchestrator.py` (append), `tests/test_auto_run_single_authority.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_scope_orchestrator.py`:

```python
def test_default_debounce_is_two_seconds():
    assert ScopeOrchestrator().debounce_ms == 2000


def test_rebuild_runs_even_when_project_is_not_served(monkeypatch):
    """Serve over MCP is exposure only: an off project still re-embeds its scope."""
    from prep.services import project_helpers as ph

    monkeypatch.setattr(ph, "get_project_activity_status", lambda pid: "inactive")
    orch = ScopeOrchestrator(debounce_ms=200, auto_rebuild=True)
    results = []
    orch.register_build_fn("proj-1", _make_build_fn(results))
    orch.on_files_added("proj-1", ["/src/a.py"])
    time.sleep(0.8)
    assert len(results) == 1
    assert orch.status("proj-1")["state"] == ScopeState.IDLE


def test_two_changes_inside_the_window_build_once():
    orch = ScopeOrchestrator(debounce_ms=300, auto_rebuild=True)
    results = []
    orch.register_build_fn("proj-1", _make_build_fn(results))
    orch.on_files_added("proj-1", ["/src/a.py"])
    time.sleep(0.1)
    orch.on_files_added("proj-1", ["/src/b.py"])
    time.sleep(0.9)
    assert len(results) == 1
    assert results[0]["added"] == {"/src/a.py", "/src/b.py"}
```

Append to `tests/test_auto_run_single_authority.py`:

```python
def test_included_paths_diff_notifies_scope_orchestrator():
    from prep.api.routers.projects import crud

    fake_orch = MagicMock()
    with patch("prep.api.routers.scope._ensure_build_fn_registered") as ensure, \
         patch("prep.services.scope_orchestrator.scope_orchestrator", fake_orch):
        crud._notify_scope_orchestrator("p1", {"a.py", "b.py"}, {"b.py", "c.py"})

    ensure.assert_called_once_with("p1")
    fake_orch.on_files_added.assert_called_once_with("p1", ["c.py"])
    fake_orch.on_files_removed.assert_called_once_with("p1", ["a.py"])


def test_included_paths_no_diff_is_silent():
    from prep.api.routers.projects import crud

    fake_orch = MagicMock()
    with patch("prep.api.routers.scope._ensure_build_fn_registered") as ensure, \
         patch("prep.services.scope_orchestrator.scope_orchestrator", fake_orch):
        crud._notify_scope_orchestrator("p1", {"a.py"}, {"a.py"})

    ensure.assert_not_called()
    fake_orch.on_files_added.assert_not_called()
```

- [ ] **Step 2: Run to verify RED**

Run: `.venv/bin/pytest tests/test_scope_orchestrator.py tests/test_auto_run_single_authority.py -v -p no:cacheprovider -k "debounce or not_served or window or notifies or silent"`
Expected: `test_default_debounce_is_two_seconds` FAILS (`3000 != 2000`); `test_rebuild_runs_even_when_project_is_not_served` FAILS (`0 == 1`, state STALE); the notify tests FAIL with `AttributeError: ... has no attribute '_notify_scope_orchestrator'`. `test_two_changes_inside_the_window_build_once` may already PASS; keep it as the pin.

- [ ] **Step 3: Orchestrator changes**

In `src/prep/services/scope_orchestrator.py`, change the constructor default `debounce_ms: int = 3000` to `debounce_ms: int = 2000`, and in `_start_build` delete this block entirely:

```python
        # Skip rebuilds for inactive / frozen / locked projects
        try:
            from prep.services.project_helpers import get_project_activity_status
            if get_project_activity_status(project_id) != "active":
                logger.info("Scope rebuild skipped for %s — project not active", project_id)
                with self._lock:
                    self._states[project_id] = ScopeState.STALE
                return
        except Exception:
            pass
```

- [ ] **Step 4: Notify on the PUT path**

In `src/prep/api/routers/projects/crud.py`, add above `_persist_included_paths`:

```python
def _notify_scope_orchestrator(project_id: str, before: set, after: set) -> None:
    """Any change to the RAG scope schedules its own debounced scoped build,
    whichever client made it (dashboard PUT, VS Code extension, MCP).

    The dashboard also calls /scope/add and /scope/remove for the same
    toggle; the orchestrator coalesces the duplicate notification.
    """
    added = sorted(after - before)
    removed = sorted(before - after)
    if not added and not removed:
        return
    try:
        from prep.api.routers.scope import _ensure_build_fn_registered
        from prep.services.scope_orchestrator import scope_orchestrator

        _ensure_build_fn_registered(project_id)
        if added:
            scope_orchestrator.on_files_added(project_id, added)
        if removed:
            scope_orchestrator.on_files_removed(project_id, removed)
    except Exception:
        logger.debug("scope orchestrator notification failed (non-fatal)", exc_info=True)
```

Then in `_persist_included_paths`, replace:

```python
    reg = _srv()._get_registry()
    updated = reg.mutate_config(
        proj.id,
        lambda cfg: {**cfg, "included_paths": normalized},
    )
```

with:

```python
    before = set((proj.config or {}).get("included_paths") or [])
    reg = _srv()._get_registry()
    updated = reg.mutate_config(
        proj.id,
        lambda cfg: {**cfg, "included_paths": normalized},
    )
    _notify_scope_orchestrator(proj.id, before, set(normalized))
```

- [ ] **Step 5: Run to verify GREEN**

Run: `.venv/bin/pytest tests/test_scope_orchestrator.py tests/test_auto_run_single_authority.py tests/test_mutate_global_scope.py -v -p no:cacheprovider`
Expected: all PASS. If an existing orchestrator test asserted the 3000 ms default, update it to 2000.

- [ ] **Step 6: Commit**

```bash
git add src/prep/services/scope_orchestrator.py src/prep/api/routers/projects/crud.py tests/test_scope_orchestrator.py tests/test_auto_run_single_authority.py
git commit -m "feat(scope): a scope change always rebuilds its RAG index — no Serve gate, 2s debounce, PUT path notifies"
```

---

### Task 5: Pipeline panel — one Run button, no pills

**Files:**
- Modify: `packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx`
- Modify: `packages/ui/src/components/trace/index.ts:23`
- Modify: `packages/ui/src/stories/trace/GraphEnrichmentPipeline.stories.tsx:176-225`
- Test: `packages/ui/src/components/trace/__tests__/GraphEnrichmentPipeline.autorun.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
/**
 * Auto-run is the single automation authority (spec 2026-09-15).
 * The panel has no Manual/Auto/Schedule pills and no group Run buttons.
 * One Run button (stages 1–15) appears only when auto-run is off.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { GraphEnrichmentPipeline } from '../GraphEnrichmentPipeline';
import type { GraphEnrichmentPipelineProps } from '../GraphEnrichmentPipeline';

const base: GraphEnrichmentPipelineProps = {
  trace: { enabled: true, exists: true, building: false, counts: { nodes: 12, edges: 8 } },
  onStopRebuild: () => {},
  fastCollapsed: true,
  deepCollapsed: true,
  finalizeCollapsed: true,
};

afterEach(cleanup);

describe('GraphEnrichmentPipeline — auto-run', () => {
  it('shows one Run button when auto-run is off', () => {
    render(<GraphEnrichmentPipeline {...base} autoRunEnabled={false} onRunAll={() => {}} />);
    expect(screen.getByTestId('pipeline-run-all')).toBeEnabled();
    expect(screen.queryByText('Watching')).toBeNull();
  });

  it('hides Run and shows Watching when auto-run is on', () => {
    render(<GraphEnrichmentPipeline {...base} autoRunEnabled={true} onRunAll={() => {}} />);
    expect(screen.queryByTestId('pipeline-run-all')).toBeNull();
    expect(screen.getByText('Watching')).toBeInTheDocument();
  });

  it('disables Run when the project limit is reached', () => {
    render(<GraphEnrichmentPipeline {...base} autoRunEnabled={false} onRunAll={() => {}} limitReached />);
    expect(screen.getByTestId('pipeline-run-all')).toBeDisabled();
  });

  it('renders no mode pills anywhere', () => {
    render(<GraphEnrichmentPipeline {...base} autoRunEnabled={false} onRunAll={() => {}} fastCollapsed={false} deepCollapsed={false} finalizeCollapsed={false} />);
    expect(screen.queryByText('Manual')).toBeNull();
    expect(screen.queryByText('Sched')).toBeNull();
    expect(screen.queryByTestId('pipeline-run-fast_sync')).toBeNull();
    expect(screen.queryByTestId('pipeline-run-deep_enrichment')).toBeNull();
    expect(screen.queryByTestId('pipeline-run-finalize')).toBeNull();
  });

  it('no longer takes Serve state or auto_config into account', () => {
    const src = readFileSync(resolve(__dirname, '..', 'GraphEnrichmentPipeline.tsx'), 'utf-8');
    expect(src).not.toMatch(/\binactive\b/);
    expect(src).not.toMatch(/SlidingSwitch/);
    expect(src).not.toMatch(/EnrichmentAutoConfig/);
  });
});
```

If `finalizeCollapsed` is not a prop, drop it from `base` and the last render (the fast and deep flags exist at the destructure).

- [ ] **Step 2: Run to verify RED**

Run: `cd packages/ui && npx vitest run src/components/trace/__tests__/GraphEnrichmentPipeline.autorun.test.tsx`
Expected: FAIL — `pipeline-run-all` not found; 'Manual' pills found; source matches `inactive`.

- [ ] **Step 3: Edit the panel**

In `packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx`:

1. Delete the `DeepEnrichmentMode` type alias and the whole `EnrichmentAutoConfig` interface (the block starting `/** Three-group auto/manual config */`).
2. In `GraphEnrichmentPipelineProps` delete the declarations `onRunDeepEnrichment?: () => void;`, `onRunFinalize?: () => void;`, `onOpenDeepSettings?: () => void;`, `autoConfig?: EnrichmentAutoConfig;`, `onAutoConfigChange?: (config: EnrichmentAutoConfig) => void;` and `inactive?: boolean;` together with their doc comments, and add next to `limitReached?`:

```ts
  /** Auto-run incremental builds (config.auto_rebuild.enabled). When on, the
   *  pipeline runs itself and the Run button is hidden. */
  autoRunEnabled?: boolean;
  /** Runs stages 1–15 (fast sync → deep enrichment → finalize). Shown only when auto-run is off. */
  onRunAll?: () => void;
```

3. Delete the `const DEFAULT_AUTO_CONFIG: EnrichmentAutoConfig = { ... };` block and the `const DEEP_MODE_OPTIONS ... = [ ... ];` block.
4. Delete `import { SlidingSwitch2, SlidingSwitch3 } from '../primitives/SlidingSwitch';`.
5. In the destructure replace

```ts
  autoConfig,
  onAutoConfigChange,
  isPro: _isPro = false,
  limitReached = false,
  inactive = false,
```
with
```ts
  autoRunEnabled = false,
  onRunAll,
  isPro: _isPro = false,
  limitReached = false,
```
and delete the lines `onRunDeepEnrichment,`, `onOpenDeepSettings,` and `onRunFinalize,`.

6. Replace the config resolution
```ts
  // ── Resolve auto config ───────────────────────────────────
  const cfg = autoConfig ?? DEFAULT_AUTO_CONFIG;
  // All tiers have automation — isPro only affects project slot management
  const fastAuto = cfg.fastSync;
  const deepMode = cfg.deepEnrichment;
```
with
```ts
  // ── Auto-run is the single authority ─────────────────────
  const fastAuto = autoRunEnabled;
```

7. Delete the `setFastSync` and `setDeepMode` helpers (the `// ── Toggle helpers` block).

8. Hero: change `{onRunFastSync ? (` to `{(onRunAll || onRunFastSync) ? (`, `onClick={inactive ? undefined : onRunFastSync}` to `onClick={onRunAll ?? onRunFastSync}`, `disabled={inactive || limitReached}` to `disabled={limitReached}`, the class condition `(inactive || limitReached)` to `limitReached`, and delete the `title={inactive ? ... : undefined}` line.

9. Fast group header: replace everything from `{!fastAuto && onRunFastSync && !effectiveFastPaused && (() => {` through the closing `/>` of `<SlidingSwitch2 ... />` with:

```tsx
          {!autoRunEnabled && onRunAll && !effectiveFastPaused && (() => {
            const runDisabled = anyPipelineActive || isRebuilding || limitReached;
            return (
              <Button
                variant="pill"
                tone={runDisabled ? 'default' : 'success'}
                data-testid="pipeline-run-all"
                onClick={onRunAll}
                disabled={runDisabled}
                title={
                  runDisabled
                    ? (limitReached ? 'Project limit reached.' : 'A pipeline is already running.')
                    : 'Run all stages (1–15): fast sync, deep enrichment, finalize'
                }
              >
                <Play className="w-3.5 h-3.5" />
                {anyPipelineActive ? 'Running…' : 'Run'}
              </Button>
            );
          })()}
```

10. Deep group header: delete the `{deepMode === 'manual' && onRunDeepEnrichment && ...}` IIFE block, the `{onOpenDeepSettings && deepMode === 'scheduled' && (...)}` block and the `<SlidingSwitch3 ... />` element. Keep the Resume button.
11. Finalize group header: delete the `{/* Phase 105b ... */}` comment, the `{cfg.finalize === 'manual' && onRunFinalize && ...}` IIFE block and the `<SlidingSwitch2 ... />` element. Keep the Resume button.
12. Sweep: run `grep -n "\bcfg\.\|\bdeepMode\b\|\binactive\b\|onRunDeepEnrichment\|onRunFinalize\|onOpenDeepSettings" packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx`. Expected: no output. Delete any survivor (a `deepMode === 'scheduled'` badge, if present, goes).

- [ ] **Step 4: Exports and stories**

`packages/ui/src/components/trace/index.ts:23` becomes:

```ts
export type { GraphEnrichmentPipelineProps, TraceStageInfo, EnrichmentStageId } from './GraphEnrichmentPipeline';
```

Run `grep -rn "EnrichmentAutoConfig\|DeepEnrichmentMode" packages/ui/src src/prep/dashboard/src` — remove each remaining export or import (there is one more in `packages/ui/src/index.ts` if it re-exports the type by name, and the stories import).

In the stories file delete the three `*Config` consts and the `import type { EnrichmentAutoConfig } ...` line, delete the `ScheduledDeep` story, and rewrite the two remaining group-control stories:

```tsx
export const ManualWithRunButtons: Story = {
  name: 'Auto-run off — Run button visible',
  args: {
    trace: traceReady,
    augmentation: augFull,
    deepAnalysis: deepRan,
    autoRunEnabled: false,
    onRunAll: () => alert('Running stages 1–15…'),
    isPro: true,
  },
};

export const AutoMode: Story = {
  name: 'Auto-run on — no Run button',
  args: {
    trace: traceReady,
    augmentation: augFull,
    deepAnalysis: deepRan,
    autoRunEnabled: true,
    isPro: true,
  },
};
```

If the `FreeUser` story passes `inactive`, delete that arg.

- [ ] **Step 5: Run to verify GREEN**

Run: `cd packages/ui && npx vitest run src/components/trace && npx tsc --noEmit -p .`
Expected: all trace tests PASS; typecheck clean for `packages/ui`. The dashboard will not typecheck until Task 6.

- [ ] **Step 6: Commit**

```bash
git add packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx packages/ui/src/components/trace/index.ts packages/ui/src/index.ts packages/ui/src/stories/trace/GraphEnrichmentPipeline.stories.tsx packages/ui/src/components/trace/__tests__/GraphEnrichmentPipeline.autorun.test.tsx
git commit -m "feat(ui): pipeline panel takes autoRunEnabled and one Run button; pills, group runs and Serve coupling removed"
```

---

### Task 6: Dashboard wiring

**Files:**
- Modify: `src/prep/dashboard/src/hooks/useTraceSystem.ts`
- Modify: `src/prep/dashboard/src/hooks/useDashboardPanels.tsx`
- Modify: `src/prep/dashboard/src/hooks/useProjectManager.ts`
- Modify: `src/prep/dashboard/src/App.tsx`

There is no hook-level test harness for this wiring; the typecheck is the gate, and Task 8 verifies it live.

- [ ] **Step 1: useTraceSystem.ts**

1. Remove `type EnrichmentAutoConfig,` from the import at line 5.
2. In the deps interface delete `syncDeepAnalysisScheduleMode?: (mode: 'manual' | 'auto' | 'scheduled') => void`.
3. Delete the ref block:
```ts
  const syncDeepAnalysisScheduleModeRef = useRef(deps.syncDeepAnalysisScheduleMode)
  syncDeepAnalysisScheduleModeRef.current = deps.syncDeepAnalysisScheduleMode
  // Populated below once handleEnrichmentAutoConfigChange exists.
  // Reset handlers call this to force every Manual/Auto switch back to
  // Manual after a wipe ('scheduled' is preserved — the user wants
  // those runs to keep firing on their cadence regardless of resets).
  const flipTogglesToManualRef = useRef<() => void>(() => { /* populated below */ })
```
4. Delete the `indexAutoRebuild` state (`const [indexAutoRebuild, setIndexAutoRebuild] = useState<boolean>(() => { ... })`), the `enrichmentAutoConfig` state and the whole F-56/F-65 hydration `useEffect` that ends with `}, [api, selectedProjectId, deps.projectConfig])`.
5. Rename `handleRunAutoPilot` to `handleRunAll` and change its error text to `'Run encountered an issue. Check AI Gateway for model availability.'`.
6. Delete `handleEnrichmentAutoConfigChange` (from `// ── Config persistence handlers` through its dependency array), the `flipTogglesToManualRef.current = () => { ... }` population, and `handleIndexAutoRebuildChange`.
7. Delete the three bare lines `flipTogglesToManualRef.current()` inside the reset handlers.
8. Replace
```ts
  const projectAutoRebuild = deps.projectConfig?.auto_rebuild?.enabled ?? false
  const shouldAutoWatch = (indexAutoRebuild || enrichmentAutoConfig.fastSync) && projectAutoRebuild
```
with
```ts
  // Auto-run is the single authority (spec 2026-09-15).
  const shouldAutoWatch = deps.projectConfig?.auto_rebuild?.enabled ?? false
```
and trim the comment above it to a single line: `// Watcher hydration: start the watcher when auto-run is on and it is not running.`
9. In the return object delete `indexAutoRebuild,`, `enrichmentAutoConfig,`, and the line `handleEnrichmentAutoConfigChange, handleIndexAutoRebuildChange,`; change `handleRunFastSync, handleRunAutoPilot,` to `handleRunFastSync, handleRunAll,`.
10. Run `grep -n "enrichmentAutoConfig\|indexAutoRebuild\|flipTogglesToManualRef\|syncDeepAnalysisScheduleModeRef\|handleRunAutoPilot\|EnrichmentAutoConfig" src/prep/dashboard/src/hooks/useTraceSystem.ts`. Expected: no output.

- [ ] **Step 2: useDashboardPanels.tsx**

1. Delete `type EnrichmentAutoConfig,` from the import block.
2. In the props interface delete `indexAutoRebuild: boolean`, `handleIndexAutoRebuildChange: (auto: boolean) => void`, `enrichmentAutoConfig: EnrichmentAutoConfig`, `handleEnrichmentAutoConfigChange: (config: EnrichmentAutoConfig) => void`; add:
```ts
  handleRunAll: () => void
  handleSetAutoBuild: (projectId: string, enabled: boolean) => void
```
3. In the bug-report payload delete `index_auto_rebuild: p.indexAutoRebuild,` and `enrichment_auto_config: p.enrichmentAutoConfig ?? null,`.
4. IndexStatusCard: replace `autoRebuild={p.indexAutoRebuild}` / `onAutoRebuildChange={p.handleIndexAutoRebuildChange}` with
```tsx
          autoRebuild={p.projectConfig?.auto_rebuild?.enabled ?? false}
          onAutoRebuildChange={(auto) => { if (p.selectedProjectId) p.handleSetAutoBuild(p.selectedProjectId, auto) }}
```
5. GraphEnrichmentPipeline: replace `autoConfig={p.enrichmentAutoConfig}` / `onAutoConfigChange={p.handleEnrichmentAutoConfigChange}` with
```tsx
          autoRunEnabled={p.projectConfig?.auto_rebuild?.enabled ?? false}
          onRunAll={p.handleRunAll}
```
and delete the lines `onRunDeepEnrichment={p.handleRunDeepEnrichment}`, `onRunFinalize={p.handleRunFinalize}`, `onOpenDeepSettings={p.onOpenDeepSettings}` and the pipeline panel's `inactive={p.inactive}` (keep IndexStatusCard's).
6. TokenBudgetPanel: `deepMode={p.enrichmentAutoConfig?.deepEnrichment ?? 'manual'}` becomes `deepMode={p.deepAnalysisSchedule.mode}`. If `TokenBudgetPanel`'s `deepMode` prop type is narrower than `DeepAnalysisSchedule['mode']`, widen the prop type in `packages/ui/src/components/viz/TokenBudgetPanel.tsx` to `DeepAnalysisSchedule['mode']` (import the type from `../../types`).
7. Run `grep -n "enrichmentAutoConfig\|indexAutoRebuild\|handleIndexAutoRebuildChange\|handleEnrichmentAutoConfigChange\|handleRunDeepEnrichment\|handleRunFinalize\|onOpenDeepSettings" src/prep/dashboard/src/hooks/useDashboardPanels.tsx`. Expected: no output. If `handleRunDeepEnrichment` / `handleRunFinalize` / `onOpenDeepSettings` remain in the props interface, delete them there too and from App's panel props.

- [ ] **Step 3: useProjectManager.ts**

Delete `indexAutoRebuild?: boolean` from the deps interface and the two lines
```ts
  const indexAutoRebuildRef = useRef(deps.indexAutoRebuild)
  indexAutoRebuildRef.current = deps.indexAutoRebuild
```
and change `if (indexAutoRebuildRef.current && autoRebuildEnabledRef.current) {` to `if (autoRebuildEnabledRef.current) {`.

- [ ] **Step 4: App.tsx**

1. In the `useTraceSystem` destructure delete `indexAutoRebuild, enrichmentAutoConfig,` and `handleEnrichmentAutoConfigChange, handleIndexAutoRebuildChange,`; add `handleRunAll,` after `handleRunFastSync,`.
2. Delete the two synced handlers `handleSyncedEnrichmentAutoConfigChange` and `handleSyncedDeepAnalysisScheduleChange` (the `// ── Mode sync` block).
3. In the `useTraceSystem(selectedProjectId, { ... })` deps delete
```ts
    syncDeepAnalysisScheduleMode: (mode) =>
      setDeepAnalysisSchedule((prev) => ({ ...prev, mode: mode as any })),
```
4. In the panels `trace:` block replace
```ts
      traceStatus, traceCoverage, projectLoading, indexAutoRebuild, handleIndexAutoRebuildChange,
      enrichmentAutoConfig, handleEnrichmentAutoConfigChange: handleSyncedEnrichmentAutoConfigChange,
```
with
```ts
      traceStatus, traceCoverage, projectLoading,
      handleRunAll, handleSetAutoBuild,
```
5. Settings: `onDeepAnalysisScheduleChange: handleSyncedDeepAnalysisScheduleChange,` becomes `onDeepAnalysisScheduleChange: setDeepAnalysisSchedule,`.
6. Replace the `inactive:` line in the `useDashboardPanels({...})` call with `inactive: selectedProject?.activity_status === 'locked',` (archived only; Serve no longer disables anything).
7. Run `grep -rn "enrichmentAutoConfig\|indexAutoRebuild\|handleSynced\|syncDeepAnalysisScheduleMode\|handleRunAutoPilot" src/prep/dashboard/src`. Expected: no output except comments in `DeepAnalysis.tsx` / `settings/v2/pages/index.tsx`, which you update to say "`setDeepAnalysisSchedule` in App.tsx persists every change".

- [ ] **Step 5: Typecheck and existing tests**

Run: `npm run typecheck 2>&1 | tail -20` at the repo root (Node 20 per `.nvmrc`), then `cd src/prep/dashboard && npx vitest run` and `cd packages/ui && npx vitest run`.
Expected: clean typecheck; all tests PASS. Fix any remaining reference the compiler names; do not re-add removed state.

- [ ] **Step 6: Commit**

```bash
git add src/prep/dashboard/src packages/ui/src
git commit -m "feat(dashboard): auto_rebuild.enabled drives the watcher, the index card and the pipeline Run button; auto_config state removed"
```

---

### Task 7: Scope panel shows the embed status

**Files:**
- Modify: `packages/ui/src/components/project/FolderTreePanel.tsx`
- Modify: `src/prep/dashboard/src/hooks/useDashboardPanels.tsx` (only if `scopeStatus` is not already passed to the panel)
- Test: `packages/ui/src/components/project/__tests__/FolderTreePanel.scopeStatus.test.tsx`

- [ ] **Step 1: Write the failing test**

```tsx
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { FolderTreePanel } from '../FolderTreePanel';
import type { ScopeStatus } from '../../../types';

const status = (state: ScopeStatus['state'], error: string | null = null): ScopeStatus => ({
  state, error,
  pending_adds: 0, pending_removes: 0, pending_changes: 0, total_pending: 0,
  auto_rebuild: true, debounce_ms: 2000, last_rebuild_at: null, stale_since: null, is_stale: false,
});

afterEach(cleanup);

describe('FolderTreePanel — scope embed status', () => {
  it('says it is re-embedding while a scope build is pending or running', () => {
    render(<FolderTreePanel data={[]} bare scopeStatus={status('building')} />);
    expect(screen.getByTestId('scope-embed-status')).toHaveTextContent('Re-embedding selected files');
  });

  it('shows the failure', () => {
    render(<FolderTreePanel data={[]} bare scopeStatus={status('failed', 'boom')} />);
    expect(screen.getByTestId('scope-embed-status')).toHaveTextContent('boom');
  });

  it('shows nothing when idle', () => {
    render(<FolderTreePanel data={[]} bare scopeStatus={status('idle')} />);
    expect(screen.queryByTestId('scope-embed-status')).toBeNull();
  });
});
```

- [ ] **Step 2: Run to verify RED**

Run: `cd packages/ui && npx vitest run src/components/project/__tests__/FolderTreePanel.scopeStatus.test.tsx`
Expected: FAIL — `scope-embed-status` not found.

- [ ] **Step 3: Render the status**

In `FolderTreePanel.tsx` add `scopeStatus,` to the destructure (replace the three comment lines about backward compat with `scopeStatus,`), and insert directly after the opening `<Container ...>` tag, before the `{/* ── Phase 120: scope-aware header ... */}` comment:

```tsx
      {scopeStatus && (scopeStatus.state === 'debouncing' || scopeStatus.state === 'building' || scopeStatus.state === 'failed') && (
        <div
          data-testid="scope-embed-status"
          className={cn('mb-2 shrink-0 text-[11px]', scopeStatus.state === 'failed' ? 'text-error' : 'text-text-subtle')}
        >
          {scopeStatus.state === 'failed'
            ? `Embedding failed: ${scopeStatus.error ?? 'unknown error'}`
            : 'Re-embedding selected files…'}
        </div>
      )}
```

Then run `grep -n "scopeStatus=" src/prep/dashboard/src/hooks/useDashboardPanels.tsx`. If the `FolderTreePanel` element there has no `scopeStatus={p.scopeStatus}`, add it.

- [ ] **Step 4: Run to verify GREEN**

Run: `cd packages/ui && npx vitest run src/components/project && npm run typecheck` (root)
Expected: PASS, clean.

- [ ] **Step 5: Commit**

```bash
git add packages/ui/src/components/project/FolderTreePanel.tsx packages/ui/src/components/project/__tests__/FolderTreePanel.scopeStatus.test.tsx src/prep/dashboard/src/hooks/useDashboardPanels.tsx
git commit -m "feat(ui): scope panel reports the automatic re-embed of the selection"
```

---

### Task 8: Full verification and live check

**Files:** none new.

- [ ] **Step 1: Backend suites**

Run: `.venv/bin/pytest tests/test_auto_run_single_authority.py tests/test_scope_orchestrator.py tests/test_phase145_auto_incremental_gates.py tests/test_pipeline_orchestrator.py tests/test_mutate_global_scope.py tests/test_mcp_serve_over_mcp.py tests/test_mcp_server.py -q -p no:cacheprovider`
Expected: all PASS.

- [ ] **Step 2: Frontend suites**

Run: `npm run typecheck && (cd packages/ui && npx vitest run) && (cd src/prep/dashboard && npx vitest run)`
Expected: clean, all PASS.

- [ ] **Step 3: Restart the daemon**

The daemon (`scripts/daemon_watchdog.sh` child) does not hot-reload, and a plain SIGTERM hangs in uvicorn's graceful shutdown while Claude desktop's mcp-remote SSE streams are attached. Confirm no pipeline is running (`curl -s http://127.0.0.1:8400/projects/<id>/pipeline/status` shows `fast_sync`, `deep_enrichment`, `finalize` all `null` for the projects you care about), then:

```bash
PID=$(lsof -nP -iTCP:8400 -sTCP:LISTEN -t | head -1); kill -9 "$PID"
# the watchdog respawns it; wait for
curl -sf http://127.0.0.1:8400/health
```

Check the migration log line: `grep -n "auto-run migration" /tmp/prep_daemon_logs/$(ls -t /tmp/prep_daemon_logs | grep daemon_ | head -1)`.

- [ ] **Step 4: Live checks (dashboard at :5174, or `scripts/dev.sh`)**

1. On a served project with a pipeline running, turn Serve over MCP off. Expected: the run keeps going; the pipeline panel's controls stay enabled.
2. Turn Auto-run off on a project, touch a tracked file, wait 30 s. Expected: no fast sync starts (`pipeline/status` stays idle) and the Run button is visible.
3. Press Run. Expected: fast sync starts and chains through deep and finalize (`POST /projects/{id}/pipeline/all` in the daemon log).
4. Turn Auto-run on. Expected: the Run button disappears and "Watching" appears; touch a file; a fast sync starts after the debounce.
5. In the Knowledge Base scope panel, include a new folder on a project that is not served over MCP. Expected: "Re-embedding selected files…" appears within ~2 s, a CodeIndex build runs, and `prep_search` (with `project_id`) then returns hits from the new folder.

- [ ] **Step 5: Record results**

Append a "Verification 2026-09-xx" section to the spec with the five outcomes, then commit:

```bash
git add docs/superpowers/specs/2026-09-15-auto-run-single-authority-design.md
git commit -m "docs(spec): auto-run single authority — live verification results"
```

---

## Self-review

- **Spec coverage.** Serve exposure-only → Tasks 3 (backend), 5 and 6 (`inactive`), 4 (scope gate). Auto-run reads → Task 1 (gates), 2 (sweep + migration), 6 (watcher start, index card). Run 1–15 → Tasks 5 and 6 (`handleRunAll` = `runPipelineAll`). Scope self-rebuild → Task 4 (gate, debounce, PUT path) and 7 (status). Removals list → Tasks 5 and 6. Error handling: 409 during a scope build is handled by the orchestrator's existing re-schedule-on-pending path (Task 4 keeps it); Run disabled while running (Task 5). Settings deep-schedule page: left, its App wiring simplified to `setDeepAnalysisSchedule` (Task 6). `settings.py` still accepts `fast_sync_auto` / `deep_enrichment_mode` because `useDeepAnalysis.ts` still sends the latter; the spec's removal of those fields is deferred to the schedule-page follow-up, and nothing reads `fast_sync.auto` any more.
- **Placeholders.** None; every grep step states the expected result.
- **Type consistency.** `autoRunEnabled` / `onRunAll` (Task 5) match the wiring in Task 6; `handleRunAll` is the renamed `handleRunAutoPilot`; `handleSetAutoBuild(projectId, enabled)` matches `useProjectManager.ts`; `is_auto_run_enabled` / `select_startup_auto_run_projects` / `migrate_auto_rebuild_from_auto_config` are the names used in Tasks 1–3; `_notify_scope_orchestrator(project_id, before, after)` matches its test.
