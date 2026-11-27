"""Tests for project activity status.

A project's status comes from its own config: ``active`` (the default),
``inactive`` (switched off) or ``locked`` (archived, or not registered). The
license tier plays no part. The Free tier's three active slots were retired
with decision D9 (docs/Phase142_OSS-First/DECISION_MEMO_2026-07-17.md).
"""

from unittest.mock import MagicMock

import pytest

from prep.core.feature_gate import License, Tier
from prep.core.project_registry import Project
from prep.services import project_helpers as ph
from prep.services.project_helpers import (
    get_project_activity_status,
    is_project_active,
)


def _make_project(
    pid: str,
    name: str = "test",
    updated_at: str = "2026-01-01T00:00:00",
    config: dict = None,
) -> Project:
    return Project(
        id=pid, name=name, path=f"/tmp/{pid}", mode="standalone",
        config=config or {}, created_at="2026-01-01T00:00:00", updated_at=updated_at,
    )


# ── is_project_active ────────────────────────────────────────


class TestIsProjectActive:
    def test_default_true(self):
        """Projects without explicit active field default to active."""
        proj = _make_project("p1", config={})
        assert is_project_active(proj) is True

    def test_explicit_true(self):
        proj = _make_project("p1", config={"active": True})
        assert is_project_active(proj) is True

    def test_explicit_false(self):
        proj = _make_project("p1", config={"active": False})
        assert is_project_active(proj) is False

    def test_none_config(self):
        """Project with None config defaults to active."""
        proj = Project(id="p1", name="t", path="/tmp/p1", mode="standalone",
                       config=None, created_at="", updated_at="")
        assert is_project_active(proj) is True

    def test_existing_config_preserved(self):
        """active field doesn't interfere with other config."""
        proj = _make_project("p1", config={"trace": {"enabled": True}, "active": False})
        assert is_project_active(proj) is False
        assert proj.config["trace"]["enabled"] is True


# ── get_project_activity_status ──────────────────────────────


@pytest.fixture
def registry(monkeypatch):
    """Install a fake registry holding the given projects."""

    def install(*projects: Project) -> None:
        reg = MagicMock()
        reg.list_projects.return_value = list(projects)
        reg.get_project.side_effect = lambda pid: next(
            (p for p in projects if p.id == pid), None
        )
        monkeypatch.setattr(ph, "get_registry", lambda: reg)

    return install


@pytest.fixture(params=list(Tier), ids=lambda t: t.name.lower())
def tier(request, monkeypatch):
    """Run the test once per license tier."""
    monkeypatch.setattr(
        "prep.core.feature_gate.get_license", lambda: License(tier=request.param)
    )
    return request.param


class TestProjectActivityStatus:
    """The same answers on every tier."""

    def test_active_by_default(self, tier, registry):
        registry(_make_project("p1"))
        assert get_project_activity_status("p1") == "active"

    def test_inactive_when_switched_off(self, tier, registry):
        registry(_make_project("p1", config={"active": False}))
        assert get_project_activity_status("p1") == "inactive"

    def test_archived_is_locked(self, tier, registry):
        registry(_make_project("p1", config={"archived": True}))
        assert get_project_activity_status("p1") == "locked"

    def test_unknown_project_is_locked(self, tier, registry):
        registry()
        assert get_project_activity_status("nonexistent") == "locked"

    def test_project_count_never_locks_a_project(self, tier, registry):
        """Ten projects, ten active. No tier has a slot count."""
        projects = [
            _make_project(f"p{i}", updated_at=f"2026-02-{10 + i:02d}T12:00:00")
            for i in range(10)
        ]
        registry(*projects)
        assert {get_project_activity_status(p.id) for p in projects} == {"active"}
