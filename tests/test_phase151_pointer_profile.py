"""Phase 151: tracked agent files carry a pointer, nothing else.

Phase 147 moved the volatile half (timestamp, stats, atlas, project_id,
focus areas, scopes) into a gitignored file but left the static tool
reference inline, where it grew to 4-6x the size of the project's own
rules. Phase 151 moves that out too: everything SourcePrep has to say
now lives in a gitignored SOURCEPREP.md at the project root, and the
nine tracked files carry a short read-instruction naming it.

See docs/Phase151_Halbert-Feedback/FEEDBACK-MANAGED-BLOCK-SIZE-2026-09-10.md
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from prep.core.rules_generator import (
    _LEGACY_CONTEXT_FILE_REL,
    _MANAGED_MARKER_END,
    _MANAGED_MARKER_START,
    _REFERENCE_FILE_REL,
    _build_managed_pointer,
    _build_reference_file,
    _ensure_gitignore_entry,
    detect_and_regenerate,
    write_rules_file,
)

_ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

# Every tracked file a full run writes, and where it lands.
_TRACKED = {
    "agents_md": "AGENTS.md",
    "claude": "CLAUDE.md",
    "gemini": "GEMINI.md",
    "cursor": ".cursor/rules/prep.mdc",
    "windsurf": ".windsurf/rules/prep.md",
    "copilot": ".github/copilot-instructions.md",
    "cline": ".clinerules",
    "roo_code": ".roo/rules/prep.md",
}

# Content that used to be inline and must now only exist in SOURCEPREP.md.
_REFERENCE_ONLY = (
    "| Tool | When to Use |",
    "### Audit Enrichment",
    "### Search Intent",
    "### Concurrency limits",
    "### Reporting unhelpful results",
    "MCP Resources",
    "MCP Prompts",
    "Tool Calling Rules",
)

_ARGS = dict(
    project_name="proj",
    atlas_content="IDENTITY: Test project\nSTACK: Python",
    included_paths=["src/"],
    stats={"node_count": 7, "edge_count": 9},
    project_id="pid-1234",
)


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    ).stdout


def _managed_block(content: str) -> str:
    """The text between the managed markers, or the whole file if unmarked."""
    if _MANAGED_MARKER_START not in content:
        return content
    start = content.index(_MANAGED_MARKER_START)
    end = content.find(_MANAGED_MARKER_END)
    return content[start : end + len(_MANAGED_MARKER_END)] if end >= 0 else content[start:]


# ── The pointer block itself ────────────────────────────────────────


def test_pointer_block_is_short_and_names_the_reference():
    block = _build_managed_pointer()
    assert _REFERENCE_FILE_REL in block
    assert len(block.splitlines()) <= 12, f"pointer grew to {len(block.splitlines())} lines"
    for banned in _REFERENCE_ONLY:
        assert banned not in block, f"reference content {banned!r} leaked into the pointer"


def test_pointer_block_is_deterministic():
    assert _build_managed_pointer() == _build_managed_pointer()
    assert not _ISO_RE.search(_build_managed_pointer())


def test_pointer_keeps_the_three_things_an_agent_needs_resident():
    """Shrinking the block must not cost the reason to call the tools."""
    block = _build_managed_pointer()
    assert "prep" in block                       # the tools exist
    assert "auto-approve" in block               # they are safe to run
    assert "prep_impact" in block                # when to reach for them


def test_pointer_is_a_read_instruction_not_an_at_import():
    """An @-import is resolved and inlined at session start.

    Using one would put the whole reference back into every session's
    context, which is the thing Phase 151 exists to stop.
    """
    block = _build_managed_pointer()
    assert "@" + _REFERENCE_FILE_REL not in block
    assert "@" + _LEGACY_CONTEXT_FILE_REL not in block


# ── What lands in the nine tracked files ────────────────────────────


def test_every_tracked_writer_emits_only_the_pointer(tmp_path):
    write_rules_file(project_path=tmp_path, ide="all", **_ARGS)
    for ide, rel in _TRACKED.items():
        target = tmp_path / rel
        assert target.exists(), f"{ide} did not write {rel}"
        block = _managed_block(target.read_text())
        assert _REFERENCE_FILE_REL in block, f"no pointer in {rel}"
        for banned in _REFERENCE_ONLY:
            assert banned not in block, f"{banned!r} still inline in {rel}"


def test_no_volatile_content_in_tracked_files(tmp_path):
    write_rules_file(project_path=tmp_path, ide="all", **_ARGS)
    for rel in _TRACKED.values():
        content = (tmp_path / rel).read_text()
        assert "Last updated:" not in content, f"timestamp leaked into {rel}"
        assert "prep-atlas-hash" not in content, f"atlas hash leaked into {rel}"
        assert "IDENTITY: Test project" not in content, f"atlas text leaked into {rel}"
        assert "pid-1234" not in content, f"project_id leaked into {rel}"


def test_no_tracked_file_carries_an_at_import(tmp_path):
    write_rules_file(project_path=tmp_path, ide="all", **_ARGS)
    for rel in _TRACKED.values():
        block = _managed_block((tmp_path / rel).read_text())
        assert "@.sourceprep" not in block, f"legacy @-import survives in {rel}"
        assert "@" + _REFERENCE_FILE_REL not in block, f"new @-import added in {rel}"


def test_managed_block_no_longer_outweighs_the_projects_own_rules(tmp_path):
    """Halbert's Finding A: the block was 4-6x the project's own rules."""
    own_rules = "\n".join(f"- project rule {i}" for i in range(15))
    (tmp_path / "AGENTS.md").write_text(f"# Proj\n\n{own_rules}\n")
    write_rules_file(project_path=tmp_path, ide="agents_md", **_ARGS)
    content = (tmp_path / "AGENTS.md").read_text()
    managed_lines = len(_managed_block(content).splitlines())
    assert managed_lines <= 15, f"managed block is still {managed_lines} lines"


# ── The reference file ──────────────────────────────────────────────


def test_reference_file_carries_both_halves(tmp_path):
    # focus areas are dropped unless they resolve inside the project root
    (tmp_path / "src").mkdir()
    results = write_rules_file(project_path=tmp_path, ide="agents_md", **_ARGS)
    assert results.get("reference") is True
    ref = (tmp_path / _REFERENCE_FILE_REL).read_text()
    # static half
    assert "| Tool | When to Use |" in ref
    assert "### Audit Enrichment" in ref
    # volatile half
    assert "IDENTITY: Test project" in ref
    assert "pid-1234" in ref
    assert "## Focus Areas" in ref
    assert _ISO_RE.search(ref), "no timestamp in the volatile half"


def test_reference_file_is_recognisable_as_prep_self_output():
    """docs_grounding's Phase 133b detector keys on this exact phrase.

    It matters more here than it did in Phase 147: this file sits at the
    project root, not inside the excluded .sourceprep/ directory.
    """
    from prep.core.docs_grounding import _looks_like_prep_self_output

    ref = _build_reference_file("proj", "IDENTITY: X", None, False, None, "pid")
    assert "SourcePrep structural codebase intelligence" in ref
    assert _looks_like_prep_self_output(ref)


def test_reference_file_excluded_from_indexing():
    """Otherwise SourcePrep indexes its own output and feeds itself."""
    from prep.core.repo_profile import (
        DEFAULT_EXCLUDE_FILE_NAMES,
        PREP_OUTPUT_FILE_GLOBS,
    )

    assert "**/SOURCEPREP.md" in PREP_OUTPUT_FILE_GLOBS
    assert "SOURCEPREP.md" in DEFAULT_EXCLUDE_FILE_NAMES


def test_reference_file_is_gitignored(tmp_path):
    _git(tmp_path, "init", "-q")
    write_rules_file(project_path=tmp_path, ide="all", **_ARGS)
    _git(tmp_path, "add", "-A")
    tracked = _git(tmp_path, "ls-files")
    assert _REFERENCE_FILE_REL not in tracked.split("\n")


def test_gitignore_entry_added_for_the_reference_file(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("node_modules/\n")
    assert _ensure_gitignore_entry(tmp_path) is True
    content = (tmp_path / ".gitignore").read_text()
    assert _REFERENCE_FILE_REL in content
    assert "node_modules/" in content


def test_gitignore_entry_not_duplicated(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text(f"{_REFERENCE_FILE_REL}\n")
    assert _ensure_gitignore_entry(tmp_path) is False


def test_gitignore_negation_respected_for_the_reference_file(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text(f"!{_REFERENCE_FILE_REL}\n")
    assert _ensure_gitignore_entry(tmp_path) is False


# ── FM-1: a template change must not dirty a tracked file ───────────


def test_git_status_clean_across_atlas_change(tmp_path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "CLAUDE.md").write_text("# Mine\n")
    write_rules_file(project_path=tmp_path, ide="all", **{**_ARGS, "atlas_content": "IDENTITY: v1"})
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "baseline")

    write_rules_file(
        project_path=tmp_path, ide="all", **{**_ARGS, "atlas_content": "IDENTITY: v2 changed"}
    )
    status = _git(tmp_path, "status", "--porcelain")
    assert status.strip() == "", f"tracked files churned:\n{status}"
    assert "IDENTITY: v2 changed" in (tmp_path / _REFERENCE_FILE_REL).read_text()


def test_git_status_clean_when_focus_areas_change(tmp_path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n")
    write_rules_file(project_path=tmp_path, ide="all", **{**_ARGS, "included_paths": ["src/a.py"]})
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "baseline")

    write_rules_file(project_path=tmp_path, ide="all", **{**_ARGS, "included_paths": None})
    assert _git(tmp_path, "status", "--porcelain").strip() == ""


# ── Migration off Phase 147 ─────────────────────────────────────────


_PHASE147_BLOCK = f"""{_MANAGED_MARKER_START}
# SourcePrep Integration

