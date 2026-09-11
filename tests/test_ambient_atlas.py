"""The ambient context path must be able to include the Codebase Atlas.

`prep()` calls POST /context with an empty query, which returns early via
`_assemble_ambient_context`. That function never took an `include_atlas`
parameter, so the flag documented on ContextRequest was unreachable on the
one path the orientation tool uses — and the atlas, built by an LLM pass at
Stage 9 of every rebuild, reached no agent by any route.

See docs/Phase151_Halbert-Feedback/ATLAS_DELIVERY.md
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from prep.api.routers.projects import search as search_mod
from prep.api.routers.projects.search import _assemble_ambient_context

ATLAS_TEXT = "IDENTITY: A test project.\nSTACK: Python.\nWORKSPACE MAP:\nsrc (3 files)"


class _StubIndex:
    def __init__(self, docs=None, files_indexed=300):
        self._documents = docs or []
        self._manifest = {"stats": {"files_indexed": files_indexed}}

    def is_loaded(self):
        return True


class _StubTrace:
    def is_loaded(self):
        return False


class _StubProj:
    def __init__(self, path):
        self.path = str(path)
        self.config = {}


@pytest.fixture
def idx_dir(tmp_path, monkeypatch):
    """A project index dir with an atlas and one module in scope."""
    d = tmp_path / "idx"
    d.mkdir()
    (d / "atlas.json").write_text(json.dumps({"content": ATLAS_TEXT, "mode": "full"}))
    (d / "trace_modules.jsonl").write_text(
        json.dumps({
            "module_id": "m1", "name": "Core", "summary": "The core module.",
            "member_files": ["src/a.py", "src/b.py"], "size": 2,
        }) + "\n"
    )
    _patch_project_lookup(monkeypatch, d)
    return d


def _patch_project_lookup(monkeypatch, idx_dir):
    """_prepend_atlas re-resolves the project itself, via local imports."""
    proj = _StubProj(idx_dir.parent)
    monkeypatch.setattr(search_mod, "project_index_dir", lambda p: idx_dir, raising=False)
    monkeypatch.setattr(
        "prep.core.project_registry.project_index_dir", lambda p: idx_dir, raising=False
    )
    monkeypatch.setattr(
        "prep.services.project_helpers.require_project", lambda pid: proj, raising=False
    )


def _assemble(idx_dir, **kw):
    proj = _StubProj(idx_dir.parent)
    defaults = dict(
        proj=proj, project_id="pid", idx=_StubIndex(), trace_idx=_StubTrace(),
        included_paths=["src"], max_chars=24000,
    )
    defaults.update(kw)
    return _assemble_ambient_context(**defaults)["data"]


# ── The defect ──────────────────────────────────────────────────────


def test_ambient_includes_the_atlas_when_asked(idx_dir):
    data = _assemble(idx_dir, include_atlas=True)
    assert "IDENTITY: A test project." in data["context"], "atlas missing from ambient context"
    assert (data.get("atlas") or {}).get("included") is True, "no atlas metadata"


def test_ambient_omits_the_atlas_by_default(idx_dir):
    """include_atlas stays opt-in; existing callers see no change."""
    data = _assemble(idx_dir)
    assert "IDENTITY: A test project." not in data["context"]
    assert not (data.get("atlas") or {}).get("included")


# ── Budget: reserved, not additive ──────────────────────────────────


def test_atlas_is_reserved_from_the_budget_not_added_to_it(idx_dir):
    budget = 8000
    data = _assemble(idx_dir, include_atlas=True, max_chars=budget)
    assert data["total_chars"] <= budget, (
        f"atlas pushed the response to {data['total_chars']} over a {budget} budget"
    )


def test_reported_total_chars_matches_the_context_actually_returned(idx_dir):
    data = _assemble(idx_dir, include_atlas=True)
    assert data["total_chars"] == len(data["context"])


def test_tier_is_computed_from_the_original_budget(idx_dir, monkeypatch):
    """The trap: reserving before computing the tier silently demotes it.

    tier_from_budget(24000) is 2 but tier_from_budget(20284) is 3, so
    subtracting the atlas reserve first would quietly cut hub counts and
    change module formatting for every mid-size client. Asserted on the
    argument itself — comparing response fields would not catch it, because
    this fixture has no hubs and the module count is tier-independent.
    """
    import prep.core.context_tier as ct

    seen: list[int] = []
    real = ct.tier_from_budget
    monkeypatch.setattr(
        ct, "tier_from_budget", lambda b: (seen.append(b), real(b))[1]
    )

    _assemble(idx_dir, include_atlas=True, max_chars=24000)

    assert seen, "tier_from_budget was never called"
    assert seen[0] == 24000, (
        f"tier derived from a reserved budget ({seen[0]}) instead of the "
        "original 24000 — this demotes the tier"
    )
    assert real(seen[0]) == 2


# ── The Phase 73 fallback must not double-inject ────────────────────


def test_atlas_appears_once_when_there_is_no_other_context(tmp_path, monkeypatch):
    """Phase 73 appends the atlas when nothing else was found.

    With include_atlas also prepending it, an empty project would carry it
    twice.
    """
    d = tmp_path / "idx"
    d.mkdir()
    (d / "atlas.json").write_text(json.dumps({"content": ATLAS_TEXT, "mode": "full"}))
    _patch_project_lookup(monkeypatch, d)
    data = _assemble(d, include_atlas=True)
    assert data["context"].count("IDENTITY: A test project.") == 1
