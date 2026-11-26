"""
Phase 154 C2: the Knowledge Scope tri-state reaches every CodeIndex build.

``CodeIndex.build`` reads ``included_paths`` three ways: ``None`` embeds every
file the globs match, ``[]`` embeds nothing, and a list embeds only those
paths. A project whose owner never opened the Scope panel has no
``included_paths`` key and no named scopes, so it must reach the build as
``None``. Post-flight used to sort an empty membership set into ``[]`` and
so replaced the CodeIndex of every never-scoped project with an empty one
after each deep-enrichment run.

One helper, ``resolve_included_paths``, owns the tri-state, and every build
trigger (post-flight, the watcher, the build endpoint, the scope path) gets
it from there.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from prep.core import FakeEmbedder
from prep.core.scope_store import scope_store


def _activity_active(monkeypatch) -> None:
    monkeypatch.setattr(
        "prep.services.project_helpers.get_project_activity_status",
        lambda pid: "active",
    )


# ---------------------------------------------------------------------------
# resolve_included_paths: the one place the tri-state is decided
# ---------------------------------------------------------------------------


def test_resolve_included_paths_untouched_returns_none(never_scoped_project):
    from prep.services.project_helpers import resolve_included_paths

    assert resolve_included_paths(never_scoped_project.id) is None


def test_resolve_included_paths_explicit_empty_returns_empty_list(dummy_project):
    from prep.services.project_helpers import resolve_included_paths

    assert resolve_included_paths(dummy_project.id) == []


def test_resolve_included_paths_named_scope_only(never_scoped_project):
    from prep.services.project_helpers import resolve_included_paths

    scope_store.create(never_scoped_project.id, display_name="Docs", paths=["docs/"])

    assert resolve_included_paths(never_scoped_project.id) == ["docs/"]


def test_resolve_included_paths_unions_global_and_named_scopes(dummy_project):
    from prep.services.project_helpers import resolve_included_paths

    object.__setattr__(dummy_project, "config", {"included_paths": ["src/", "a.py"]})
    scope_store.create(dummy_project.id, display_name="Docs", paths=["docs/", "src/"])

    assert resolve_included_paths(dummy_project.id) == ["a.py", "docs/", "src/"]


def test_resolve_included_paths_reads_the_config_it_is_given(never_scoped_project):
    """A caller holding a fresher config than the registry's passes it in."""
    from prep.services.project_helpers import resolve_included_paths

    assert resolve_included_paths(never_scoped_project.id, {"included_paths": []}) == []
    assert resolve_included_paths(never_scoped_project.id, {}) is None


# ---------------------------------------------------------------------------
# Build triggers obtain the tri-state from the helper
# ---------------------------------------------------------------------------


def test_post_flight_build_for_unscoped_project_embeds_whole_repo(
    never_scoped_project, monkeypatch
):
    from prep.services import build_manager as bm_mod
    from prep.services.pipeline.post_flight import PostFlightActions

    _activity_active(monkeypatch)
    captured: list[dict[str, Any]] = []

    def fake_start(*args: Any, **kwargs: Any) -> bool:
        captured.append(kwargs)
        return True

    monkeypatch.setattr(bm_mod.build_manager, "start_project_build", fake_start)

    PostFlightActions.trigger_code_index_build(never_scoped_project.id)

    assert len(captured) == 1
    # Compared raw: None and [] mean opposite things to CodeIndex.build.
    assert captured[0]["included_paths"] is None
    # An automatic trigger never earns the right to empty a populated index.
    assert captured[0].get("allow_empty_scope", False) is False


def _capture_watch_trigger(proj: Any) -> Any:
    """Run the watch route with its side effects stubbed and return the
    trigger closure it hands to AutoRebuildWatcher."""
    from prep.api.routers.projects import watch as watch_mod

    srv = MagicMock()
    srv._project_watchers = {}
    srv._get_project_index.return_value = MagicMock(index_dir=Path(proj.path) / "idx")
    with (
        patch.object(watch_mod, "require_feature"),
        patch.object(watch_mod, "_srv", return_value=srv),
        patch.object(watch_mod, "AutoRebuildWatcher") as watcher_cls,
        patch("prep.services.project_helpers.require_project_writable", return_value=proj),
        patch("prep.services.collaboration.get_collaboration_hub", return_value=object()),
        patch("prep.services.pi_agent.init_pi_agent"),
    ):
        watcher_cls.return_value.status.return_value = {"state": "idle"}
        watch_mod.start_project_watch(proj.id)
    return watcher_cls.call_args.kwargs["on_trigger_build"]


def test_watch_trigger_honours_named_scopes(never_scoped_project, monkeypatch):
    from prep.api.routers.projects import watch as watch_mod

    scope_store.create(never_scoped_project.id, display_name="Docs", paths=["docs/"])
    trigger = _capture_watch_trigger(never_scoped_project)

    srv = MagicMock()
    srv._has_remote_index.return_value = False
    srv._start_project_build.return_value = True
    _activity_active(monkeypatch)
    monkeypatch.setattr(watch_mod, "_srv", lambda: srv)

    assert trigger(["docs/guide.md"]) is True

    assert srv._start_project_build.call_count == 1
    assert srv._start_project_build.call_args.kwargs["included_paths"] == ["docs/"]
    # server._start_project_build accepts the flag, so this pins that the
    # watcher, an automatic trigger, never asks for it.
    assert srv._start_project_build.call_args.kwargs.get("allow_empty_scope", False) is False


