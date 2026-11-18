"""
Phase 154 C2: a user's explicit Knowledge Scope clear reaches the CodeIndex.

Automatic builds (post-flight, the watcher) may not empty a populated index
(``allow_empty_scope``), so a clear is applied only by a build that acts on
the user's own scope: the scope build that the /scope and /scopes endpoints
start, or a manual build. Each test here takes one route that leaves the
stored scope empty and asserts the index ends at ``empty_scope``; before
these routes were closed, the clear stayed unapplied and every later
automatic build was refused.

Only the embedder is replaced. The registry, scope store, scope routers,
scope orchestrator, build manager and CodeIndex run for real against a
temporary PREP_DATA_DIR.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from prep.core import FakeEmbedder


@pytest.fixture
def registered_repo(mini_repo: Path, tmp_path: Path, monkeypatch: Any) -> Iterator[Any]:
    from prep.core import paths as paths_mod
    from prep.services import embedder_factory
    from prep.services import project_helpers as ph
    from prep.services.build_manager import build_manager

    data_dir = tmp_path / "prep_data"
    data_dir.mkdir()
    monkeypatch.setenv("PREP_DATA_DIR", str(data_dir))
    monkeypatch.setattr(paths_mod, "data_dir", lambda: data_dir)
    monkeypatch.setattr(ph, "_registry", None)
    # The ONNX embedder would cost seconds and hundreds of MB in a test about
    # which files reach the build; the build path itself stays unpatched.
    monkeypatch.setattr(
        embedder_factory, "create_embedder",
        lambda *args, **kwargs: FakeEmbedder(model="test-embed", dim=384),
    )
    project = ph.get_registry().add_project(path=mini_repo, name="mini")
    assert "included_paths" not in project.config
    yield project
    build_manager.clear_project(project.id)


@pytest.fixture
def orchestrator(monkeypatch: Any) -> Any:
    """A scope orchestrator of this test's own, with a short debounce, so no
    build function registered by another test runs here."""
    import prep.api.routers.scope as scope_router
    from prep.services import scope_orchestrator as so_mod

    orch = so_mod.ScopeOrchestrator(debounce_ms=100)
    monkeypatch.setattr(so_mod, "scope_orchestrator", orch)
    monkeypatch.setattr(scope_router, "_registered_projects", set())
    return orch


def _settle(project_id: str, orch: Any = None, timeout: float = 60) -> str:
    """Wait until no CodeIndex build runs and the scope orchestrator, if
    given, is no longer debouncing or building; return its state."""
    from prep.services.build_manager import build_manager

    deadline = time.monotonic() + timeout
    while True:
        state = orch.status(project_id)["state"] if orch is not None else "idle"
        if state in ("idle", "failed") and not build_manager.is_project_building(project_id):
            return str(state)
        assert time.monotonic() < deadline, f"builds did not settle (scope state {state})"
        time.sleep(0.05)


def _build_stats(project: Any) -> dict[str, Any]:
    from prep.core.project_registry import project_index_dir

    manifest = json.loads((Path(project_index_dir(project)) / "manifest.json").read_text())
    return dict(manifest["build"])


def _clear_global_scope(project_id: str) -> None:
    from prep.services import project_helpers as ph

    ph.mutate_global_scope(project_id, "add", ["main.py"])
    ph.mutate_global_scope(project_id, "remove", ["main.py"])
    assert ph.require_project(project_id).config.get("included_paths") == []


def test_clear_through_the_scope_panel_empties_the_index(registered_repo, orchestrator):
    import prep.api.routers.scope as scope_router

    pid = registered_repo.id
    paths = scope_router.ScopeFilesRequest(paths=["main.py", "utils.py"])
    scope_router.scope_add_files(pid, paths)
    assert _settle(pid, orchestrator) == "idle"
    assert _build_stats(registered_repo)["files_total"] == 2

    scope_router.scope_remove_files(pid, paths)

    assert _settle(pid, orchestrator) == "idle"
    build = _build_stats(registered_repo)
    assert build["mode"] == "empty_scope"
    assert build["files_total"] == 0


def test_deleting_the_last_named_scope_empties_the_index(registered_repo, orchestrator):
    from prep.api.routers import scopes as scopes_router
    from prep.api.routers.projects import build as build_mod
    from prep.core.scope_store import scope_store
    from prep.services import project_helpers as ph

    pid = registered_repo.id
    _clear_global_scope(pid)
    rec = scope_store.create(pid, display_name="Docs", paths=["README.md"])
    build_mod.build_project(pid)
    assert _settle(pid) == "idle"
    assert _build_stats(registered_repo)["files_total"] == 1

    scopes_router.delete_scope(pid, rec.id)

    assert ph.resolve_included_paths(pid) == []
    assert _settle(pid, orchestrator) == "idle"
    build = _build_stats(registered_repo)
    assert build["mode"] == "empty_scope"
    assert build["files_total"] == 0


def test_clear_made_while_another_build_holds_the_slot_is_applied(
    registered_repo, orchestrator
):
    import prep.api.routers.scope as scope_router
    from prep.services.build_manager import build_manager

    pid = registered_repo.id
    paths = scope_router.ScopeFilesRequest(paths=["main.py", "utils.py"])
    scope_router.scope_add_files(pid, paths)
    assert _settle(pid, orchestrator) == "idle"
    assert _build_stats(registered_repo)["files_total"] == 2

    # Another CodeIndex build (post-flight, the watcher) holds the slot.
    release = threading.Event()
    other_build = threading.Thread(target=release.wait, daemon=True)
    other_build.start()
    build_manager.build_threads[pid] = other_build
    try:
        scope_router.scope_remove_files(pid, paths)
        deadline = time.monotonic() + 5
        while orchestrator.status(pid)["state"] == "debouncing":
            assert time.monotonic() < deadline, "the scope build never started"
            time.sleep(0.02)
        time.sleep(1.0)
        # The scope build waits for the slot. Giving up would drop the
        # clear: the orchestrator has already taken it off its pending set.
        assert orchestrator.status(pid)["state"] == "building", orchestrator.status(pid)
        assert _build_stats(registered_repo)["files_total"] == 2
    finally:
        release.set()
        other_build.join(timeout=5)

    assert _settle(pid, orchestrator) == "idle"
    build = _build_stats(registered_repo)
    assert build["mode"] == "empty_scope"
    assert build["files_total"] == 0


def test_manual_build_applies_a_stored_clear_that_post_flight_refuses(registered_repo):
    """The scope build for a clear can still be lost, for example to a
    daemon restart inside the debounce window, since the orchestrator keeps
    pending changes in memory. Post-flight then keeps the populated index;
    a manual build is the user's way to apply the clear."""
    from prep.api.routers.projects import build as build_mod
    from prep.core.audit_log import get_audit_log
    from prep.services.pipeline.post_flight import PostFlightActions

    pid = registered_repo.id
    build_mod.build_project(pid)
    assert _settle(pid) == "idle"
    assert _build_stats(registered_repo)["files_total"] == 3

    _clear_global_scope(pid)

    PostFlightActions.trigger_code_index_build(pid)
    assert _settle(pid) == "idle"
    assert len(get_audit_log().query(event_type="code_index_empty_refused")) == 1
    assert _build_stats(registered_repo)["files_total"] == 3

    build_mod.build_project(pid)

    assert _settle(pid) == "idle"
    build = _build_stats(registered_repo)
    assert build["mode"] == "empty_scope"
    assert build["files_total"] == 0