## Tools
| Tool | When to Use |
|------|-------------|
| `prep` | Orientation |

**Live project context** is imported below at session start:

@{_LEGACY_CONTEXT_FILE_REL}
{_MANAGED_MARKER_END}"""


def test_phase147_pointer_block_is_upgraded(tmp_path):
    (tmp_path / "CLAUDE.md").write_text(f"# Mine\n\nmy rule\n\n{_PHASE147_BLOCK}\n")
    detect_and_regenerate("pid-1234", tmp_path, "proj")
    content = (tmp_path / "CLAUDE.md").read_text()
    assert _REFERENCE_FILE_REL in content
    assert "@" + _LEGACY_CONTEXT_FILE_REL not in content
    assert "| Tool | When to Use |" not in content
    assert "my rule" in content, "user content above the markers was lost"


def test_pre147_fat_block_is_upgraded(tmp_path):
    fat = (
        f"{_MANAGED_MARKER_START}\n# SourcePrep Integration\n\n"
        "## Tools\n| Tool | When to Use |\n|------|-------------|\n\n"
        "Last updated: 2026-01-01T00:00:00Z\n\n## Codebase Atlas\n\nIDENTITY: old\n"
        f"{_MANAGED_MARKER_END}"
    )
    (tmp_path / "AGENTS.md").write_text(f"# Mine\n\n{fat}\n")
    detect_and_regenerate("pid-1234", tmp_path, "proj")
    content = (tmp_path / "AGENTS.md").read_text()
    assert _REFERENCE_FILE_REL in content
    assert "IDENTITY: old" not in content
    assert "Last updated:" not in content


def test_legacy_context_file_is_removed(tmp_path):
    legacy = tmp_path / _LEGACY_CONTEXT_FILE_REL
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text("# stale Phase 147 context\n")
    write_rules_file(project_path=tmp_path, ide="agents_md", **_ARGS)
    assert not legacy.exists(), "superseded AGENT_CONTEXT.md left behind"
    assert (tmp_path / _REFERENCE_FILE_REL).exists()


def test_regeneration_is_idempotent_after_migration(tmp_path):
    (tmp_path / "CLAUDE.md").write_text(f"# Mine\n\n{_PHASE147_BLOCK}\n")
    detect_and_regenerate("pid-1234", tmp_path, "proj")
    first = (tmp_path / "CLAUDE.md").read_text()
    assert detect_and_regenerate("pid-1234", tmp_path, "proj") == {}
    assert (tmp_path / "CLAUDE.md").read_text() == first


# ── W1: the MCP atlas-dedup consumer follows the file ───────────────


def test_mcp_hash_read_from_reference_file(tmp_path):
    from prep.mcp.server import MCPServer

    assert MCPServer._get_context_file_atlas_hash(tmp_path) is None
    (tmp_path / _REFERENCE_FILE_REL).write_text(
        "<!-- prep-atlas-hash:abc123def456 -->\n## Codebase Atlas\nX\n"
    )
    assert MCPServer._get_context_file_atlas_hash(tmp_path) == "abc123def456"


def test_mcp_hash_falls_back_to_unmigrated_tree(tmp_path):
    """A tree not regenerated since Phase 147 still has a usable hash."""
    from prep.mcp.server import MCPServer

    legacy = tmp_path / _LEGACY_CONTEXT_FILE_REL
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text("<!-- prep-atlas-hash:0123456789ab -->\n## Codebase Atlas\nX\n")
    assert MCPServer._get_context_file_atlas_hash(tmp_path) == "0123456789ab"


def test_mcp_hash_from_a_real_generated_file(tmp_path):
    """Not a hand-rolled fixture: the real writer's output must parse."""
    from prep.mcp.server import MCPServer

    write_rules_file(project_path=tmp_path, ide="agents_md", **_ARGS)
    assert MCPServer._get_context_file_atlas_hash(tmp_path) is not None