def test_watch_trigger_reads_the_scope_set_after_the_watcher_started(
    never_scoped_project, monkeypatch
):
    """The trigger closure holds the Project the watcher started with. A
    scope set or cleared later must still reach the build, so the trigger
    reads it from the registry: here the start-time config has no key
    (None) and the registry's has an explicit clear ([])."""
    import dataclasses

    from prep.api.routers.projects import watch as watch_mod
    from prep.services import project_helpers as ph

    trigger = _capture_watch_trigger(never_scoped_project)
    cleared = dataclasses.replace(never_scoped_project, config={"included_paths": []})
    monkeypatch.setattr(ph, "require_project", lambda pid: cleared)

    srv = MagicMock()
    srv._has_remote_index.return_value = False
    srv._start_project_build.return_value = True
    _activity_active(monkeypatch)
    monkeypatch.setattr(watch_mod, "_srv", lambda: srv)

    assert trigger(["main.py"]) is True

    assert srv._start_project_build.call_args.kwargs["included_paths"] == []


def test_build_endpoint_derives_scope_from_resolver_and_keeps_body_override(
    never_scoped_project, monkeypatch
):
    from prep.api.routers.projects import build as build_mod
    from prep.api.routers.projects.models import BuildRequest

    srv = MagicMock()
    srv._start_project_build.return_value = True
    monkeypatch.setattr(build_mod, "_srv", lambda: srv)
    monkeypatch.setattr(
        "prep.services.project_helpers.require_project_writable",
        lambda pid: never_scoped_project,
    )

    def _sent_paths() -> Any:
        return srv._start_project_build.call_args.kwargs["included_paths"]

    build_mod.build_project(never_scoped_project.id)
    assert _sent_paths() is None

    scope_store.create(never_scoped_project.id, display_name="Docs", paths=["docs/"])
    build_mod.build_project(never_scoped_project.id)
    assert _sent_paths() == ["docs/"]

    build_mod.build_project(never_scoped_project.id, req=BuildRequest(included_paths=["src/"]))
    assert _sent_paths() == ["src/"]


def test_build_endpoint_may_apply_an_empty_scope(dummy_project, monkeypatch):
    """A manual build is the user's act against their own stored scope, and
    the way to apply a clear whose scope build never ran (a daemon restart
    inside the debounce window loses it). It alone of the non-scope
    triggers may empty a populated index."""
    from prep.api.routers.projects import build as build_mod
    from prep.api.routers.projects.models import BuildRequest

    srv = MagicMock()
    srv._start_project_build.return_value = True
    monkeypatch.setattr(build_mod, "_srv", lambda: srv)
    monkeypatch.setattr(
        "prep.services.project_helpers.require_project_writable",
        lambda pid: dummy_project,
    )

    build_mod.build_project(dummy_project.id)
    assert srv._start_project_build.call_args.kwargs["included_paths"] == []
    assert srv._start_project_build.call_args.kwargs["allow_empty_scope"] is True

    build_mod.build_project(dummy_project.id, req=BuildRequest(included_paths=[]))
    assert srv._start_project_build.call_args.kwargs["included_paths"] == []
    assert srv._start_project_build.call_args.kwargs["allow_empty_scope"] is True


def test_server_build_wrapper_forwards_allow_empty_scope(dummy_project, monkeypatch):
    import prep.server as server_mod

    seen: dict[str, Any] = {}

    def fake_start(*args: Any, **kwargs: Any) -> bool:
        seen.update(kwargs)
        return True

    monkeypatch.setattr(server_mod._bm, "start_project_build", fake_start)

    assert server_mod._start_project_build(
        dummy_project, None, None, None, 500_000, 100_000_000,
        included_paths=[], allow_empty_scope=True,
    )
    assert seen["allow_empty_scope"] is True


# ---------------------------------------------------------------------------
# Unmocked: post-flight -> build manager -> CodeIndex for a registered repo
# ---------------------------------------------------------------------------


def test_post_flight_build_on_registered_unscoped_repo_writes_a_populated_index(
    mini_repo, tmp_path, monkeypatch
):
    """Only the embedder is replaced. Registry, scope store, post-flight,
    build manager and CodeIndex all run for real against a temporary
    PREP_DATA_DIR, so a tri-state collapse anywhere on the path shows up as
    an ``empty_scope`` manifest."""
    from prep.core import paths as paths_mod
    from prep.core.project_registry import project_index_dir
    from prep.services import embedder_factory
    from prep.services import project_helpers as ph
    from prep.services.build_manager import build_manager
    from prep.services.pipeline.post_flight import PostFlightActions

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
    try:
        PostFlightActions.trigger_code_index_build(project.id)

        deadline = time.monotonic() + 60
        while build_manager.is_project_building(project.id):
            assert time.monotonic() < deadline, "CodeIndex build did not finish"
            time.sleep(0.05)

        assert build_manager.last_build_error.get(project.id) is None
        manifest_path = project_index_dir(project) / "manifest.json"
        assert manifest_path.exists(), "post-flight never built a CodeIndex"
        manifest = json.loads(manifest_path.read_text())
        assert manifest["build"]["mode"] != "empty_scope"
        assert manifest["build"]["files_total"] > 0
    finally:
        build_manager.clear_project(project.id)
