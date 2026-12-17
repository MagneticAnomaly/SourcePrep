"""Guard tests ensuring docs.sourceprep.io CLI and MCP pages stay in sync with code."""
from __future__ import annotations

import re
from pathlib import Path

import click
import typer.main

from prep.cli import app as cli_app
from prep.mcp_tools import _CORE_TOOLS

_REPO_ROOT = Path(__file__).resolve().parent.parent
_CLI_COMMANDS_DOC = (
    _REPO_ROOT / "websites" / "apps" / "docs" / "src" / "app" / "cli" / "commands" / "page.tsx"
)
_MCP_DOC = _REPO_ROOT / "websites" / "apps" / "docs" / "src" / "app" / "mcp" / "page.tsx"
_UI_MCP_TOOLS = _REPO_ROOT / "packages" / "ui" / "src" / "config" / "mcpTools.ts"


def _expected_cli_invocations() -> list[str]:
    """Return every documented `prep <cmd>` (or `prep <group> <sub>`) from Typer."""
    root_cmd = typer.main.get_command(cli_app)
    invocations: list[str] = []
    for name, cmd in sorted(root_cmd.commands.items()):
        if isinstance(cmd, click.Group):
            for sub_name in sorted(cmd.commands.keys()):
                invocations.append(f"prep {name} {sub_name}")
        else:
            invocations.append(f"prep {name}")
    return invocations


def test_cli_commands_docs_cover_all_typer_commands() -> None:
    """Every Typer command (and subcommand) must appear in cli/commands/page.tsx."""
    doc_text = _CLI_COMMANDS_DOC.read_text(encoding="utf-8")
    expected = _expected_cli_invocations()
    assert expected, "Expected at least one Typer command"

    missing = [
        inv for inv in expected if not re.search(rf"\b{re.escape(inv)}\b", doc_text)
    ]
    assert not missing, (
        f"{len(missing)} CLI command(s) missing from {_CLI_COMMANDS_DOC.relative_to(_REPO_ROOT)}: "
        f"{missing}"
    )


def test_mcp_docs_cover_all_core_tools() -> None:
    """Every production MCP tool in _CORE_TOOLS must appear in mcp/page.tsx and @prep/ui mcpTools.ts."""
    doc_text = _MCP_DOC.read_text(encoding="utf-8")
    tool_names = [t["name"] for t in _CORE_TOOLS]
    assert len(tool_names) == 7

    missing = [
        name for name in tool_names if not re.search(rf"\b{re.escape(name)}\b", doc_text)
    ]
    assert not missing, (
        f"MCP tool(s) missing from {_MCP_DOC.relative_to(_REPO_ROOT)}: {missing}"
    )

    ui_text = _UI_MCP_TOOLS.read_text(encoding="utf-8")
    list_match = re.search(
        r"export const MCP_TOOL_LIST[^=]*=\s*\[(?P<body>.*?)\n\];",
        ui_text,
        re.DOTALL,
    )
    assert list_match, f"Could not locate MCP_TOOL_LIST in {_UI_MCP_TOOLS.relative_to(_REPO_ROOT)}"
    ui_tool_names = re.findall(r"\bname:\s*['\"]([a-z0-9_]+)['\"]", list_match.group("body"))
    assert set(ui_tool_names) == set(tool_names), (
        f"packages/ui mcpTools.ts mismatch vs _CORE_TOOLS: "
        f"ui={sorted(ui_tool_names)} core={sorted(tool_names)}"
    )
