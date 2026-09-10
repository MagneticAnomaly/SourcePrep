"""Phase 147: static/volatile split in the generated rules content.

Phase 151 superseded 147's *file layout* — the volatile half no longer
lives in .sourceprep/AGENT_CONTEXT.md, and tracked files no longer carry
static instructions at all. Everything about the new layout (pointer
shape, migration, gitignore, FM-1) is covered by
tests/test_phase151_pointer_profile.py.

What survives here is what 147 established and 151 still relies on: the
static builder is deterministic and carries no volatile content, the
volatile sections compose and omit cleanly, and _write does not churn
mtimes when nothing changed.

See docs/Phase147_Managed-Rules-Churn/PROPOSAL_static-pointer-volatile-context-v2.md
"""
from __future__ import annotations

import hashlib
import re
import time

from prep.core.rules_generator import (
    _build_reference_file,
    _build_static_instructions,
    _ensure_gitignore_entry,
    _write,
    write_rules_file,
)

_ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

_VOLATILE_ARGS = dict(
    project_name="proj",
    atlas_content="IDENTITY: Test project\nSTACK: Python",
    included_paths=["src/"],
    is_preliminary=False,
    stats={"node_count": 7, "edge_count": 9},
    project_id="pid-1234",
)


# ── Split: static side ──────────────────────────────────────────────


def test_static_instructions_deterministic_and_volatile_free():
    for target in ("claude", "cursor", "universal"):
        a = _build_static_instructions(target)
        b = _build_static_instructions(target)
        assert a == b, f"non-deterministic static output for {target}"
        assert not _ISO_RE.search(a), f"timestamp leaked into static ({target})"
        assert "prep_project_id" not in a
        assert "prep-atlas-hash" not in a
        assert "Last updated" not in a
        assert "Codebase Atlas" not in a
        assert "## Focus Areas" not in a
        # Core instructions still present
        assert "prep_search" in a
        assert "prep_impact" in a


def test_static_universal_keeps_verbose_sections():
    content = _build_static_instructions("universal")
    assert "Tool Calling Rules" in content
    assert "MCP Resources" in content
    # Phase 119 concurrency hint must survive the split
    assert "concurrency ceiling" in content


def test_static_cline_trigger_block_survives_in_writer(tmp_path):
    write_rules_file(
        project_path=tmp_path, project_name="t", atlas_content="IDENTITY: X",
        ide="cline", project_id="pid",
    )
    content = (tmp_path / ".clinerules").read_text()
    assert "keyword" in content.lower() or "use the SourcePrep MCP tools" in content


# ── Split: volatile side ────────────────────────────────────────────
# Phase 151 renders these sections into SOURCEPREP.md rather than
# .sourceprep/AGENT_CONTEXT.md; the composition rules are unchanged.


def test_generated_reference_contains_all_dynamic_sections():
    content = _build_reference_file(**_VOLATILE_ARGS)
    first_line = content.splitlines()[0]
    assert "SourcePrep structural codebase intelligence" in first_line
    assert "Last updated:" in content
    assert "7 nodes" in content
    assert "prep_project_id: pid-1234" in content
    expected_hash = hashlib.sha256(
        _VOLATILE_ARGS["atlas_content"].strip().encode()
    ).hexdigest()[:12]
    assert f"prep-atlas-hash:{expected_hash}" in content
    assert "## Codebase Atlas" in content
    assert "## Focus Areas" in content


def test_generated_reference_omits_sections_cleanly_when_absent():
    content = _build_reference_file(
        project_name="p", atlas_content="", included_paths=None,
        is_preliminary=False, stats=None, project_id=None,
    )
    assert "Last updated:" in content
    assert "prep_project_id" not in content
    assert "prep-atlas-hash" not in content
    assert "## Codebase Atlas" not in content
    assert "## Focus Areas" not in content


# ── Gitignore management ────────────────────────────────────────────


def test_gitignore_noop_without_git_repo(tmp_path):
    assert _ensure_gitignore_entry(tmp_path) is False
    assert not (tmp_path / ".gitignore").exists()


def test_gitignore_noop_when_pattern_already_covers_it(tmp_path):
    """Coverage is decided by pathspec, not by string equality."""
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("SOURCE*.md\n")
    assert _ensure_gitignore_entry(tmp_path) is False
    assert (tmp_path / ".gitignore").read_text() == "SOURCE*.md\n"


# ── No-op write guard ───────────────────────────────────────────────


def test_write_skips_identical_content(tmp_path):
    f = tmp_path / "x.md"
    _write(f, "same\n")
    first = f.stat().st_mtime_ns
    time.sleep(0.02)
    _write(f, "same\n")
    assert f.stat().st_mtime_ns == first
    _write(f, "different\n")
    assert f.read_text() == "different\n"
