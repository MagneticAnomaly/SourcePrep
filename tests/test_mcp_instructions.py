"""Tests for client-aware MCP server instructions."""
from prep.mcp.server import MCPServer


def _make_server(client_name="unknown"):
    """Create a minimal MCPServer instance for testing."""
    s = MCPServer.__new__(MCPServer)
    s._client_name = client_name
    s._client_version = ""
    s._initialize_roots = []
    s._prep_called = False
    s._rules_atlas_hash_cache = {}
    return s


def test_instructions_short_for_claude():
    """Claude Code clients should get compact instructions."""
    server = _make_server("claude-code")
    instructions = server._build_instructions()
    verbose = _make_server("unknown")._build_instructions()
    assert len(instructions) < 400
    assert len(instructions) < len(verbose)
    assert "prep" in instructions.lower()
    assert "never edits your source files" in instructions.lower()


def test_instructions_verbose_for_unknown():
    """Unknown clients should get the full instructions."""
    server = _make_server("unknown")
    instructions = server._build_instructions()
    assert "prep_search" in instructions
    assert "prep_impact" in instructions
    assert "prep_audit" in instructions


def test_instructions_verbose_for_cursor():
    """Cursor gets verbose instructions (its rules file may not exist)."""
    server = _make_server("cursor")
    instructions = server._build_instructions()
    assert "prep_search" in instructions


def test_instructions_short_for_gemini():
    """Gemini CLI gets compact instructions (it reads GEMINI.md)."""
    server = _make_server("gemini")
    instructions = server._build_instructions()
    assert len(instructions) < 400
