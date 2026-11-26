"""
Phase 154 C2: an automatic CodeIndex build cannot empty a populated index.

``CodeIndex.build`` answers an empty file set by atomically replacing the
live index with an empty one (``build.mode == "empty_scope"``). That is
right when a user clears the Knowledge Scope and wrong when an automatic
trigger (post-flight, the watcher) computes an empty set by mistake, which
is how C2 silently wiped never-scoped projects. ``allow_empty_scope``
defaults to False; only the scope endpoints and the manual build endpoint,
which act on a user's own scope, pass True. The refusal covers only the
empty scope list (``included_paths == []``) that C2 produced: a scope or a
glob set that matches no file on disk still empties the index.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from prep.core import CodeIndex, FakeEmbedder

_GLOBS = ["**/*.py", "**/*.md"]


def _populated_index(repo: Path, idx_dir: Path) -> CodeIndex:
    idx = CodeIndex(index_dir=idx_dir, embedder=FakeEmbedder())
    idx.build(repo_root=repo, include_globs=_GLOBS)
    return idx


def test_automatic_build_refuses_to_empty_a_populated_index(mini_repo, tmp_path, caplog):
    idx_dir = tmp_path / "index"
    idx = _populated_index(mini_repo, idx_dir)
    before = json.loads((idx_dir / "manifest.json").read_text())
    assert before["build"]["files_total"] > 0
    docs_before = (idx_dir / "documents.json").read_text()

    with caplog.at_level(logging.WARNING, logger="prep.core.index"):
        idx.build(repo_root=mini_repo, include_globs=_GLOBS, included_paths=[])

    after = json.loads((idx_dir / "manifest.json").read_text())
    assert after["build"]["mode"] != "empty_scope"
    assert after["build"]["files_total"] == before["build"]["files_total"]
    assert (idx_dir / "documents.json").read_text() == docs_before
    assert idx.is_loaded()

    warnings = _refusal_warnings(caplog)
    assert len(warnings) == 1
    # The likeliest way to get here is a stored scope the user already
    # cleared, so the message names the way to apply it instead of telling
    # the user to clear it again.
    message = warnings[0].getMessage()
    assert "empty Knowledge Scope" in message
    assert "manual build" in message
    assert "Clear the scope" not in message

    from prep.core.audit_log import get_audit_log
    events = get_audit_log().query(event_type="code_index_empty_refused")
    assert len(events) == 1
    assert events[0].details["files_total"] == before["build"]["files_total"]


def _refusal_warnings(caplog: Any) -> list[logging.LogRecord]:
    return [
        r for r in caplog.records
        if r.levelno == logging.WARNING and "code_index_empty_refused" in r.getMessage()
    ]


def test_scope_whose_paths_vanished_empties_the_index(mini_repo, tmp_path, caplog):
    """The refusal guards only the empty scope list C2 produced. A non-empty
    scope that matches no file on disk any more (the scoped file was deleted
    or renamed) must not keep serving chunks of a file that is gone."""
    idx_dir = tmp_path / "index"
    idx = CodeIndex(index_dir=idx_dir, embedder=FakeEmbedder())
    idx.build(repo_root=mini_repo, include_globs=_GLOBS, included_paths=["utils.py"])
    assert json.loads((idx_dir / "manifest.json").read_text())["build"]["files_total"] == 1

    (mini_repo / "utils.py").unlink()
    with caplog.at_level(logging.WARNING, logger="prep.core.index"):
        CodeIndex(index_dir=idx_dir, embedder=FakeEmbedder()).build(
            repo_root=mini_repo, include_globs=_GLOBS, included_paths=["utils.py"],
        )

    assert json.loads((idx_dir / "documents.json").read_text()) == []
    assert json.loads((idx_dir / "manifest.json").read_text())["build"]["files_total"] == 0
    assert _refusal_warnings(caplog) == []


def test_unscoped_build_matching_no_files_empties_the_index(mini_repo, tmp_path, caplog):
    """With no scope at all (None), an index whose globs match nothing any
    more reflects the disk, as it did before the refusal existed."""
    idx_dir = tmp_path / "index"
    _populated_index(mini_repo, idx_dir)

    with caplog.at_level(logging.WARNING, logger="prep.core.index"):
        CodeIndex(index_dir=idx_dir, embedder=FakeEmbedder()).build(
            repo_root=mini_repo, include_globs=["**/*.rs"], included_paths=None,
        )

    assert json.loads((idx_dir / "documents.json").read_text()) == []
    assert json.loads((idx_dir / "manifest.json").read_text())["build"]["files_total"] == 0
    assert _refusal_warnings(caplog) == []


def test_explicit_clear_still_empties_a_populated_index(mini_repo, tmp_path):
    idx_dir = tmp_path / "index"
    idx = _populated_index(mini_repo, idx_dir)

    idx.build(
        repo_root=mini_repo, include_globs=_GLOBS, included_paths=[], allow_empty_scope=True,
    )

    after = json.loads((idx_dir / "manifest.json").read_text())
    assert after["build"]["mode"] == "empty_scope"
    assert after["build"]["files_total"] == 0


def test_start_project_build_forwards_allow_empty_scope(dummy_project, monkeypatch):
    from prep.services.build_manager import BuildManager

    bm = BuildManager()
    seen: dict[str, Any] = {}

    class _RecordingIndex:
        def build(self, **kwargs: Any) -> dict[str, Any]:
            seen.update(kwargs)
            return {}

    monkeypatch.setattr(bm, "get_project_index", lambda project: _RecordingIndex())

    assert bm.start_project_build(
        dummy_project, None, None, None, 500_000, 100_000_000,
        included_paths=[], allow_empty_scope=True,
    )
    thread = bm.build_threads.get(dummy_project.id)
    if thread is not None:
        thread.join(timeout=10)

    assert seen["included_paths"] == []
    assert seen["allow_empty_scope"] is True


def test_scope_build_fn_passes_allow_empty_scope(dummy_project_in_registry, monkeypatch):
    """A scope change is the user's explicit act, so it alone may empty the index."""
    import prep.api.routers.scope as scope_router_mod
    from prep.services import build_manager as bm_mod
    from prep.services import scope_orchestrator as so_mod

    pid = dummy_project_in_registry.id
    captured: list[dict[str, Any]] = []

    def fake_start(*args: Any, **kwargs: Any) -> bool:
        captured.append(kwargs)
        return True

    registered: dict[str, Any] = {}
    monkeypatch.setattr(bm_mod.build_manager, "is_project_building", lambda pid: False)
    monkeypatch.setattr(bm_mod.build_manager, "start_project_build", fake_start)
    monkeypatch.setattr(bm_mod.build_manager, "last_build_error", {})
    monkeypatch.setattr(
        so_mod.scope_orchestrator, "register_build_fn",
        lambda project_id, fn: registered.__setitem__(project_id, fn),
    )
    # A fresh set, restored afterwards, so no later test finds this project
    # marked as registered with a build function the real orchestrator lacks.
    monkeypatch.setattr(scope_router_mod, "_registered_projects", set())

    scope_router_mod._ensure_build_fn_registered(pid)
    assert registered[pid](added=[], removed=[], changed=[]) is True

    assert captured[-1]["included_paths"] == []
    assert captured[-1]["allow_empty_scope"] is True