# ── A pointer is not resolved, so the atlas must not be withheld ────


def test_prep_always_requests_the_atlas_even_when_a_hash_is_on_disk(monkeypatch):
    """Phase 147 skipped the atlas when a generated file carried its hash.

    That was sound while CLAUDE.md and GEMINI.md @-imported the context
    file: the atlas really was resident in the agent's context. Phase 151
    replaced the import with a read-instruction, which nothing resolves —
    so a hash on disk no longer implies the agent has seen the atlas, and
    suppressing on that basis silently withholds structural orientation.
    """
    import asyncio
    from unittest.mock import AsyncMock, patch

    from prep.mcp.server import MCPServer

    server = MCPServer()
    server.project_id = "pid-1234"

    with patch.object(server, "_api_post", new_callable=AsyncMock) as mock_post, \
         patch.object(server, "_resolve_project_id", new_callable=AsyncMock) as mock_resolve, \
         patch.object(server, "_check_atlas_signal", new_callable=AsyncMock), \
         patch.object(server, "_project_has_rules_file", return_value=True), \
         patch.object(server, "_get_rules_atlas_hash", return_value="abc123def456"):
        mock_resolve.return_value = "pid-1234"
        mock_post.return_value = {"context": "x", "chunks": [], "ambient": True}

        asyncio.run(server.tool_context())

    payload = mock_post.call_args[0][1]
    assert payload["include_atlas"] is True, (
        "a hash in the generated file must not suppress the atlas — "
        "nothing auto-loads that file any more"
    )
